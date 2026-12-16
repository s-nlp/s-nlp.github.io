"""Build the publication archive, coverage report and homepage from XLSX. See README.md."""
import argparse
import csv
from html import escape
import hashlib
import io
import sys
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit
from urllib.request import urlopen
from zipfile import BadZipFile

import openpyxl

from findings import assignments, paper_key
import publication_pages
import discovery

# Keep historical ?topic= bookmarks working. Only Findings determines public labels.
LEGACY_TOPICS = {
    "Uncertainty & reliability": r"uncertain|hallucinat|truthful|confidence|factual|self.consisten|veracity|fact.check|calibrat",
    "Retrieval & question answering": r"retriev|question.answer|kgqa|\brag\b|search engine",
    "Text style & safety": r"detox|toxic|style transfer|hate speech|privacy|offensive|abusiv|watermark|unlearning|misalignment",
    "Lexical semantics & knowledge graphs": r"lexic|taxonomy|taxonomi|hypernym|synonym|thesaur|word sense|semantic relation|entity link|knowledge graph|disambiguat|word embedding",
    "Multilingual NLP": r"multiling|cross.ling|low.resource|russian|tatar|turkic|translat|russ[eE]",
    "Sentiment & emotion": r"sentiment|emotion|affect|opinion|absa",
    "Efficient language models": r"compress|efficient|backpropagat|fine.tun|tensor|kronecker|sparse|lora|distill|accelerat",
    "Scientific text analysis": r"scientific|research paper|scholarly|literature review",
}
# Two historic entries do not have a parenthesized year.
SPECIAL = {
    "Methods for Detoxification": ("A. Methods for", "Methods for"),
    "Fighting with the Sparsity": ("A.: Fighting", "Fighting"),
}


def fields(citation):
    """Split the group citation format. Explicit Authors and Title cells take priority."""
    match = re.search(r"\((?:19|20)\d\d[a-z]?\)\s*[.:,]?\s*", citation)
    if match:
        authors, rest = citation[:match.start()], citation[match.end():]
    else:
        for clue, (boundary, start) in SPECIAL.items():
            if clue in citation and boundary in citation:
                pos = citation.index(start, citation.index(boundary))
                authors, rest = citation[:pos], citation[pos:]
                break
        else:
            return None
    title = re.split(r"(?<=[?!])\.?\s+(?=In |Proceedings)|\.\s+|\s+//\s+", rest.strip(), maxsplit=1)[0]
    return authors.rstrip(' ,:'), title.strip(' .')


ROOT = Path(__file__).resolve().parents[1]
REQUIRED = {'type', 'year', 'rank', 'short', 'bibliographical information'}
CITATION = 'bibliographical information'
PAPER_FIELDS = {'contribution': 'contribution', 'research impact': 'impact',
                'potential application': 'application', 'abstract': 'abstract',
                'abstract source': 'source', 'figure caption': 'caption', 'method': 'method', 'aliases': 'aliases'}


def clean(value):
    return ' '.join(str(value if value is not None else '').split())


def source_file(source):
    """Fetch the XLSX export, including cell hyperlinks. Never save the raw workbook."""
    match = re.fullmatch(r'https://docs\.google\.com/spreadsheets/d/([\w-]+)(?:[/?#].*)?', source)
    if not match:
        return Path(source)
    url = f'https://docs.google.com/spreadsheets/d/{match[1]}/export?format=xlsx'
    with urlopen(url, timeout=60) as response:
        return io.BytesIO(response.read())


def warn(row, message):
    print(f'Row {row}: {message}', file=sys.stderr)


