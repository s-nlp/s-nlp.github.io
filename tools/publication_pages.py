"""Static, crawlable publication pages. No network requests during the build."""
from collections import Counter
import hashlib
from html import escape, unescape
import json
import re
import sys
import unicodedata

import bibtex


BASE = 'https://s-nlp.github.io/'
DESCRIPTIONS = {
    'index.html': 'The S-NLP research group studies how language models represent knowledge, retrieve evidence and express uncertainty. Explore our results, papers and tools.',
    'publications.html': 'Search S-NLP papers, edited volumes and theses by title, author, research area, topic, year or venue. Find publication links and BibTeX citations.',
    'findings.html': 'Explore S-NLP research findings on retrieval, uncertainty, lexical semantics, multilingual NLP and more, with figures and reading lists by topic.',
    'resources.html': 'Explore Drift Inspector and find datasets, models and software from S-NLP and collaborators, including LM-Polygraph, BRIGHTER and ParaDetox.',
    'events.html': 'Browse NLP conferences, workshops and shared tasks organized by Alexander Panchenko and collaborators.',
    'courses.html': 'Explore courses and teaching materials in natural language processing and machine learning from the S-NLP research group.',
    'contact.html': 'Contact Professor Alexander Panchenko, read his biography and awards, and learn about thesis supervision for prospective master’s and PhD students.',
    'alumni.html': 'Browse master’s and doctoral theses, research topics and publications of students supervised by Alexander Panchenko and collaborators.',
}
for i in range(5):
    filename = 'top-papers' + (f'-{i+1}' if i else '') + '.html'
    DESCRIPTIONS[filename] = (f'Explore papers ranked {10*i+1}–{10*i+10} by citation count in the '
                              'S-NLP collection, with their contributions, research impact and potential applications.')


def slugify(text):
    ascii_text = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode()
    return re.sub('[^a-z0-9]+', '-', ascii_text.lower()).strip('-')


def assign_slugs(records, previous):
    """Reuse published paths. Never use row numbers, ranking or display order as IDs."""
    def key(r):
        return r['year'], r['venue'], r['title'].casefold()

    counts = Counter(map(key, previous))
    exact = {(key(r), r['citation']): r['slug'] for r in previous if r.get('slug')}
    old = {key(r): r['slug'] for r in previous if r.get('slug') and counts[key(r)] == 1}
    reserved = set(exact.values())
    used = set()
    for r in sorted(records, key=lambda x: (key(x), x['citation'])):
        slug = r.pop('permalink', '') or exact.get((key(r), r['citation'])) or old.get(key(r))
        if not slug:
            name = r['title'].partition(':')[0]
            title = slugify(name if len(name) >= 4 else r['title']) or 'publication'
            words = title.split('-')[:8]
            while len(words) > 1 and words[-1] in {'a', 'an', 'the', 'of', 'and', 'for', 'in', 'on', 'with', 'to'}:
                words.pop()
            slug = str(r['year']) + '-' + '-'.join(words)[:70].rstrip('-')
            if slug in reserved or slug in used:
                slug += '-' + (slugify(r['venue'] or r['kind']) or 'paper')
            if slug in reserved or slug in used:
                slug += '-' + hashlib.sha256(r['citation'].encode()).hexdigest()[:10]
        if not re.fullmatch('[a-z0-9]+(?:-[a-z0-9]+)*', slug) or slug in used:
            raise ValueError(f'Invalid or repeated publication permalink: {slug}')
        used.add(slug)
        r['slug'] = slug


