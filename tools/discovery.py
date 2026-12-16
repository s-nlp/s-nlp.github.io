"""Generate reading guides and internal links from the reviewed catalogue, offline."""
from collections import defaultdict
from hashlib import sha256
from html import escape, unescape
import json
import re
from urllib.parse import parse_qs, urlsplit

from findings import paper_key


def title_key(text):
    return ''.join(ch for ch in text.casefold() if ch.isalnum())


def address(url):
    if urlsplit(url).scheme not in ('http', 'https') or not urlsplit(url).hostname:
        raise ValueError(f'Invalid research link {url}')
    return escape(url)


def paper_link(r, prefix='', label=None):
    return f'<a href="{prefix}papers/{r["slug"]}.html">{escape(label or r["title"])}</a>'


def venue(r):
    return escape(str(r['year']) + ' · ' + (r.get('displayVenue') or r['venue'] or r['kind']))


def anchors(links):
    return ' '.join(f'<a href="{address(link)}">{escape(label)}</a>' for label, link in links.items())


class Library:
    def __init__(self, root, records, previews, identity):
        self.root = root
        self.records = {r['slug']: r for r in records}
        self.by_topic = defaultdict(list)
        self.editions = {}
        self.highlights = {}
        self.contributions = {}
        self.notes = json.loads((root / 'tools/paper-notes.json').read_text(encoding='utf-8'))
        self.guides = json.loads((root / 'tools/research.json').read_text(encoding='utf-8'))
        self.cards = (root / 'resources.html').read_text(encoding='utf-8')
        self.projects = {}
        self.links = {}
        self.sources = {}
        for r in records:
            slug = r['slug']
            note = self.notes[slug] = {**self.notes.get(slug, {}), **r.pop('paperNotes', {})}
            preview = previews.get(identity(r), {})
            url = preview.get('url') or r['url']
            self.sources[slug] = url
            if note.get('venue'):
                r['displayVenue'] = note['venue']
            if note.get('method'):
                r['method'] = note['method']
            if note.get('version'):
                r['sourceLabel'] = note['version']
            if note.get('highlight'):
                self.highlights[note['highlight']] = slug
            if r.get('finding'):
                self.by_topic[r['finding']].append(r)
            if note.get('aclCopy'):
                self.validate_copy(slug, url, note['aclCopy'])
            # Prefer the archival edition over a workshop page sharing its link.
            if url:
                key = paper_key(url)
                old = self.editions.get(key)
                if not old or (self.notes[old].get('published') and not note.get('published')):
                    self.editions[key] = slug
        for slug in self.records:
            if self.notes[slug].get('resourcePaper'):
                self.editions[paper_key(self.notes[slug]['resourcePaper'])] = slug
        self.read_projects()

    def validate_copy(self, slug, url, copy):
        path = self.root / 'papers' / (slug + '.pdf')
        if (not url.startswith('https://aclanthology.org/') or
                copy['source'] != url.rstrip('/') + '.pdf' or
                sha256(path.read_bytes()).hexdigest() != copy['sha256']):
            raise ValueError(f'Review the ACL edition and PDF checksum for {slug}')

    def read_projects(self):
        for key, block in re.findall(r'<article [^>]*id="([^"]+)"[^>]*>(.*?)</article>', self.cards, re.S):
            row = re.search(r'<div class="resource-links">(.*?)</div>', block, re.S)
            if not row:
                continue
            links = {unescape(name): unescape(link) for link, name in
                     re.findall(r'<a [^>]*href="([^"]+)"[^>]*>([^<]+)</a>', row[1])}
            paper = links.pop('Paper', '')
            source = re.search(r'data-source="([^"]+)">Paper</a>', row[1])
            if source:
                paper = unescape(source[1])
            slug = self.editions.get(paper_key(paper))
            if paper.startswith('papers/'):
                slug = paper[7:-5]
            if slug in self.records:
                self.notes[slug].setdefault('project', key)
            self.projects[key] = links
        for slug in self.records:
            note = self.notes[slug]
            project = note.get('project') or note.get('implementation')
            self.links[slug] = {**(self.projects[project] if project else {}), **note.get('links', {})}

    def search_index(self):
        # Keep abstracts out of publications.js, which also powers the homepage.
        data = {}
        for slug, r in self.records.items():
            n = self.notes[slug]
            data[slug] = ' '.join([self.contributions[slug], n.get('impact', ''), n.get('aliases', ''),
                                   n.get('abstract', ''), n.get('doi', ''), self.sources[slug]])
        return 'const paperSearch = ' + json.dumps(data, ensure_ascii=False) + ';\n'

    def route(self, name, html):
        """Keep the original URL as an edition key when rewriting editorial links."""
        if name == 'findings.html':
            def route(match):
                url = unescape(match[2] or match[1])
                slug = self.editions.get(paper_key(url))
                if not slug:
                    return match[0]
                return f'<a href="papers/{slug}.html" data-source="{escape(url)}"'
            # Leave source links in figure captions and the main navigation intact.
            def article(m):
                topic, body = m[1], m[2]
                body = re.sub(r'<figcaption>.*?</figcaption>|<a href="([^"]+)"(?: data-source="([^"]+)")?',
                              lambda a: route(a) if a[1] else a[0], body, flags=re.S)
                body = re.sub(r'<a class="guide-link"[^>]*>.*?</a>\s*', '', body)
                if topic in self.guides and self.by_topic[topic]:
                    path = self.guides[topic]['path']
                    link = f'<a class="guide-link" href="research/{path}.html">Compare approaches</a>'
                    body = re.sub(r'(<p class="kicker">.*?)(</p>)', lambda x:
                                  x[1].rstrip() + ' ' + link + x[2], body, count=1)
                return f'<article id="{topic}">{body}</article>'
            html = re.sub(r'<article id="([^"]+)">(.*?)</article>', article, html, flags=re.S)
        elif name.startswith('top-papers'):
            def heading(m):
                slug = self.highlights.get(m[2])
                if not slug:
                    return m[0]
                original = m[4] or m[3]
                return (m[1] + f'<a href="papers/{slug}.html" data-source="{original}">{m[5]}</a></h2>'
                        + f'<div class="top-actions"><a href="{original}">Original paper</a> '
                        + f'<a href="papers/{slug}.html#cite">Cite</a></div>')
            html = re.sub(r'(<article id="([^"]+)"><p class="meta">.*?</p><h2>)<a href="([^"]+)"'
                          r'(?: data-source="([^"]+)")?>([^<]+)</a></h2>(?:<div class="top-actions">.*?</div>)?',
                          heading, html)
        elif name in ('alumni.html', 'events.html'):
            def resolve(match):
                params = parse_qs(urlsplit(unescape(match[1])).query)
                query = title_key(params['q'][0])
                candidates = [r for r in self.records.values()
                              if query == title_key(r['title'])
                              and ('year' not in params or str(r['year']) in params['year'])
                              and ('rank' not in params or r['rank'] in params['rank'])]
                if len(candidates) != 1:
                    return match[0]
                return f'<a href="papers/{candidates[0]["slug"]}.html">'
            html = re.sub(r'<a href="(publications\.html\?q=[^"]+)">', resolve, html)
        elif name == 'resources.html':
            def card(m):
                body = m[3]
                def project_paper(a):
                    original = unescape(a[2] or a[1])
                    slug = self.editions.get(paper_key(original))
                    if not slug:
                        return a[0]
                    return f'<a href="papers/{slug}.html" data-source="{escape(original)}">Paper</a>'
                body = re.sub(r'<a href="([^"]+)"(?: data-source="([^"]+)")?>Paper</a>', project_paper, body)
                body = re.sub(r'<div class="resource-cites">.*?</div>', '', body)
                main = re.search(r'<a href="papers/([^"]+).html" [^>]+>Paper</a>', body)
                if main:
                    slugs = [main[1]] + [slug for slug in self.records if self.notes[slug].get('implementation')
                                        == m[2] and self.notes[slug].get('citeAs')]
                    links = ' '.join(f'<a href="papers/{slug}.html#cite">Cite '
                                     f'{escape(self.notes[slug].get("citeAs", "paper"))}</a>' for slug in slugs)
                    body = body.replace('<div class="resource-topic">',
                                        f'<div class="resource-cites">{links}</div><div class="resource-topic">')
                return m[1] + body + '</article>'
            html = re.sub(r'(<article [^>]*id="([^"]+)"[^>]*>)(.*?)</article>', card, html, flags=re.S)
        return html

    def related(self, r):
        slug = r['slug']
        note = self.notes[slug]
        pool = self.by_topic.get(r.get('finding'), [])
        same = [p for p in pool if p.get('subtopic') == r.get('subtopic')]
        # A reviewed list overrides automatic suggestions. Never fill unused slots
        # with papers chosen merely because they share a broad research area.
        ordered = note.get('related', [p['slug'] for p in same])
        seen = {title_key(r['title'])}
        sources = {self.sources[slug]}
        rows = []
        for other in ordered:
            if other not in self.records or not self.contributions.get(other):
                continue
            key = self.notes[other].get('published', other)
            if key not in self.records:
                continue
            paper = self.records[key]
            name = title_key(paper['title'])
            if name in seen or self.sources[key] in sources or key == note.get('published'):
                continue
            seen.add(name)
            sources.add(self.sources[key])
            rows.append(f'<li>{paper_link(paper, "../")} <small>{venue(paper)}</small>'
                        f'<p>{escape(self.contributions[key])}</p></li>')
            if len(rows) == 3:
                break
        if not rows:
            return ''
        return '<section id="related"><h2>Related research</h2><ul>' + '\n'.join(rows) + '</ul></section>'

    def dataset_example(self, slug):
        values = self.notes[slug].get('dataset')
        if not values:
            return ''
        args = ', '.join(repr(v) for v in values)
        snippet = (f'from datasets import load_dataset\n\nrows = load_dataset({args}, split="train", streaming=True)'
                   '\nprint(list(next(iter(rows))))')
        return (f'<section id="example"><h2>Explore the dataset</h2>'
                '<p>Install <code>datasets</code> with <code>python -m pip install datasets</code>. '
                'This example streams the first training record and prints its field names.</p>'
                f'<pre><code>{escape(snippet, quote=False)}</code></pre></section>')

    def paper_resources(self, slug):
        n = self.notes[slug]
        html = ''
        if n.get('published') in self.records:
            target = self.records[n['published']]
            html += f'<p class="edition-year">Related publication · {paper_link(target, "../")} ({venue(target)})</p>'
        if n.get('aclCopy'):
            pdf = address(n['aclCopy']['source'])
            html += (f'<p class="license"><a href="{pdf}">Original PDF</a> © Association for Computational '
                     'Linguistics. Shared unchanged under <a href="https://creativecommons.org/licenses/by/4.0/">'
                     'CC BY 4.0</a>.</p>')
        return html

    def illustration(self, g, outputs):
        slug = g.get('example')
        if not slug or slug not in self.records:
            return ''
        page = outputs[self.root / 'papers' / (slug + '.html')]
        figure = re.search(r'<figure>.*?<img [^>]*src="([^"]+)".*?<figcaption>.*?</a>\.? (.*?)</figcaption>',
                           page, re.S)
        if not figure:
            return ''
        image, caption = figure.groups()
        paper = self.records[slug]
        link = paper_link(paper, '../', 'View study and figures')
        return (f'<figure class="example"><a href="{image}" aria-label="Enlarge figure">'
                f'<img loading="lazy" src="{image}" alt=""></a>'
                f'<figcaption>{caption} {link}</figcaption></figure>')

    def guide(self, key, g, layout, metadata, outputs):
        records = self.by_topic[key]
        title = escape(g['title'])
        header, footer, css = layout
        rows = []
        for source, label, what, use in g['rows']:
            if source.startswith('https://'):
                link = f'<a href="{address(source)}">{escape(label)}</a><small>External study</small>'
            else:
                r = self.records.get(source)
                if not r:
                    continue
                link = paper_link(r, '../', label) + f'<small>{venue(r)}</small>'
            cells = ''.join(f'<td><span class="cell-label" aria-hidden="true">{escape(column)}</span>'
                            f'{escape(text)}</td>' for column, text in zip(g['columns'][1:], (what, use)))
            rows.append(f'<tr><th scope="row">{link}</th>{cells}</tr>')
        headings = ''.join(f'<th scope="col">{escape(h)}</th>' for h in g['columns'])
        table = (f'<div class="compare" tabindex="0" role="region" aria-label="Comparison of approaches">'
                 f'<table><thead><tr>{headings}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>')
        def cite(slug):
            return f'<a href="../papers/{slug}.html#cite">Cite</a>'
        uses = [f'<li>{escape(reason)} {cite(slug)}</li>' for slug, reason in g.get('citations', {}).items()
                if slug in self.records]
        advice = '<h2>Which paper to cite</h2><ul>' + ''.join(uses) + '</ul>' if uses else ''
        subtopics = defaultdict(list)
        tools = {}
        for r in records:
            slug = r['slug']
            subtopics[r['subtopic']].append(
                f'<li>{paper_link(r, "../")} <small>{venue(r)} · {cite(slug)}</small></li>')
            if self.links[slug] and not self.notes[slug].get('implementation'):
                project = self.notes[slug].get('project', slug)
                tools.setdefault(project, f'<li>{paper_link(r, "../", r.get("method") or r["title"])}'
                                 f'<div class="shortcuts">{anchors(self.links[slug])}</div></li>')
        projects = ('<h2>Data and software</h2><ul class="implementations">' + ''.join(tools.values())
                    + '</ul>') if tools else ''
        reading = ''.join(f'<h3>{escape(label)}</h3><ul>{"".join(items)}</ul>' for label, items in subtopics.items())
        return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · S-NLP</title>
{metadata}
<link rel="stylesheet" href="../{css}"></head>
<body>{header}
<main id="main" class="guide wrap">
<p class="meta"><a href="../findings.html#directions">Findings</a> · {escape(records[0]['area'])}</p>
<h1>{title}</h1>
<p class="lead">{escape(g['intro'])}</p>
<div class="shortcuts"><a href="#papers">Reading list ({len(records)})</a>
<a href="../findings.html#{key}">Research findings</a>
<a href="../publications.html?finding={key}#matches">Filter publications</a></div>
<h2>Comparing approaches</h2>
<p>{escape(g['advice'])}</p>
{table}
{self.illustration(g, outputs)}
{advice}
{projects}
<h2 id="papers">Reading list</h2>
{reading}
<div class="shortcuts"><a href="#main">Back to comparison ↑</a><a href="../findings.html#directions">All research topics</a></div>
</main>{footer}</body></html>
'''

    def index(self):
        years = defaultdict(list)
        for r in self.records.values():
            years[r['year']].append(r)
        jump = ' '.join(f'<a href="#y{year}">{year}</a>' for year in sorted(years, reverse=True))
        sections = []
        for year in sorted(years, reverse=True):
            rows = ''.join(f'<li>{paper_link(r)} <small>{escape(r["venue"] or r["kind"])}</small></li>'
                           for r in sorted(years[year], key=lambda r: r['title'].casefold()))
            sections.append(f'<h2 id="y{year}">{year}</h2><ul>{rows}</ul>')
        return (f'<main id="main" class="guide wrap"><h1>Publications by year</h1>'
                f'<p>Browse papers, theses and edited volumes or <a href="publications.html">search the archive</a>.</p>'
                f'<div class="shortcuts">{jump}</div>' + '\n'.join(sections) + '</main>')