def read_records(sheet):
    """Interpret only the selected worksheet. Report every nonblank excluded row."""
    cols = {}
    for cell in sheet[1]:
        name = clean(cell.value).casefold()
        if name in REQUIRED | {'topic', 'title', 'authors', 'url', 'permalink'} or name in PAPER_FIELDS:
            if name in cols:
                raise ValueError(f'Duplicate header: {name}')
            cols[name] = cell.column - 1
    missing = REQUIRED - cols.keys()
    if missing:
        raise ValueError(f'{sheet.title}: missing headers {sorted(missing)}. Check --sheet.')

    records, seen = [], {}
    for number, row in enumerate(sheet.iter_rows(min_row=2), 2):
        def get(name):
            return clean(row[cols[name]].value) if name in cols else ''

        if not any(get(name) for name in cols):
            continue
        citation = get(CITATION)
        year_text = get('year').removesuffix('.0')
        if not re.fullmatch(r'(19|20)[0-9]{2}', year_text):
            warn(number, 'skipping missing or invalid Year')
            continue
        year = int(year_text)
        parsed = fields(citation) or ('', '')
        authors = get('authors') or parsed[0]
        title = get('title') or parsed[1]
        if not citation or not authors or not title:
            warn(number, 'skipping incomplete citation (expected Authors (Year): Title. Venue.)')
            continue
        marker = re.search(r'\(((?:19|20)\d\d)[a-z]?\)', citation)
        if marker and int(marker[1]) != year:
            warn(number, f'citation says {marker[1]}, using Year {year}')

        venue = get('short')
        if title.startswith('BALI: Enhancing Biomedical Language Representations') and fields(venue):
            warn(number, 'misplaced citation in Short, using SIGIR for BALI')
            venue = 'SIGIR'
        normalized = unicodedata.normalize('NFKC', title).casefold()
        key = (year, (venue or citation).casefold(), ''.join(c for c in normalized if c.isalnum()))
        if key in seen:
            warn(number, f'duplicate appearance, keeping row {seen[key]}')
            continue
        seen[key] = number
        kind = get('type') or 'Conference'
        if not get('type'):
            warn(number, 'blank Type, assuming Conference')
        rank = get('rank')
        topics = [s.strip() for s in get('topic').split('|') if s.strip()]
        legacy = topics or [name for name, pattern in LEGACY_TOPICS.items() if re.search(pattern, title, re.I)]
        hyperlink = row[cols[CITATION]].hyperlink
        url = get('url') or (hyperlink.target if hyperlink else '') or ''
        try:
            parsed_url = urlsplit(url)
            valid_url = parsed_url.scheme in ('http', 'https') and parsed_url.hostname
        except ValueError:
            valid_url = False
        if url and not valid_url:
            warn(number, 'ignoring invalid publication link')
            url = ''
        records.append(dict(
            year=year, title=title, authors=authors, citation=citation, venue=venue,
            rank=rank if rank not in ('', '-') else 'Unranked',
            topics=legacy or ['Other NLP research'], kind=kind,
            book=bool(re.search(r'volume|monograph|\bbook\b|thesis', kind, re.I)), url=url))
        if get('permalink'):
            records[-1]['permalink'] = get('permalink')
        notes = {key: get(name) for name, key in PAPER_FIELDS.items() if get(name)}
        if notes:
            records[-1]['paperNotes'] = notes
        if topics:
            records[-1]['keywords'] = topics
    if not records:
        raise ValueError('No publishable records found')
    return records


def read_js(path, name):
    prefix = f'const {name} = '
    text = path.read_text(encoding='utf-8').strip()
    if not text.startswith(prefix):
        raise ValueError(f'Unexpected data format in {path}')
    return json.loads(text[len(prefix):].removesuffix(';'))


def identity(record):
    # Same field order as JSON.stringify in paperCard().
    return tuple(record[k] for k in ('year', 'venue', 'title', 'citation'))


def apply_catalogue_edits(root, records):
    """Keep verified omissions until the corresponding records reach the workbook."""
    edits = json.loads((root / 'tools/catalogue-edits.json').read_text(encoding='utf-8'))
    def title_key(title):
        return ''.join(c for c in unicodedata.normalize('NFKC', title).casefold() if c.isalnum())

    for record in records:
        record['title'] = edits['titles'].get(record['title'], record['title'])
        venue = edits.get('venues', {}).get(record['title'])
        if venue and record['venue'] == venue['old']:
            record['venue'] = venue['new']
            record['citation'] = record['citation'].replace(venue['old'], venue['new'])
            record.setdefault('permalink', venue['permalink'])
        if record['title'].startswith('Proceedings of TextGraphs-17:'):
            record.update(book=True, kind='Edited volume')
    titles = {title_key(r['title']) for r in records}
    urls = {r['url'] for r in records}
    for extra in edits['supplement']:
        if title_key(extra['title']) not in titles and extra['url'] not in urls:
            records.append(extra)
    records.sort(key=lambda r: -r['year'])


