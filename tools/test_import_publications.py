"""Offline regression tests. Runs the CLI in a temporary site, never in the checkout."""
import csv
import io
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

import openpyxl

import import_publications as importer


FIXTURE = importer.ROOT / 'tools/fixtures/publications.xlsx'


class ImportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.site = Path(tmp.name)
        for folder in ['assets', 'tools']:
            (self.site / folder).mkdir()
        for path in [*importer.ROOT.glob('*.html'), *importer.ROOT.glob('assets/*.js'),
                     importer.ROOT / 'tools/import_publications.py']:
            shutil.copy(path, self.site / path.relative_to(importer.ROOT))
        self.source = self.site / 'source.xlsx'
        shutil.copy(FIXTURE, self.source)

    def cli(self, *args, status=0):
        result = subprocess.run([sys.executable, 'tools/import_publications.py', self.source, *args],
                                cwd=self.site, capture_output=True, text=True)
        self.assertEqual(result.returncode, status, result.stderr)
        return result.stderr

    def records(self):
        return importer.read_js(self.site / 'assets/publications.js', 'publications')

    def test_snapshot_and_next_year(self):
        # The historical fixture can be older than the current website.
        log = self.cli('--allow-removals')
        self.assertIn('Row 52: duplicate', log)
        self.assertIn('Row 85: citation says 2024', log)
        self.assertIn('Row 11: skipping', log)
        self.assertEqual(len(self.records()), 268)
        self.assertEqual(sum(not r['book'] for r in self.records()), 247)
        self.assertNotIn('year=2027"', (self.site / 'index.html').read_text(encoding='utf-8'))
        self.cli('--check')

        wb = openpyxl.load_workbook(self.source)
        sheet = wb.worksheets[0]
        sheet.title = 'New first tab'
        wb.create_sheet('publications')  # Must not silently prefer a different tab.
        sheet.append([None, 'Conference', 2027, 'A', 'Test', 'A. Author (2027): New work. In Test.'])
        sheet[f'F{sheet.max_row}'].hyperlink = 'https://example.org/paper'
        sheet.append([None, 'Edited volume', 2028, '-', 'Test', 'B. Editor (2028): A volume.'])
        wb.save(self.source)
        self.cli('--check', status=1)
        self.assertEqual(len(self.records()), 268)
        self.cli()
        self.cli('--check', '--sheet', sheet.title)
        records = self.records()
        self.assertEqual(len(records), 270)
        self.assertEqual(records[-2]['url'], 'https://example.org/paper')
        html = (self.site / 'index.html').read_text(encoding='utf-8')
        self.assertEqual(html.count('href="publications.html?year=2027"'), 1)
        self.assertIn('2027: 1 paper"', html)
        self.assertNotIn('year=2028"', html)
        with (self.site / 'tools/publication-coverage.csv').open(encoding='utf-8') as report:
            self.assertEqual(len(list(csv.DictReader(report))), 270)
        self.cli('--sheet', 'publications', status=2)
        self.cli('--sheet', 'unknown', status=2)
        shutil.copy(FIXTURE, self.source)
        self.cli(status=2)
        self.assertEqual(self.records(), records)

    def test_column_mapping_and_validation(self):
        sheet = openpyxl.Workbook().active
        sheet.append([' short ', 'YEAR', 'Type', 'Rank', 'Bibliographical information',
                      'Title', 'Authors', 'Topic', 'URL'])
        with self.assertRaises(ValueError):
            importer.read_records(sheet)
        sheet.append(['Venue', '2027.0', 'Journal', '-', 'Custom citation', 'A. B.', 'Author',
                      'One | Two', 'invalid'])
        sheet.append(['Other', '2029', 'Conference', 'A', 'A (2029): Another paper.'])
        with redirect_stderr(io.StringIO()):
            records = importer.read_records(sheet)
        self.assertEqual(records[0]['topics'], ['One', 'Two'])
        self.assertEqual(records[0]['title'], 'A. B.')
        self.assertEqual(records[0]['rank'], 'Unranked')
        self.assertEqual(records[0]['url'], '')
        self.assertIn('2028: 0 papers', importer.chart(records))
        sheet['J1'] = 'year'
        with self.assertRaisesRegex(ValueError, 'Duplicate header'):
            importer.read_records(sheet)


if __name__ == '__main__':
    unittest.main()
