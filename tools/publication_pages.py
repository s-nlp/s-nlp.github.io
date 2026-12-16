"""Static, crawlable publication pages. No network requests during the build."""
from collections import Counter
import hashlib
from html import escape, unescape
import json
import re
import sys
import unicodedata
from urllib.parse import urlsplit

import bibtex
import discovery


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


def publication_metadata(r, fields, url, preview, notes, contribution):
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
    if notes.get('aclCopy'):
        tags.append(('pdf_url', BASE + 'papers/' + r['slug'] + '.pdf'))
    if notes.get('method'):
        schema['keywords'] = notes['method']
    description = contribution or preview.get('text') or r['citation']
    if notes.get('method') and notes['method'].split(' · ')[0] not in description:
        description = notes['method'].split(' · ')[0] + ' · ' + description
    description = ' '.join(description.split())
    if len(description) > 168:
        end = description.rfind('. ', 75, 168)
        description = description[:end+1] if end > 0 else description[:167].rsplit(' ', 1)[0].rstrip('.,;:') + '…'
    visual = preview.get('visual', {})
    image = visual.get('fullImage') or visual.get('image')
    return metadata(r['title'], description, url, schema, BASE + image if image else None) + '\n' + '\n'.join(
        f'<meta name="citation_{name}" content="{escape(value)}">' for name, value in tags)


def highlights(root):
    """Reuse the edited text, citation counts and figure pairs from Top papers."""
    result = {}
    for page in sorted(root.glob('top-papers*.html')):
        html = page.read_text(encoding='utf-8')
        for key, block in re.findall(r'<article id="(paper-[^"]+)">(.*?)</article>', html, re.S):
            info = re.search(r'<p class="meta">(.*?)</p>', block)
            overview = re.findall(r'<p><strong>.*?</p>', block, re.S)
            figures = re.search(r'<div class="figure-pair">.*?</div>', block, re.S)
            if key in result or not info or len(overview) != 3 or not figures:
                raise ValueError(f'Check Top papers article {page.name}#{key}')
            result[key] = (info[1], '\n'.join(overview), figures[0].replace('src="assets/', 'src="../assets/'),
                           f'../{page.name}#{key}')
    return result


def overview_html(r, preview, notes):
    parts = []
    for field, label in [('contribution', 'Contribution'), ('impact', 'Research impact'),
                         ('application', 'Potential application')]:
        if notes.get(field):
            parts.append(f'<p><strong>{label}.</strong> {escape(notes[field])}</p>')
    if not parts:
        print(f'Needs paper summary: {r["slug"]}', file=sys.stderr)
        if preview.get('text') and not notes.get('abstract'):
            label = escape(preview.get('proseLabel') or 'Abstract excerpt')
            parts.append(f'<p><strong>{label}.</strong> {escape(preview["text"])}</p>')
    return '\n'.join(parts)


def figure_html(visual, caption):
    image = escape(visual.get('fullImage') or visual['image'])
    caption = escape(caption or visual['alt'])
    return f'''<figure>
<a class="figure-button" href="../{image}" aria-label="Enlarge {escape(visual['label'])}"><img src="../{image}" alt="{caption}"></a>
<figcaption><a href="{escape(visual['source'])}">{escape(visual['label'])}</a>. {caption}</figcaption>
</figure>'''


def illustrations(preview, notes):
    figures = []
    if preview.get('visual'):
        figures.append(figure_html(preview['visual'], notes.get('caption')))
    if notes.get('companion'):
        other = notes['companion']
        figures.append(figure_html(other, other['caption']))
    if not figures:
        return ''
    layout = 'figure-pair single' if len(figures) == 1 else 'figure-pair'
    return f'<div class="{layout}">' + '\n'.join(figures) + '</div>'


def abstract_html(notes, target):
    text = notes.get('abstract')
    if not text:
        return ''
    source = notes.get('source') or target
    credit = ''
    if source:
        url = urlsplit(source)
        if url.scheme not in ('http', 'https') or not url.hostname:
            raise ValueError(f'Invalid abstract source {source}')
        name = {'aclanthology.org': 'ACL Anthology', 'proceedings.mlr.press': 'PMLR',
                'arxiv.org': 'arXiv preprint', 'openalex.org': 'OpenAlex'}.get(url.hostname, 'Source')
        credit = f' <a href="{escape(source)}">{name}</a>'
    return f'''<section id="abstract"><div class="section-title"><h2>Abstract</h2>{credit}</div>
<p>{escape(text)}</p></section>'''