def classify_and_report(records, previews, index, topics):
    """Use the same URL as the publication card, including any curated preview override."""
    seen = set()
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(['Year', 'Collection', 'Venue', 'Title', 'Publication URL', 'Link type',
                     'Text type', 'Text source', 'Visual', 'Visual source', 'Findings topic', 'Findings subtopic'])
    for record in records:
        year, venue, title, _ = identity(record)
        preview = previews.get(identity(record), {})
        visual = preview.get('visual', {})
        url = preview.get('url') or record['url']
        record['legacyTopics'] = record.pop('topics')
        placement = ('', '')
        if not record['book']:
            key = paper_key(url)
            if key in topics:
                placement = topics[key]
                finding, subtopic = placement
                area, label = index[finding]
                record.update(area=area, finding=finding, findingTitle=label, subtopic=subtopic)
                seen.add(key)
            else:
                print(f'Needs Findings assignment: {year} {title}', file=sys.stderr)
        writer.writerow([year, 'Volume or thesis' if record['book'] else 'Paper', venue,
                         title, url, preview.get('linkLabel') or ('Publication' if url else 'Unlocated'),
                         preview.get('proseLabel') or ('Abstract excerpt' if preview.get('text') else ''),
                         preview.get('textSource', ''), visual.get('label', ''), visual.get('source', ''), *placement])
    for key in sorted(topics.keys() - seen):
        print(f'Findings reference absent from archive: {key}', file=sys.stderr)
    print(f'{len(seen)} distinct paper links matched in Findings')
    return out.getvalue()


def chart(records):
    """Static equivalent of drawChart, including gaps since the group was founded."""
    counts = Counter(r['year'] for r in records if not r['book'] and r['year'] >= 2019)
    peak = max(counts.values(), default=1)
    bars = []
    for year in range(2019, max(counts, default=2018) + 1):
        n = counts[year]
        noun = 'paper' if n == 1 else 'papers'
        bars.append(f'<a class="col" href="publications.html?year={year}" '
                    f'aria-label="{year}: {n} {noun}"><b>{n}</b>'
                    f'<i style="height:{100*n/peak:.2f}px"></i><span>{year}</span></a>')
    return ''.join(bars)