def metadata(title, description, url, schema, image=None):
    info = {'@context': 'https://schema.org', 'name': title, 'url': url,
            'description': description, **schema}
    tags = [f'<link rel="canonical" href="{escape(url)}">',
            f'<meta name="description" content="{escape(description)}">']
    og = {'site_name': 'S-NLP research group', 'url': url, 'title': title,
          'description': description, 'type': 'article' if '/papers/' in url else 'website'}
    if image:
        info['image'] = og['image'] = image
    tags.extend(f'<meta property="og:{k}" content="{escape(v)}">' for k, v in og.items())
    tags.append('<meta name="twitter:card" content="summary">')
    payload = json.dumps(info, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')
    tags.append(f'<script type="application/ld+json">{payload}</script>')
    return '\n'.join(tags)


def site_head(name, html):
    if name not in DESCRIPTIONS:
        return html
    url = BASE if name == 'index.html' else BASE + name
    title = unescape(re.search(r'<title>(.*?)</title>', html)[1])
    kind = {'index.html': 'WebSite', 'contact.html': 'ContactPage'}.get(name, 'CollectionPage')
    schema = {'@type': kind, 'publisher': {'@type': 'ResearchOrganization',
                                         'name': 'S-NLP research group', 'url': BASE}}
    head = metadata(title, DESCRIPTIONS[name], url, schema)
    html = re.sub(r'<!-- metadata -->.*?<!-- /metadata -->\n?', '', html, flags=re.S)
    return html.replace('</head>', '<!-- metadata -->\n' + head + '\n<!-- /metadata -->\n</head>', 1)


def plain(value):
    """Decode common TeX accents for search metadata only. The clipboard gets the original export."""
    value = value.replace(r'\_', '_').replace(r'\ss', 'ß').replace(r'\l', 'ł').replace(r'\i', 'i')
    value = value.replace(r'\ensuremath', '').replace('{', '').replace('}', '')
    accents = dict(zip("'\"~\x60vcu", '\u0301\u0308\u0303\u0300\u030c\u0327\u0306'))
    value = re.sub(r'\\([\'"~\x60vcu])\s*([a-zA-Z])', lambda m: m[2] + accents[m[1]], value)
    return unicodedata.normalize('NFC', ' '.join(value.split()))


def people(record, fields):
    author = fields.get('author') or fields.get('editor')
    if author:
        return [plain(s) for s in re.split(r'\s+and\s+', author)]
    text = re.sub(r',?\s+(?:and|&)\s+', ', ', record['authors'].replace('_', ' '))
    # Keep initials in "Surname, A. B." attached to the preceding surname.
    return [s.strip() for s in re.split(r',\s*(?!\s*(?:[A-Z]\.\s*)+(?:,|$))', text) if s.strip()]


def publication_metadata(r, fields, url, preview):
    people_list = people(r, fields)
    role = 'editor' if r['kind'].lower().startswith('edited') else 'author'
    kind = 'Book' if r['book'] else 'ScholarlyArticle'
    if 'thesis' in r['title'].lower() and r['book']:
        kind = 'Thesis'
    year = fields.get('year', str(r['year']))
    tags = [('title', r['title']), ('publication_date', year)] + [(role, p) for p in people_list]
    schema = {'@type': kind, 'datePublished': year,
              role: [{'@type': 'Person', 'name': p} for p in people_list]}
    for field, tag in [('booktitle', 'conference_title'), ('journal', 'journal_title'),
                       ('volume', 'volume'), ('number', 'issue'), ('doi', 'doi'), ('isbn', 'isbn')]:
        if fields.get(field):
            value = plain(fields[field])
            tags.append((tag, value))
            if field == 'doi':
                schema['identifier'] = 'https://doi.org/' + value
            if field in ('booktitle', 'journal'):
                schema['isPartOf'] = {'@type': 'Periodical' if field == 'journal' else 'Book', 'name': value}
    pages = re.fullmatch(r'(\d+)--(\d+)', fields.get('pages', ''))
    if pages:
        tags.extend([('firstpage', pages[1]), ('lastpage', pages[2])])
    if r.get('area'):
        schema['about'] = [r['area'], r['findingTitle']]
    if fields.get('url', '').startswith('https://aclanthology.org/'):
        schema['sameAs'] = fields['url']
        tags.append(('pdf_url', fields['url'].rstrip('/') + '.pdf'))
    description = preview.get('text') or r['citation']
    description = ' '.join(description.split())
    if len(description) > 168:
        end = description.rfind('. ', 75, 168)
        description = description[:end+1] if end > 0 else description[:167].rsplit(' ', 1)[0].rstrip('.,;:') + '…'
    visual = preview.get('visual', {})
    image = visual.get('fullImage') or visual.get('image')
    return metadata(r['title'], description, url, schema, BASE + image if image else None) + '\n' + '\n'.join(
        f'<meta name="citation_{name}" content="{escape(value)}">' for name, value in tags)


def paper_page(r, preview, item, fields, canonical, header, footer, css, script):
    title = escape(r['title'])
    head = publication_metadata(r, fields, canonical, preview)
    info = ' · '.join(escape(str(s)) for s in (r['year'], r['venue'], r['kind']) if s)
    target = preview.get('url') or r['url']
    # Some archive previews link to another edition. Use the reviewed edition on this page.
    if fields.get('doi') and 'source' in item and bibtex.provider(item['source']) == 'DBLP':
        target = 'https://doi.org/' + plain(fields['doi'])
    actions = []
    if target:
        label = preview.get('linkLabel') or 'View publication'
        actions.append(f'<a href="{escape(target)}">{escape(label)}</a>')
    if r.get('finding'):
        actions.append(f'<a href="../findings.html#{r["finding"]}">{escape(r["findingTitle"])}</a>')
    note = ''
    label = ''
    if 'origin' in item:
        label = f' data-origin="{escape(item["origin"])}"'
        credit = f'<small>Generated from the {escape(item["origin"])}</small>'
    else:
        source = escape(item['source'])
        authority = bibtex.provider(item['source'])
        credit = f'<a href="{source}">BibTeX from {authority}</a>'
        if fields['year'] != str(r['year']):
            note = f'<p class="edition-year">{authority} lists {fields["year"]} as the publication year for this edition.</p>'
    citation = f'''{note}<div class="citation-tools"><button class="bib-copy" type="button"{label} hidden>Copy BibTeX</button>
{credit}</div>
<details><summary>View BibTeX</summary><pre id="bib-entry">{escape(item['text'], quote=False)}</pre></details>'''
    excerpt = ''
    if preview.get('text'):
        label = escape(preview.get('proseLabel') or 'Abstract excerpt')
        link = preview.get('textSource') or target
        if link:
            label = f'<a href="{escape(link)}">{label}</a>'
        excerpt = f'<p class="excerpt"><strong>{label}</strong> {escape(preview["text"])}</p>'
    figure = ''
    visual = preview.get('visual')
    if visual:
        image = escape(visual.get('fullImage') or visual['image'])
        figure = f'''<figure><a href="../{image}"><img src="../{image}" alt="{escape(visual["alt"])}"></a>
<figcaption><a href="{escape(visual["source"])}">{escape(visual["label"])} · View source</a></figcaption></figure>'''
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · S-NLP</title>
{head}
<link rel="stylesheet" href="../{css}"><script defer src="../{script}"></script></head>
<body>{header}
<main id="main" class="publication">
<div class="masthead"><div class="wrap"><p class="kicker">{info}</p>
<h1>{title}</h1><p>{escape(r['authors'])}</p></div></div>
<div class="wrap"><div class="publication-links"><a href="../publications.html">All publications</a> {' '.join(actions)}</div>
<div class="publication-body"><div>{excerpt}
<section><h2>Citation</h2><p>{escape(r['citation'])}</p>{citation}</section></div>
{figure}</div></div>
</main>{footer}</body></html>
'''


def generate(root, records, previews, identity, template, script):
    cache = bibtex.read_cache(root)
    edits = json.loads((root / 'tools/catalogue-edits.json').read_text(encoding='utf-8'))
    details = edits.get('citationFields', {})
    css = re.search(r'href="(assets/site\.css[^"]*)"', template)[1]
    header = template.split('<body>', 1)[1].split('</header>', 1)[0] + '</header>'
    footer = re.search(r'<footer>.*?</footer>', template, re.S)[0]
    def relative(html):
        return re.sub(r'href="(?!https?://|#)', 'href="../', html)
    header = relative(header).replace('aria-current="page"', 'aria-current="location"')
    footer = relative(footer)
    urls = [BASE + ('' if name == 'index.html' else name) for name in DESCRIPTIONS]
    outputs = {}
    canonical = {}
    count = 0
    for r in sorted(records, key=lambda r: (-r['year'], r['slug'])):
        slug = r['slug']
        item = cache.get(slug)
        if item and item['signature'] != bibtex.fingerprint(r, item['source'], item['text']):
            print(f'Review outdated BibTeX: {slug}', file=sys.stderr)
            item = None
        path = 'papers/' + slug + '.html'
        url = BASE + path
        r['hasBibtex'] = True
        if item:
            fields = bibtex.fields(item['source'], item['text'])
            count += 1
            url = canonical.setdefault(item['source'], url)
        else:
            item, fields = bibtex.from_citation(r, people(r, {}), details.get(slug, {}))
            r['generatedBibtex'] = item
        if url == BASE + path:
            urls.append(url)
        outputs[root / path] = paper_page(r, previews.get(identity(r), {}), item, fields, url,
                                          header, footer, css, script)
    print(f'{count} records with verified BibTeX, {len(records) - count} generated from citation details')
    outputs[root / 'sitemap.xml'] = ('<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
        ''.join(f'  <url><loc>{escape(url)}</loc></url>\n' for url in urls) + '</urlset>\n')
    return outputs