def citation_html(r, item, fields):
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
    return f'''{note}<div class="citation-tools"><button class="bib-copy" type="button"{label} hidden>Copy BibTeX</button>
{credit}</div>
<details><summary>View BibTeX</summary><pre id="bib-entry">{escape(item['text'], quote=False)}</pre></details>'''


def paper_page(r, preview, item, fields, canonical, notes, featured, library, template):
    header, footer, css, scripts, viewer = template
    slug = r['slug']
    if notes.get('doi') and not fields.get('doi'):
        fields = dict(fields, doi=notes['doi'])
    head = publication_metadata(r, fields, canonical, preview, notes, library.contributions[slug])
    title = escape(r['title'])
    link = preview.get('url') or r['url']
    target = link
    if fields.get('doi') and 'source' in item and bibtex.provider(item['source']) == 'DBLP':
        target = 'https://doi.org/' + plain(fields['doi'])
    version = notes.get('version') or preview.get('linkLabel')
    if target and not version:
        title = f'<a href="{escape(target)}">{title}</a>'

    more = []
    if 'highlight' in notes:
        key = notes['highlight']
        if key not in featured:
            raise ValueError(f'Missing Top papers article {key} for {r["slug"]}')
        info, overview, figure, ranking = featured[key]
        more.append(f'<a href="{ranking}">Top papers</a>')
    else:
        venue = notes.get('venue') or r['venue'] or r['kind']
        info = f'{r["year"]} – {escape(venue)}'
        if r['year'] < 2019:
            info += ' <span class="history">Before S-NLP</span>'
        overview = overview_html(r, preview, notes)
        figure = illustrations(preview, notes)

    abstract = abstract_html(notes, target)
    actions = []
    pdf = notes.get('pdf')
    if not version and link.startswith('https://aclanthology.org/') and not r['book']:
        pdf = link.rstrip('/') + '.pdf'
    if notes.get('aclCopy'):
        pdf = slug + '.pdf'
    if target and not version:
        label = 'Original source' if r['book'] else 'Original paper'
        actions.append(f'<a href="{escape(target)}">{label}</a>')
    if pdf and pdf != target:
        actions.append(f'<a href="{escape(pdf)}">PDF</a>')
    if abstract:
        actions.append('<a href="#abstract">Abstract</a>')
    actions.append('<a href="#cite">Cite</a>')
    if overview:
        actions.append('<a href="#summary">Summary</a>')
    if notes.get('dataset'):
        actions.append('<a href="#example">Python example</a>')
    direct = discovery.anchors(library.links[slug])
    if direct:
        actions.append(direct)
    guide = library.guides.get(r.get('finding'))
    guide_link = ''
    if guide:
        guide_link = (f'<p class="compare-more"><a href="../research/{guide["path"]}.html">'
                      f'{escape(guide["title"])} · Compare approaches →</a></p>')
    project = notes.get('project') or notes.get('implementation')
    if project:
        more.append(f'<a href="../resources.html#{project}">Resources</a>')
    if r.get('finding'):
        more.append(f'<a href="../findings.html#{r["finding"]}">{escape(r["findingTitle"])}</a>')
    more.append('<a href="../publications.html">All publications</a>')
    method = notes.get('method', '')
    subtitle = '' if not method or method.lower() in r['title'].lower() else (
        f'<p class="method-name">{escape(method)}</p>')
    reference = ''
    if version and link:
        reference = f'<p class="version"><a href="{escape(link)}">{escape(version)}</a></p>'
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(r['title'])} · S-NLP</title>
{head}
<link rel="stylesheet" href="../{css}">{scripts}</head>
<body>{header}
<main id="main" class="publication wrap">
<article>
<div class="paper-heading"><p class="meta">{info}</p><div class="shortcuts">{' '.join(actions)}</div></div>
<h1>{title}</h1>{subtitle}
<p class="meta authors">{escape(r['authors'])}</p>{reference}
{abstract}
<div class="overview" id="summary">
{overview}
</div>
{figure}
{library.dataset_example(slug)}
{guide_link}
<section id="cite"><h2>Citation</h2><p>{escape(r['citation'])}</p>{citation_html(r, item, fields)}
{library.paper_resources(slug)}</section>
{library.related(r)}
</article>
<div class="explore">{' '.join(more)}</div>
</main>{viewer if figure else ''}{footer}</body></html>
'''


def generate(root, records, previews, identity, library, template, script):
    cache = bibtex.read_cache(root)
    edits = json.loads((root / 'tools/catalogue-edits.json').read_text(encoding='utf-8'))
    details = edits.get('citationFields', {})
    featured = highlights(root)
    for slug in library.records:
        note = library.notes[slug]
        if 'highlight' in note:
            paragraph = featured[note['highlight']][1].split('</strong>', 1)[1].split('</p>', 1)[0]
            library.contributions[slug] = unescape(re.sub('<[^>]+>', '', paragraph)).strip()
        else:
            library.contributions[slug] = note.get('contribution', '')

    def asset(name):
        version = hashlib.sha256((root / 'assets' / name).read_bytes()).hexdigest()[:12]
        return f'assets/{name}?v={version}'
    css = asset('site.css')
    scripts = ''.join(f'<script defer src="../{path}"></script>' for path in (asset('site.js'), script))
    viewer = re.search(r'<dialog id="figure-viewer".*?</dialog>', template, re.S)[0]
    header = template.split('<body>', 1)[1].split('</header>', 1)[0] + '</header>'
    footer = re.search(r'<footer>.*?</footer>', template, re.S)[0]
    def relative(html):
        return re.sub(r'href="(?!https?://|#)', 'href="../', html)
    main_header, main_footer = header, footer
    header = relative(header).replace('aria-current="page"', 'aria-current="location"')
    footer = relative(footer)
    layout = (header, footer, css, scripts, viewer)
    urls = [BASE + ('' if name == 'index.html' else name) for name in DESCRIPTIONS]
    index_path = 'publication-index.html'
    urls.append(BASE + index_path)
    index_meta = metadata('Publications by year', 'All S-NLP publications, grouped by year.',
                          BASE + index_path, {'@type': 'CollectionPage'})
    index_page = (f'<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
                  f'<meta name="viewport" content="width=device-width, initial-scale=1">'
                  f'<title>Publications by year · S-NLP</title>\n{index_meta}\n'
                  f'<link rel="stylesheet" href="{css}"></head>\n'
                  f'<body>{main_header}\n{library.index()}\n{main_footer}</body></html>\n')
    outputs = {root / index_path: index_page}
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
        if fields.get('doi'):
            library.notes[slug]['doi'] = plain(fields['doi'])
        if url == BASE + path:
            urls.append(url)
        content = library.notes[slug]
        outputs[root / path] = paper_page(r, previews.get(identity(r), {}), item, fields, url,
                                          content, featured, library, layout)
    for topic, guide in library.guides.items():
        if not library.by_topic[topic]:
            continue
        if not re.fullmatch('[a-z0-9-]+', guide['path']):
            raise ValueError(f'Invalid topic URL for {topic}')
        path = 'research/' + guide['path'] + '.html'
        if root / path in outputs:
            raise ValueError(f'Duplicate URL for {topic}')
        urls.append(BASE + path)
        meta = metadata(guide['title'], guide['intro'], BASE + path, {'@type': 'CollectionPage'})
        guide_header = header.replace('aria-current="location" ', '').replace(
            'href="../findings.html"', 'aria-current="location" href="../findings.html"')
        outputs[root / path] = library.guide(topic, guide, (guide_header, footer, css), meta, outputs)
    print(f'{count} records with verified BibTeX, {len(records) - count} generated from citation details')
    outputs[root / 'sitemap.xml'] = ('<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
        ''.join(f'  <url><loc>{escape(url)}</loc></url>\n' for url in urls) + '</urlset>\n')
    return outputs