def build(root, records, allow_removals=False):
    """Validate before writing. A partial export must not erase the archive."""
    catalogue = root / 'assets/publications.js'
    preview_path = root / 'assets/paper-previews.js'
    previews = {tuple(json.loads(k)): v for k, v in read_js(preview_path, 'paperPreviews').items()}
    current = set(map(identity, records))
    prior_records = read_js(catalogue, 'publications') if catalogue.exists() else []
    previous = set(map(identity, prior_records))
    removed = previous - current
    for key in sorted(removed):
        print('Removed or changed:', *key[:3], file=sys.stderr)
    if removed and not allow_removals:
        raise ValueError('Review changed or missing records before using --allow-removals')
    print(f'{len(records)} records, {len(current - previous)} new or changed, '
          f'{len(current - previews.keys())} without previews, '
          f'{len(previews.keys() - current)} unmatched preview keys')
    records = [record.copy() for record in records]
    index, topics = assignments(root / "findings.html")
    report = classify_and_report(records, previews, index, topics)
    publication_pages.assign_slugs(records, prior_records)
    copy_script = 'assets/cite.js?v=' + hashlib.sha256((root / 'assets/cite.js').read_bytes()).hexdigest()[:12]
    library = discovery.Library(root, records, previews, identity)
    outputs = publication_pages.generate(root, records, previews, identity, library,
                                         (root / 'publications.html').read_text(encoding='utf-8'), copy_script)
    search = library.search_index()
    outputs[root / 'assets/paper-search.js'] = search
    data = 'const publications = ' + json.dumps(records, ensure_ascii=False, indent=2) + ';\n'
    outputs.update({catalogue: data, root / "tools/publication-coverage.csv": report})
    versions = {'paper-search.js': search.encode(), 'publications.js': data.encode(), 'paper-previews.js': preview_path.read_bytes(),
                'bibtex.js': (root / 'assets/bibtex.js').read_bytes(),
                'cite.js': (root / 'assets/cite.js').read_bytes(),
                'site.js': (root / 'assets/site.js').read_bytes()}
    if (root / 'assets/findings.js').exists():
        versions['findings.js'] = (root / 'assets/findings.js').read_bytes()
    css = hashlib.sha256((root / 'assets/site.css').read_bytes()).hexdigest()[:12]
    for path in sorted(root.glob('*.html')):
        if path in outputs:
            continue
        html = path.read_text(encoding='utf-8')
        html = publication_pages.site_head(path.name, html)
        html = library.route(path.name, html)
        html = re.sub(r'href="assets/site\.css(?:\?v=[\w.-]+)?"', f'href="assets/site.css?v={css}"', html)
        if path.name == 'publications.html':
            # Link all records even when scripts or interactive pagination are unavailable.
            links = ''.join(f'<li><a href="papers/{r["slug"]}.html">{r["year"]} · {escape(r["title"])}</a></li>\n'
                            for r in records)
            html = re.sub(r'<noscript>.*?</noscript>', lambda _: '<noscript><ul>\n' + links +
                          '</ul></noscript>', html, flags=re.S)
        if path.name == 'index.html':
            html, count = re.subn(r'(<div id="chart">).*?(</div>)',
                                  lambda m: m[1] + chart(records) + m[2], html, flags=re.S)
            if count != 1:
                raise ValueError('Expected one homepage chart')
        if 'assets/publications.js' in html:
            for name, content in versions.items():
                version = hashlib.sha256(content).hexdigest()[:12]
                src = f'src="assets/{name}'
                html = re.sub(re.escape(src) + r'(?:\?v=[\w.-]+)?"', f'{src}?v={version}"', html)
        outputs[path] = html
    for required in ['index.html', 'publications.html']:
        if root / required not in outputs:
            raise ValueError(f'Missing catalogue script on {required}')
    return outputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workbook', help='local .xlsx file or accessible Google Sheets URL')
    parser.add_argument('--sheet', help='exact worksheet name (default: first tab)')
    parser.add_argument('--check', action='store_true', help='write nothing, exit 1 for stale outputs')
    parser.add_argument('--allow-removals', action='store_true', help='permit changed or deleted identities')
    args = parser.parse_args()
    try:
        book = openpyxl.load_workbook(source_file(args.workbook), data_only=True)
        sheet = book[args.sheet] if args.sheet else book.worksheets[0]
        print('Worksheet:', sheet.title)
        records = read_records(sheet)
        book.close()
        apply_catalogue_edits(ROOT, records)
        outputs = build(ROOT, records, args.allow_removals)
        changed = False
        for path, text in outputs.items():
            data = text.encode('utf-8')
            if path.exists() and path.read_bytes() == data:
                continue
            changed = True
            print('Would update' if args.check else 'Updating', path.relative_to(ROOT))
            if not args.check:
                path.parent.mkdir(parents=True, exist_ok=True)
                with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
                    temp.write(data)
                staged = Path(temp.name)
                staged.chmod(0o644)
                staged.replace(path)
        return int(args.check and changed)
    except (ValueError, KeyError, OSError, BadZipFile, openpyxl.utils.exceptions.InvalidFileException) as error:
        hint = ' Try downloading an Excel file locally.' if isinstance(error, (OSError, BadZipFile)) else ''
        parser.error(f'{error}.{hint}')


if __name__ == '__main__':
    sys.exit(main())
