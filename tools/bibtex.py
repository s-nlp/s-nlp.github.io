"""Store reviewed ACL Anthology and DBLP exports and format other catalogue citations."""
import argparse
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
CACHE = 'assets/bibtex.js'
PREFIX = 'const bibliography = '
ACL = r'https://aclanthology\.org/([\w.-]+)(?:\.bib|/#citeBibtex)'
DBLP = r'https://api\.dblp\.org/v1/rec/([A-Za-z0-9_./-]+)\.bib'


def provider(url):
    if re.fullmatch(ACL, url):
        return 'ACL Anthology'
    if re.fullmatch(DBLP, url) and '..' not in url:
        return 'DBLP'
    raise ValueError(f'Unsupported BibTeX source {url}')


def fields(source, text):
    """Check the official record ID and required fields. Never reserialize the entry."""
    origin = provider(source)
    entry = re.fullmatch(r'@(\w+)\{([^,\s]+),\s*(.*?)\s*\}\s*', text, re.S)
    if not entry or re.search(r'(?m)^\s*@\w+\s*\{', entry[3]):
        raise ValueError(f'Expected one BibTeX record from {source}')
    parts = re.split(r'(?:^|,\s*\n)\s*(\w+)\s*=\s*', entry[3])
    values = {}
    for key, raw in zip(parts[1::2], parts[2::2]):
        raw = raw.strip().rstrip(',').strip()
        values[key.lower()] = raw[1:-1] if raw.startswith(('{', '"')) else raw
    if not (values.get('title') and (values.get('author') or values.get('editor'))
            and re.fullmatch(r'\d{4}', values.get('year', ''))):
        raise ValueError(f'Incomplete BibTeX from {source}')
    if origin == 'ACL Anthology':
        expected = 'https://aclanthology.org/' + re.fullmatch(ACL, source)[1] + '/'
        if values.get('url') != expected:
            raise ValueError(f'ACL Anthology ID mismatch at {source}')
    else:
        key = re.fullmatch(DBLP, source)[1]
        if entry[2] != 'DBLP:' + key or values.get('biburl') != f'https://dblp.org/rec/{key}.bib':
            raise ValueError(f'DBLP key mismatch at {source}')
    return values


def fingerprint(record, source, text):
    # A changed citation must be reviewed again before reusing its saved export.
    data = [record[k] for k in ('year', 'venue', 'title', 'citation')]
    return hashlib.sha256(json.dumps(data + [source, text]).encode()).hexdigest()


def _tex(value):
    """Treat workbook prose as literal text, including punctuation special to TeX."""
    escapes = {c: '\\' + c for c in '#$%&_{}'}
    escapes.update({'\\': r'\textbackslash{}', '~': r'\textasciitilde{}', '^': r'\textasciicircum{}'})
    return ''.join(escapes.get(c, c) for c in ' '.join(value.split()))


def _person(name):
    # Older catalogue rows contain names like "Panchenko A." and "Meyer C. M.".
    initials = re.fullmatch(r'([^,]+?)\s+((?:[A-Z]\.\s*)+)', name)
    return f'{initials[1]}, {initials[2]}' if initials else name


def from_citation(record, names, details):
    """Generate an independent entry for the specific appearance, never a related preview."""
    kind = record['kind'].lower()
    role = 'editor' if kind.startswith('edited') else 'author'
    values = {'title': record['title'], role: ' and '.join(_person(n) for n in names),
              'year': str(record['year'])}
    values.update(details)
    if 'howpublished' in values or 'non-archival' in kind:
        entry = 'misc'
        if 'non-archival' in kind:
            values.setdefault('note', 'Non-archival')
    elif role == 'editor':
        entry = 'proceedings'
    elif record['book']:
        entry = 'book' if 'publisher' in values else 'misc'
    elif kind.startswith('journal'):
        entry = 'article'
    else:
        entry = 'inproceedings'

    venue_field = {'article': 'journal', 'inproceedings': 'booktitle', 'misc': 'howpublished'}.get(entry)
    if venue_field and not values.get(venue_field):
        if record['venue']:
            values[venue_field] = record['venue']
        else:
            entry = 'misc'
    if not details and record['url']:
        values['url'] = record['url']
        if record['url'].startswith('https://doi.org/'):
            values['doi'] = record['url'].split('doi.org/', 1)[1]

    lines = []
    for field, raw in values.items():
        value = _tex(raw)
        if field == 'title':
            value = '{' + value + '}'  # Preserve acronym and model-name capitalization.
        if field in ('doi', 'url') and not re.search(r'[{}\\\s]', raw):
            value = raw
        lines.append('  ' + field + ' = {' + value + '}')
    text = '@' + entry + '{snlp-' + record['slug'] + ',\n' + ',\n'.join(lines) + '\n}\n'
    origin = 'catalogue citation'
    if record['venue'] == 'ICML' and details.get('url', '').startswith('https://proceedings.mlr.press/'):
        origin = 'ICML proceedings (PMLR)'
    return {'text': text, 'origin': origin}, values


def read_cache(root):
    data = (root / CACHE).read_text(encoding='utf-8')
    if not data.startswith(PREFIX):
        raise ValueError(f'Malformed {CACHE}')
    return json.loads(data[len(PREFIX):].strip().removesuffix(';'))


def write_cache(root, cache):
    data = json.dumps(cache, ensure_ascii=False, indent=2, sort_keys=True)
    (root / CACHE).write_bytes((PREFIX + data + ';\n').encode())


class CitationBlock(HTMLParser):
    """Some legacy Anthology records expose BibTeX only on their landing page."""
    active = False
    text = ''

    def handle_starttag(self, tag, attrs):
        if tag == 'pre' and dict(attrs).get('id') == 'citeBibtexContent':
            self.active = True

    def handle_endtag(self, tag):
        if tag == 'pre':
            self.active = False

    def handle_data(self, data):
        if self.active:
            self.text += data


def fetch(source):
    provider(source)
    url = source.split('#')[0]
    with urlopen(url, timeout=30) as response:
        if response.geturl().split('#')[0] != url:
            raise ValueError('Use the direct source URL')
        text = response.read(2_000_000).decode()
    if source.endswith('/#citeBibtex'):
        block = CitationBlock()
        block.feed(text)
        text = block.text
    fields(source, text)
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('slug', help='publication filename without papers/ or .html')
    parser.add_argument('source', help='direct ACL Anthology or DBLP API BibTeX URL')
    parser.add_argument('--save', action='store_true', help='save the reviewed match')
    args = parser.parse_args()
    catalogue = (ROOT / 'assets/publications.js').read_text(encoding='utf-8')
    records = json.loads(catalogue.removeprefix('const publications = ').strip().removesuffix(';'))
    record = next((r for r in records if r['slug'] == args.slug), None)
    if not record:
        parser.error('Unknown publication slug. Run the workbook import first.')
    try:
        text = fetch(args.source)
        print(record['citation'], '\n\n', text, sep='')
        if args.save:
            cache = read_cache(ROOT)
            cache[args.slug] = dict(source=args.source, text=text,
                                    signature=fingerprint(record, args.source, text))
            write_cache(ROOT, cache)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
