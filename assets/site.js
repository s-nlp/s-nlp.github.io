'use strict';

// Standalone paper pages reuse the figure viewer without downloading the archive.
const papers = typeof publications === 'undefined' ? [] : publications.filter(record => !record.book);
const labelOrder = ['A*', 'A', 'B', 'C', 'Q1', 'Q2', 'Q3', 'Q4', 'Scopus', 'Unranked', 'Monograph'];
const byId = id => document.getElementById(id);

function element(tag, value, className) {
  const node = document.createElement(tag);
  if (value !== undefined) node.textContent = value;
  if (className) node.className = className;
  return node;
}

function histogram(records, field) {
  const counts = new Map();
  for (const record of records) counts.set(record[field], (counts.get(record[field]) || 0) + 1);
  return counts;
}

function drawChart() {
  byId('chart').replaceChildren();
  const counts = histogram(papers.filter(p => p.year >= 2019), 'year');
  if (!counts.size) return;
  const last = Math.max(...counts.keys());
  const years = Array.from({length: last - 2019 + 1}, (_, i) => 2019 + i);
  const max = Math.max(...years.map(y => counts.get(y) || 0));
  for (const year of years) {
    const total = counts.get(year) || 0;
    const column = element('a', undefined, 'col');
    column.href = 'publications.html?year=' + year;
    column.setAttribute('aria-label', year + ': ' + total + (total === 1 ? ' paper' : ' papers'));
    const bar = element('i');
    bar.style.height = (100 * total / max) + 'px';
    column.append(element('b', total), bar, element('span', year));
    byId('chart').append(column);
  }
  // Keep the newest year visible when the chart overflows on narrow screens.
  const chart = byId('chart');
  chart.scrollLeft = chart.scrollWidth;
}

function paperCard(record) {
  const card = element('article', undefined, 'paper');
  const details = element('div');
  const metadata = [record.displayVenue || record.venue, record.rank, record.kind].filter(Boolean).join(' · ');
  const preview = paperPreviews[JSON.stringify([record.year, record.venue, record.title, record.citation])] || {};
  const paperUrl = preview.url || record.url;
  const permalink = 'papers/' + record.slug + '.html';
  const heading = element('h3', record.title);
  const title = element('a', record.title);
  title.href = permalink;
  heading.replaceChildren(title);
  const citation = element('details');
  const bib = record.generatedBibtex ||
    (record.hasBibtex && typeof bibliography !== 'undefined' && bibliography[record.slug]);
  const summary = element('summary', bib ? 'Cite' : 'Full citation');
  summary.setAttribute('aria-label', 'Full citation for ' + record.title);
  const permanentLink = element('a', 'Permanent page');
  permanentLink.href = permalink;
  const full = element('p', record.citation + ' ');
  full.append(permanentLink);
  citation.append(summary, full);
  details.append(element('div', metadata, 'meta'), heading, element('p', record.authors));
  if (record.method && !record.title.toLowerCase().includes(record.method.toLowerCase())) {
    heading.before(element('span', record.method, 'method-name'));
  }
  if (preview.visual) {
    const visual = preview.visual;
    const figure = element('figure', undefined, 'paper-figure');
    const zoom = element('button', undefined, 'figure-button');
    zoom.type = 'button';
    zoom.setAttribute('aria-haspopup', 'dialog');
    zoom.setAttribute('aria-label', 'Enlarge ' + visual.label + ' from ' + record.title);
    const img = element('img');
    img.loading = 'lazy';
    img.decoding = 'async';
    img.width = visual.width;
    img.height = visual.height;
    img.src = visual.image;
    img.alt = visual.alt;
    zoom.append(img);
    zoom.addEventListener('click', () => {
      const viewer = byId('figure-viewer');
      const enlarged = viewer.querySelector('img');
      enlarged.src = visual.fullImage || visual.image;
      viewer.classList.remove('actual-size');
      byId('viewer-zoom').textContent = 'Actual size';
      enlarged.alt = visual.alt;
      byId('viewer-title').textContent = visual.label + ' · ' + record.title;
      viewer.showModal();
      sizeFigure(viewer);
    });
    const caption = element('figcaption');
    const source = element('a', visual.label + ' · View source');
    source.href = visual.source;
    caption.append(source);
    figure.append(zoom, caption);
    details.prepend(figure);
  }
  if (preview.text) {
    const summary = element('p', undefined, 'paper-summary');
    const label = element('a', preview.proseLabel || 'Abstract excerpt', 'preview-label');
    label.href = preview.textSource || paperUrl || permalink;
    summary.append(label, ' ', preview.text);
    details.append(summary);
  }
  const foot = element('div', undefined, 'paper-foot');
  if (record.finding) {
    const link = element('a', record.findingTitle);
    link.href = 'findings.html#' + record.finding;
    const tags = element('span', record.area + ' › ', 'tags');
    tags.append(link);
    foot.append(tags);
  }
  if (paperUrl) {
    const source = element('a', record.sourceLabel || preview.linkLabel ||
      (record.book ? 'Original source' : 'Original paper'), 'paper-source');
    source.href = paperUrl;
    foot.append(source);
  }
  if (bib) {
    const copy = element('button', 'BibTeX', 'bib-copy');
    copy.type = 'button';
    copy.dataset.slug = record.slug;
    if (record.generatedBibtex) {
      copy.dataset.origin = bib.origin;
      copy.dataset.entry = bib.text;
      copy.title = 'Copy BibTeX generated from the ' + bib.origin;
    } else {
      const source = new URL(bib.source).hostname === 'aclanthology.org' ? 'ACL Anthology' : 'DBLP';
      copy.title = 'Copy BibTeX from ' + source;
    }
    copy.setAttribute('aria-label', copy.title + ' for ' + record.title);
    foot.append(copy);
  }
  foot.append(citation);
  details.append(foot);
  const year = element('strong');
  const link = element('a', record.year, 'permalink');
  link.href = permalink;
  link.title = 'Permanent publication page';
  link.setAttribute('aria-label', record.year + ' · Permanent page for ' + record.title);
  year.append(link);
  card.append(year, details);
  return card;
}

