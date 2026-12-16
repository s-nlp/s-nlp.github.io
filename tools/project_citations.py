"""Export current website citations for project READMEs, dataset cards and CFF files.

Run after the workbook import. This command only writes to stdout. It never
publishes changes to another repository or assumes the project and paper
authors are identical.
"""
import argparse
from html import unescape
import json
from pathlib import Path
import re
import sys

import bibtex
from publication_pages import BASE, people, plain

ROOT = Path(__file__).resolve().parents[1]


def citation(root, slug):
    data = (root / 'assets/publications.js').read_text(encoding='utf-8')
    records = json.loads(data.split(' = ', 1)[1].strip().removesuffix(';'))
    record = next((r for r in records if r['slug'] == slug), None)
    if not record:
        raise ValueError(f'Unknown publication {slug}')
    cache = bibtex.read_cache(root)
    if slug in cache:
        item = cache[slug]
        if item['signature'] != bibtex.fingerprint(record, item['source'], item['text']):
            raise ValueError(f'Review outdated BibTeX for {slug}')
        fields = bibtex.fields(item['source'], item['text'])
        origin = bibtex.provider(item['source'])
    else:
        item = record['generatedBibtex']
        fields = {}
        origin = 'Generated from the ' + item['origin']
    page = (root / 'papers' / (slug + '.html')).read_text(encoding='utf-8')
    entry = re.search(r'<pre id="bib-entry">(.*?)</pre>', page, re.S)
    if not entry or unescape(entry[1]) != item['text']:
        raise ValueError(f'Rebuild the paper page for {slug} before exporting')
    return record, item, fields, origin


def markdown(root, slug):
    r, item, _, origin = citation(root, slug)
    url = BASE + 'papers/' + slug + '.html'
    return (f'[{r["title"]}]({url})\n\n[BibTeX]({url}#cite) · {origin}\n\n'
            f'```bibtex\n{item["text"].rstrip()}\n```')


def preferred(root, slug):
    r, item, fields, _ = citation(root, slug)
    if not fields or r['book']:
        raise ValueError('CFF export requires a verified article or conference paper')
    authors = []
    for name in people(r, fields):
        if ', ' in name:
            family, given = name.split(', ', 1)
        elif name.count(' ') == 1 and bibtex.provider(item['source']) == 'DBLP':
            given, family = name.split()
        else:
            raise ValueError(f'Review author name for CFF export: {name}')
        authors.append({'family-names': family, 'given-names': given})
    ref = {'type': 'article' if 'journal' in fields else 'conference-paper',
           'authors': authors, 'title': r['title'], 'year': int(fields['year']),
           'url': BASE + 'papers/' + slug + '.html'}
    for field in ('doi', 'journal', 'collection-title'):
        value = fields.get('booktitle' if field == 'collection-title' else field)
        if value:
            ref[field] = plain(value)
    return ref


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('slugs', nargs='+', help='Permanent filename(s) without papers/ or .html')
    parser.add_argument('--cff', type=Path, help='Existing project CITATION.cff (requires PyYAML)')
    args = parser.parse_args()
    if args.cff:
        if len(args.slugs) != 1:
            parser.error('Choose one preferred publication')
        import yaml
        project = yaml.safe_load(args.cff.read_text(encoding='utf-8'))
        if not isinstance(project, dict) or project.get('cff-version') != '1.2.0':
            parser.error('Supply a CFF 1.2.0 project file')
        project['preferred-citation'] = preferred(ROOT, args.slugs[0])
        print(yaml.safe_dump(project, allow_unicode=True, sort_keys=False), end='')
    else:
        print('\n\n'.join(markdown(ROOT, slug) for slug in args.slugs))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError) as exc:
        sys.exit(str(exc))
