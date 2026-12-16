"""Read the editorial assignments in the static Findings page without running JS."""
from html.parser import HTMLParser
import re
from urllib.parse import urlsplit


def paper_key(url):
    # The publisher and DOI resolver sometimes link to the same article.
    parts = urlsplit(url)
    if parts.hostname == 'doi.org':
        return parts.path.lstrip('/').lower()
    if parts.hostname == 'link.springer.com' and parts.path.startswith('/article/10.'):
        return parts.path.removeprefix('/article/').lower()
    return url


class ReadingLists(HTMLParser):
    def __init__(self):
        super().__init__()
        self.assignments = {}
        self.index = {}
        self.in_index = False
        self.area = None
        self.articles = set()
        self.topic = None
        self.reading = False
        self.capture = None
        self.ids = set()
        self.references = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'id' in attrs:
            if attrs['id'] in self.ids:
                raise ValueError(f"Duplicate Findings id {attrs['id']}")
            self.ids.add(attrs['id'])
        url = attrs.get('href', '')
        if url.startswith('#'):
            self.references.add(url[1:])
        if tag == 'nav' and attrs.get('id') == 'directions':
            self.in_index = True
        if self.in_index and tag == 'div' and 'direction' in attrs.get('class', '').split():
            self.area = None
        if self.in_index and tag in ('h2', 'a'):
            self.capture = tag
            self.buffer = ''
            if tag == 'a':
                if not self.area or not url.startswith('#') or url[1:] in self.index:
                    raise ValueError(f'Invalid or repeated Findings topic link: {url}')
                self.target = url[1:]
        if tag == 'article':
            self.topic = attrs.get('id')
            self.articles.add(self.topic)
        if tag == 'details' and 'reading' in attrs.get('class', '').split():
            if not self.topic:
                raise ValueError('Reading list without a topic')
            self.reading = True
            self.subtopic = self.expected = None
            self.count = 0
        if not self.reading:
            return
        if tag in ('summary', 'h4'):
            self.capture = tag
            self.buffer = ''
        if tag == 'li':
            self.count += 1
            self.linked = False
        if tag == 'a':
            # The displayed link leads to our summary. Classify by edition as before.
            url = attrs.get('data-source', url)
            if not self.subtopic or urlsplit(url).scheme not in ('http', 'https') or not urlsplit(url).hostname:
                raise ValueError(f'Invalid paper link or missing subtopic in {self.topic}: {url}')
            key = paper_key(url)
            if key in self.assignments:
                raise ValueError(f'Duplicate Findings assignment: {url}')
            self.assignments[key] = (self.topic, self.subtopic)
            self.linked = True

    def handle_data(self, data):
        if self.capture:
            self.buffer += data

    def handle_endtag(self, tag):
        if self.in_index:
            if tag == 'nav':
                self.in_index = False
            elif tag == self.capture:
                label = self.buffer.strip()
                if not label:
                    raise ValueError('Missing Findings area or topic label')
                if tag == 'h2':
                    self.area = label
                else:
                    self.index[self.target] = (self.area, label)
                self.capture = None
            return
        if tag == 'article':
            self.topic = None
        if not self.reading:
            return
        if tag == self.capture:
            if tag == 'summary':
                number = re.search(r'\b(\d+)\b', self.buffer)
                self.expected = int(number[1]) if number else None
            else:
                self.subtopic = self.buffer.strip()
            self.capture = None
        if tag == 'li' and not self.linked:
            raise ValueError(f'Missing paper link in {self.topic}')
        if tag == 'details':
            if self.expected != self.count:
                raise ValueError(f'Wrong paper count in {self.topic}: expected {self.count}')
            self.reading = False


def assignments(path):
    parser = ReadingLists()
    parser.feed(path.read_text(encoding='utf-8'))
    parser.close()
    broken = parser.references - parser.ids
    if broken or parser.reading or not parser.assignments:
        raise ValueError(f'Check Findings lists and fragment links: {sorted(broken)}')
    if parser.index.keys() != parser.articles:
        raise ValueError('Findings index and article IDs disagree')
    return parser.index, parser.assignments