function sizeFigure(viewer) {
  if (!viewer.open) return;
  const stage = viewer.querySelector('.viewer-stage');
  const image = stage.querySelector('img');
  if (viewer.classList.contains('actual-size') || !image.naturalWidth) {
    image.style.removeProperty('width');
    image.style.removeProperty('height');
    return;
  }
  const scale = Math.min(1, stage.clientWidth / image.naturalWidth, stage.clientHeight / image.naturalHeight);
  image.style.width = Math.floor(image.naturalWidth * scale) + 'px';
  image.style.height = Math.floor(image.naturalHeight * scale) + 'px';
}

function setupFigureViewer() {
  const viewer = byId('figure-viewer');
  const fit = () => sizeFigure(viewer);
  viewer.querySelector('img').addEventListener('load', fit);
  new ResizeObserver(fit).observe(viewer.querySelector('.viewer-stage'));
  const zoomControl = byId('viewer-zoom');
  zoomControl.addEventListener('click', () => {
    const actualSize = viewer.classList.toggle('actual-size');
    zoomControl.textContent = actualSize ? 'Fit to screen' : 'Actual size';
    fit();
    viewer.querySelector('.viewer-stage').scrollTo(0, 0);
  });
  byId('viewer-close').addEventListener('click', () => viewer.close());
  viewer.addEventListener('click', event => {
    if (event.target === viewer) viewer.close();
  });
}

// Match method names across hyphens, accents and spacing. Short acronyms
// must match whole tokens, so CCP does not also match a longer identifier.
function words(value) {
  return value.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
}

function searchFields(record) {
  const title = [record.method, record.title, record.authors, record.citation, record.venue, record.displayVenue,
    record.area, record.findingTitle, record.subtopic, record.keywords].join(' ');
  const primary = words(title);
  const prose = words(paperSearch[record.slug] || '');
  const all = primary + ' ' + prose;
  return {primary, all, compact: all.replaceAll(' ', ''), tokens: new Set(all.split(' '))};
}

