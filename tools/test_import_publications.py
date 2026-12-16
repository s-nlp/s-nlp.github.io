"""Offline regression tests. Runs the CLI in a temporary site, never in the checkout."""
import csv
import io
import json
from html import unescape
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

import openpyxl

import bibtex
import import_publications as importer


FIXTURE = importer.ROOT / 'tools/fixtures/publications.xlsx'


class ImportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.site = Path(tmp.name)
        for folder in ['assets', 'tools', 'papers']:
            (self.site / folder).mkdir()
        for path in [*importer.ROOT.glob('*.html'), *importer.ROOT.glob('assets/*.js'),
                     *importer.ROOT.glob('tools/*.py'), *importer.ROOT.glob('papers/*.pdf'), importer.ROOT / 'tools/catalogue-edits.json',
                     importer.ROOT / 'tools/paper-notes.json', importer.ROOT / 'tools/research.json', importer.ROOT / 'assets/site.css']:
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
        self.assertEqual(len(self.records()), 276)
        self.assertEqual(sum(not r['book'] for r in self.records()), 254)
        self.assertNotIn('year=2027"', (self.site / 'index.html').read_text(encoding='utf-8'))
        self.cli('--check')

        wb = openpyxl.load_workbook(self.source)
        sheet = wb.worksheets[0]
        sheet.title = 'New first tab'
        wb.create_sheet('publications')  # Must not silently prefer a different tab.
        sheet.append([None, 'Conference', 2027, 'A', 'Test', 'A. Author (2027): New work. In Test.'])
        sheet[f'F{sheet.max_row}'].hyperlink = 'https://example.org/paper'
        for name, value in [('Method', 'XYZ'), ('Aliases', 'A-B-C'),
                            ('Contribution', 'Compare A & B.'), ('Research impact', 'Error < 5%.'),
                            ('Potential application', 'A possible use.'), ('Abstract', 'An abstract.'),
                            ('Abstract source', 'https://example.org/abstract')]:
            column = sheet.max_column + 1
            sheet.cell(1, column, name)
            sheet.cell(sheet.max_row, column, value)
        sheet.append([None, 'Edited volume', 2028, '-', 'Test', 'B. Editor (2028): A volume.'])
        wb.save(self.source)
        warnings = self.cli('--check', status=1)
        self.assertIn('Needs Findings assignment: 2027 New work', warnings)
        self.assertIn('Needs paper summary: 2028-a-volume', warnings)
        self.assertEqual(len(self.records()), 276)
        self.cli()
        self.cli('--check', '--sheet', sheet.title)
        records = self.records()
        self.assertEqual(len(records), 278)
        new = next(r for r in records if r['year'] == 2027)
        self.assertEqual(new['url'], 'https://example.org/paper')
        self.assertNotIn('area', new)
        self.assertNotIn('paperNotes', new)
        self.assertEqual(new['method'], 'XYZ')
        self.assertIn('A-B-C', (self.site / 'assets/paper-search.js').read_text(encoding='utf-8'))
        page = (self.site / 'papers/2027-new-work.html').read_text(encoding='utf-8')
        self.assertIn('Compare A &amp; B.', page)
        self.assertIn('Error &lt; 5%.', page)
        self.assertIn('A possible use.', page)
        self.assertIn('href="https://example.org/abstract"', page)
        self.assertIn('<p>An abstract.</p>', page)
        entry = new['generatedBibtex']['text']
        self.assertIn('@inproceedings{snlp-2027-new-work,', entry)
        self.assertIn('author = {A. Author}', entry)
        self.assertIn('booktitle = {Test}', entry)
        self.assertIn('url = {https://example.org/paper}', entry)
        volume = next(r for r in records if r['year'] == 2028)['generatedBibtex']['text']
        self.assertIn('editor = {B. Editor}', volume)
        html = (self.site / 'index.html').read_text(encoding='utf-8')
        self.assertEqual(html.count('href="publications.html?year=2027"'), 1)
        self.assertIn('2027: 1 paper"', html)
        self.assertNotIn('year=2028"', html)
        with (self.site / 'tools/publication-coverage.csv').open(encoding='utf-8') as report:
            self.assertEqual(len(list(csv.DictReader(report))), 278)
        self.cli('--sheet', 'publications', status=2)
        self.cli('--sheet', 'unknown', status=2)
        shutil.copy(FIXTURE, self.source)
        self.cli(status=2)
        self.assertEqual(self.records(), records)

    def test_research_summaries(self):
        self.cli('--allow-removals')
        notes = json.loads((self.site / 'tools/paper-notes.json').read_text(encoding='utf-8'))
        for record in self.records():
            slug = record['slug']
            note = notes[slug]
            page = (self.site / 'papers' / (slug + '.html')).read_text(encoding='utf-8')
            for label in ['Contribution', 'Research impact', 'Potential application']:
                heading = '<strong>' + label + '.</strong>'
                self.assertEqual(page.count(heading), 1, slug)
                self.assertLess(page.index(heading), page.index('id="cite"'), slug)
            self.assertEqual('id="abstract"' in page, bool(note.get('abstract')), slug)
            self.assertEqual('href="#abstract"' in page, bool(note.get('abstract')), slug)
            if note.get('abstract'):
                self.assertIn(note['abstract'], unescape(page))
                self.assertIn(note['source'], unescape(page.split('id="abstract"')[1]))
            if 'highlight' in note or 'companion' in note:
                self.assertEqual(page.count('<figure>'), 2, slug)
            if 'highlight' in note:
                self.assertIn('#' + note['highlight'] + '">Top papers</a>', page)
            if slug.startswith('2026-efficient-hallucination-detection'):
                self.assertIn('>PMLR</a>', page)
                self.assertIn('rauq-truthfulqa.webp', page)
                self.assertIn('vazhentsev26a.pdf#page=4', page)

    def test_discovery_and_authority(self):
        self.cli('--allow-removals')
        index = (self.site / 'publication-index.html').read_text(encoding='utf-8')
        sitemap = (self.site / 'sitemap.xml').read_text(encoding='utf-8')
        notes = json.loads((self.site / 'tools/paper-notes.json').read_text(encoding='utf-8'))
        topics = json.loads((self.site / 'tools/research.json').read_text(encoding='utf-8'))
        search = importer.read_js(self.site / 'assets/paper-search.js', 'paperSearch')
        self.assertIn('RAUQ', search['2026-efficient-hallucination-detection-for-llms-using-uncertainty-aware'])
        self.assertIn('Claim-Conditioned Probability', search['2024-fact-checking-the-output-of-large-language-models'])
        findings = (self.site / 'findings.html').read_text(encoding='utf-8')
        self.assertEqual(len(topics), 28)
        for topic, guide in topics.items():
            path = 'research/' + guide['path'] + '.html'
            self.assertIn(path, sitemap)
            self.assertIn('href="' + path + '"', findings)
            content = (self.site / path).read_text(encoding='utf-8')
            self.assertIn('<table>', content)
            self.assertIn('<figure class="example">', content)
            for record in self.records():
                if record.get('finding') == topic:
                    self.assertIn('../papers/' + record['slug'] + '.html#cite', content)
        for record in self.records():
            slug = record['slug']
            self.assertIn(f'href="papers/{slug}.html"', index)
            page = (self.site / 'papers' / (slug + '.html')).read_text(encoding='utf-8')
            if not record['book']:
                self.assertIn('id="related"', page, slug)
            if 'abstract' in notes[slug]:
                self.assertLess(page.index('id="abstract"'), page.index('id="summary"'))
            if 'aclCopy' in notes[slug]:
                self.assertIn(f'name="citation_pdf_url" content="https://s-nlp.github.io/papers/{slug}.pdf"', page)
                self.assertIn('CC BY 4.0', page)
            else:
                self.assertNotIn('name="citation_pdf_url"', page)
        self.assertEqual(sum(f.read_text(encoding='utf-8').count('class="top-actions"')
                             for f in self.site.glob('top-papers*.html')), 50)
        self.assertIn('Cite benchmark', (self.site / 'resources.html').read_text(encoding='utf-8'))
        self.cli('--check')
        copy = self.site / 'papers/2025-brighter.pdf'
        copy.write_bytes(b'changed')
        self.assertIn('checksum', self.cli('--check', status=2))

    def test_project_citation(self):
        import project_citations
        self.cli('--allow-removals')
        slug = '2025-brighter'
        output = project_citations.markdown(self.site, slug)
        self.assertIn('@inproceedings{muhammad-etal-2025-brighter,', output)
        self.assertIn('2025-brighter.html#cite', output)
        self.assertEqual(project_citations.preferred(self.site, slug)['doi'], '10.18653/v1/2025.acl-long.436')
        page = self.site / 'papers' / (slug + '.html')
        page.write_text('stale content', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Rebuild'):
            project_citations.markdown(self.site, slug)

    def test_publication_pages(self):
        self.cli('--allow-removals')
        cache = bibtex.read_cache(self.site)
        # Exercise the fallback even after DBLP or ACL indexes these editions.
        examples = {'ICML', 'KONVENS', 'WiML @ NeurIPS', 'npj Artificial Intelligence'}
        for r in self.records():
            if r['year'] == 2026 and r['venue'] in examples:
                cache.pop(r['slug'], None)
        bibtex.write_cache(self.site, cache)
        self.cli()
        sitemap = (self.site / 'sitemap.xml').read_text(encoding='utf-8')
        records = self.records()
        self.assertEqual(len(records), len({r['slug'] for r in records}))
        self.assertEqual(len(records), len(list((self.site / 'papers').glob('*.html'))))
        for record in records:
            slug = record['slug']
            page = (self.site / 'papers' / (slug + '.html')).read_text(encoding='utf-8')
            metadata = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page)[1])
            self.assertEqual(metadata['name'], record['title'])
            self.assertIn('<loc>' + metadata['url'] + '</loc>', sitemap)
            self.assertIn('name="citation_title"', page)
            self.assertTrue(record['hasBibtex'])
            if 'generatedBibtex' in record:
                item = record['generatedBibtex']
                if slug in cache:
                    old = cache[slug]
                    self.assertNotEqual(old['signature'], bibtex.fingerprint(record, old['source'], old['text']))
                self.assertIn('Generated from the ' + item['origin'], page)
                self.assertIn('{snlp-' + slug + ',', item['text'])
            else:
                item = cache[slug]
                self.assertIn(bibtex.provider(item['source']), ('ACL Anthology', 'DBLP'))
            self.assertEqual(unescape(re.search(r'<pre id="bib-entry">(.*?)</pre>', page, re.S)[1]),
                             item['text'])
        self.assertEqual(bibtex.provider(cache['2026-drift-inspector']['source']), 'ACL Anthology')
        self.assertEqual(bibtex.provider(cache['2026-factowl']['source']), 'DBLP')
        # A workshop with a link to a later conference edition needs its own source.
        workshop = next(r for r in records if r['venue'] == 'WiML @ NeurIPS')
        entry = workshop['generatedBibtex']['text']
        self.assertIn('@misc{', entry)
        self.assertIn('Women in Machine Learning Workshop at NeurIPS 2026', entry)
        self.assertIn('Non-archival', entry)
        self.assertNotIn('aclanthology.org', entry)
        icml = [r['generatedBibtex'] for r in records if r['venue'] == 'ICML' and r['year'] == 2026]
        self.assertEqual(len(icml), 3)
        for key, pages in [('vazhentsev26a', '123596--123627'), ('zhou26a', '164693--164715'),
                           ('chekalina26a', '13381--13399')]:
            item = next(i for i in icml if 'https://proceedings.mlr.press/v306/' + key + '.html' in i['text'])
            self.assertEqual(item['origin'], 'ICML proceedings (PMLR)')
            self.assertIn('pages = {' + pages + '}', item['text'])
            self.assertIn('volume = {306}', item['text'])
        konvens = [r['generatedBibtex'] for r in records if r['venue'] == 'KONVENS' and r['year'] == 2026]
        self.assertEqual(len(konvens), 2)
        for item in konvens:
            self.assertEqual(item['origin'], 'catalogue citation')
            self.assertIn('KONVENS', item['text'])
            self.assertIn('Hamburg, Germany', item['text'])
        medical = next(r for r in records if r['slug'] == '2026-uncertainty-aware-abstention-in-medical-diagnosis-based')
        self.assertIn('npj Artificial Intelligence', medical['citation'])
        self.assertIn('journal = {npj Artificial Intelligence}', medical['generatedBibtex']['text'])
        cache['2026-drift-inspector']['text'] += 'changed'
        bibtex.write_cache(self.site, cache)
        self.assertIn('Review outdated BibTeX: 2026-drift-inspector', self.cli())
        changed = (self.site / 'papers/2026-drift-inspector.html').read_text(encoding='utf-8')
        self.assertIn('Generated from the catalogue citation', changed)
        self.assertIn('@inproceedings{snlp-2026-drift-inspector,', changed)
        self.assertNotIn('BibTeX from ACL Anthology', changed)

    def test_citation_fallback(self):
        record = dict(slug='2027-example', year=2027, title='R&D_1: 50% {NLP} #1', kind='Journal',
                      book=False, venue='Example Journal', url='https://doi.org/10.0000/foo_bar')
        item, _ = bibtex.from_citation(record, ['Meyer C. M.', 'A. Author'], {})
        self.assertIn('@article{snlp-2027-example,', item['text'])
        self.assertIn(r'title = {{R\&D\_1: 50\% \{NLP\} \#1}}', item['text'])
        self.assertIn('author = {Meyer, C. M. and A. Author}', item['text'])
        self.assertIn('doi = {10.0000/foo_bar}', item['text'])
        self.assertIn('journal = {Example Journal}', item['text'])
        self.assertNotIn('pages =', item['text'])
        record.update(kind='Workshop', venue='', url='')
        item, _ = bibtex.from_citation(record, ['A. Author'], {})
        self.assertIn('@misc{', item['text'])
        self.assertNotIn('booktitle', item['text'])

    def test_bibtex_origin_and_record_id(self):
        cache = bibtex.read_cache(self.site)
        acl = cache['2026-drift-inspector']
        dblp = cache['2026-factowl']
        for url in ['https://scholar.google.com/citations', 'https://aclanthology.org.invalid/1.bib',
                    'https://aclanthology.org/another.bib', dblp['source']]:
            with self.assertRaises(ValueError):
                bibtex.fields(url, acl['text'])
        with self.assertRaises(ValueError):
            bibtex.fields(acl['source'], acl['text'] + dblp['text'])
        with self.assertRaises(ValueError):
            bibtex.fields(dblp['source'], dblp['text'].replace('DBLP:', 'DBLP:wrong/', 1))

    def test_stable_publication_urls(self):
        initial = [dict(year=2027, venue='', title='One title', kind=k, citation=k)
                   for k in ('Conference', 'Workshop')]
        importer.publication_pages.assign_slugs(initial, [])
        reordered = [dict(r) for r in reversed(initial)]
        importer.publication_pages.assign_slugs(reordered, initial)
        self.assertEqual(initial, list(reversed(reordered)))
        changed = dict(initial[0], title='Corrected title', permalink=initial[0]['slug'])
        importer.publication_pages.assign_slugs([changed], initial)
        self.assertEqual(changed['slug'], initial[0]['slug'])
        with self.assertRaises(ValueError):
            importer.publication_pages.assign_slugs([dict(changed, permalink='../path')], initial)

    def test_editorial_coverage(self):
        warnings = self.cli('--allow-removals')
        self.assertNotIn('Needs Findings assignment', warnings)
        self.assertNotIn('Findings reference absent', warnings)
        with (self.site / 'tools/publication-coverage.csv').open(encoding='utf-8') as report:
            for row in csv.DictReader(report):
                self.assertEqual(row['Collection'] == 'Paper', bool(row['Findings subtopic']), row['Title'])
        papers = [r for r in self.records() if not r['book']]
        self.assertEqual(len({r['area'] for r in papers}), 9)
        self.assertEqual(len({r['finding'] for r in papers}), 28)
        self.assertTrue(all(r['findingTitle'] and r['subtopic'] for r in papers))
        self.assertFalse(any('area' in r for r in self.records() if r['book']))
        page = self.site / 'findings.html'
        original = page.read_text(encoding='utf-8')
        page.write_text(original.replace('Explore 8 papers', 'Explore 80 papers', 1), encoding='utf-8')
        self.assertIn('Wrong paper count', self.cli('--check', status=2))
        page.write_text(original.replace('href="#retrieval"', 'href="#unknown"', 1), encoding='utf-8')
        self.assertIn('fragment links', self.cli('--check', status=2))
        first = original.split('<details class="reading">', 1)[1].split('</details>', 1)[0]
        page.write_text(original.replace('</article>', '<details class="reading">' + first +
                                        '</details></article>', 1), encoding='utf-8')
        self.assertIn('Duplicate Findings assignment', self.cli('--check', status=2))

    def test_index_drives_catalogue(self):
        page = self.site / 'findings.html'
        original = page.read_text(encoding='utf-8')
        page.write_text(original.replace('Retrieval and question answering', 'New area', 1)
                        .replace('Adaptive retrieval', 'New topic', 1), encoding='utf-8')
        self.cli('--allow-removals')
        papers = [r for r in self.records() if r.get('finding') == 'retrieval']
        self.assertTrue(papers)
        self.assertTrue(all((r['area'], r['findingTitle']) == ('New area', 'New topic') for r in papers))
        page.write_text(original.replace('href="#retrieval"', 'href="#kgqa"', 1), encoding='utf-8')
        self.assertIn('repeated Findings topic', self.cli('--check', status=2))

    def test_topic_links_across_pages(self):
        findings = self.site / 'findings.html'
        index, _ = importer.assignments(findings)
        articles = dict(re.findall(r'<article id="([^"]+)">(.*?)</article>',
                                   findings.read_text(encoding='utf-8'), re.S))
        for key in index:
            self.assertIn(f'publications.html?finding={key}#matches', articles[key])
        resources = (self.site / 'resources.html').read_text(encoding='utf-8')
        cards = re.findall(r'<article[^>]* id="([^"]+)"[^>]*>(.*?)</article>', resources, re.S)
        self.assertIn('drift-inspector', dict(cards))
        for project, card in cards:
            links = re.findall(r'href="findings.html#([^"]+)">([^<]+)</a>', card)
            self.assertEqual(len(links), 1, project)
            key, label = links[0]
            self.assertEqual(index[key][1], unescape(label), project)
            self.assertIn(f'resources.html#{project}"', articles[key], project)
        home = (self.site / 'index.html').read_text(encoding='utf-8')
        for key, title in re.findall(r'href="findings.html#([^"]+)"><h3>([^<]+)</h3>', home):
            self.assertEqual(index[key][1], unescape(title))

    def test_supplement_yields_to_workbook(self):
        supplement = json.loads((self.site / 'tools/catalogue-edits.json').read_text())['supplement']
        record = dict(supplement[0], rank='A')
        records = [record]
        importer.apply_catalogue_edits(self.site, records)
        self.assertEqual(len(records), len(supplement))
        self.assertIn(record, records)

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
        self.assertEqual(next(r for r in records if r['year'] == 2027)['url'], '')
        self.assertIn('2028: 0 papers', importer.chart(records))
        sheet['J1'] = 'year'
        with self.assertRaisesRegex(ValueError, 'Duplicate header'):
            importer.read_records(sheet)


if __name__ == '__main__':
    unittest.main()