function archive() {
  const index = new Map(publications.map(r => [r, searchFields(r)]));
  const counts = histogram(papers, 'rank');
  const weight = label => labelOrder.includes(label) ? labelOrder.indexOf(label) : labelOrder.length;
  const rankOrder = (a,b) => weight(a) - weight(b) || a.localeCompare(b);
  const years = [...histogram(publications, 'year').keys()].sort((a,b) => b-a);
  const ranks = [...histogram(publications, 'rank').keys()].sort(rankOrder);
  const areas = [...new Set(papers.map(r => r.area).filter(Boolean))].sort();
  for (const [id, values] of Object.entries({year: years, rank: ranks, topic: areas})) {
    values.forEach(value => byId(id).add(new Option(value, value)));
  }
  const metrics = [['All papers', papers.length], ...[...counts].sort(([a],[b]) => rankOrder(a,b))];
  for (const [label, total] of metrics) {
    const metric = element('div', undefined, 'metric');
    metric.append(element('b', total), element('span', label));
    byId('stats').append(metric);
  }
  const params = new URLSearchParams(location.search);
  const stats = document.querySelector('.stats');
  stats.open = !matchMedia('(max-width: 700px)').matches;
  // Only expose the old keyword filter when following a saved archive link.
  const legacy = params.get('topic');
  if (legacy && !areas.includes(legacy) && publications.some(r => r.legacyTopics.includes(legacy))) {
    byId('topic').add(new Option('Previous filter · ' + legacy, legacy));
  }
  function listFindings(area) {
    const options = new Map(papers.filter(r => r.finding && (!area || r.area === area))
      .map(r => [r.finding, r.findingTitle]));
    const control = byId('finding');
    control.replaceChildren(new Option('All topics', ''));
    [...options].sort((a,b) => a[1].localeCompare(b[1])).forEach(([id, title]) =>
      control.add(new Option(title, id)));
  }
  const defaults = {q:'', collection:'papers', year:'', topic:'', finding:'', rank:'', sort:'newest'};
  for (const [key, fallback] of Object.entries(defaults)) {
    if (key === 'finding') listFindings(byId('topic').value);
    const control = byId(key);
    const value = params.get(key) || fallback;
    control.value = control.options && ![...control.options].some(o => o.value === value) ? fallback : value;
  }

  let matches = [];
  let visible = 0;
  function showPage() {
    const next = matches.slice(visible, visible + 20);
    byId('results').append(...next.map(paperCard));
    visible += next.length;
    byId('more').hidden = visible >= matches.length;
    byId('count').textContent = matches.length ? 'Showing ' + visible + ' of ' + matches.length + (matches.length === 1 ? ' publication' : ' publications') : 'No matching publications';
  }
  function update(event) {
    const books = byId('collection').value === 'books';
    if (books && areas.includes(byId('topic').value)) byId('topic').value = '';
    if (event?.target === byId('topic') || books) listFindings(byId('topic').value);
    byId('topic').disabled = books && !byId('topic').value;
    byId('finding').disabled = books || byId('finding').options.length === 1;
    const state = Object.fromEntries(Object.keys(defaults).map(key => [key, byId(key).value]));
    const query = words(state.q);
    const terms = query.split(' ');
    const compact = terms.join('');
    function matchesQuery(r) {
      if (!query) return true;
      const fields = index.get(r);
      if (compact.length >= 5 && fields.compact.includes(compact)) return true;
      return terms.every(t => t.length < 4 ? fields.tokens.has(t) : fields.all.includes(t));
    }
    matches = publications.filter(r =>
      (state.collection === 'all' || r.book === (state.collection === 'books')) &&
      (!state.year || r.year === Number(state.year)) &&
      (!state.rank || r.rank === state.rank) && (!state.topic || (areas.includes(state.topic)
        ? r.area === state.topic : r.legacyTopics.includes(state.topic))) &&
      (!state.finding || r.finding === state.finding) &&
      matchesQuery(r));
    matches.sort((a,b) => {
      if (query && state.sort === 'newest') {
        const priority = r => index.get(r).primary.includes(query) ? 0 : 1;
        if (priority(a) !== priority(b)) return priority(a) - priority(b);
      }
      if (state.sort === 'rank' && a.rank !== b.rank) return rankOrder(a.rank,b.rank);
      if (state.sort === 'topic') {
        const difference = Number(!a.area) - Number(!b.area) || (a.area || '').localeCompare(b.area || '');
        if (difference) return difference;
      }
      return (state.sort === 'oldest' ? a.year-b.year : b.year-a.year) || a.title.localeCompare(b.title);
    });
    const url = new URL(location.href);
    for (const [key, value] of Object.entries(state)) {
      if (value !== defaults[key]) url.searchParams.set(key, value);
      else url.searchParams.delete(key);
    }
    if (/^https?:$/.test(location.protocol)) history.replaceState(null, '', url);
    byId('results').replaceChildren();
    visible = 0;
    showPage();
  }
  byId('filters').addEventListener('submit', event => event.preventDefault());
  byId('filters').addEventListener('input', update);
  byId('reset').addEventListener('click', () => {
    listFindings('');
    for (const [key,value] of Object.entries(defaults)) byId(key).value = value;
    update();
  });
  byId('more').addEventListener('click', showPage);
  update();
}

if (byId('chart')) drawChart();
if (byId('filters')) archive();

if (byId('figure-viewer')) setupFigureViewer();
for (const button of document.querySelectorAll('.figure-pair .figure-button, .study-figure button')) {
  button.addEventListener('click', event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const viewer = byId('figure-viewer');
    if (!viewer || !viewer.showModal) return;
    event.preventDefault();
    const thumbnail = button.querySelector('img');
    const image = viewer.querySelector('img');
    viewer.classList.remove('actual-size');
    byId('viewer-zoom').textContent = 'Actual size';
    byId('viewer-title').textContent = button.closest('figure').querySelector('figcaption').textContent;
    image.alt = thumbnail.alt;
    image.src = thumbnail.src;
    viewer.showModal();
    sizeFigure(viewer);
  });
}
