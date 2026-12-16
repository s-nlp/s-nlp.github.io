'use strict';

// Enhance the existing links. With scripts disabled the entire index stays open.
(() => {
  const toolbar = document.querySelector('.topic-tools');
  const search = document.getElementById('find-search');
  const jump = document.getElementById('find-jump');
  const status = document.getElementById('find-count');
  const mobile = matchMedia('(max-width: 650px)');
  const normalize = text => text.normalize('NFKD').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '');
  const methods = new Map();
  for (const paper of papers) {
    if (paper.method) methods.set(paper.finding, (methods.get(paper.finding) || '') + ' ' + paper.method);
  }
  const groups = [...document.querySelectorAll('.direction')].map((section, index) => {
    const heading = section.querySelector('h2');
    const list = section.querySelector('ul');
    list.id = 'topics-' + index;
    const label = heading.textContent;
    const toggle = document.createElement('button');
    toggle.type = 'button';
    toggle.textContent = label;
    toggle.setAttribute('aria-controls', list.id);
    const group = document.createElement('optgroup');
    group.label = label;
    jump.append(group);
    const topics = [...list.querySelectorAll('a')].map(link => {
      const article = document.getElementById(link.hash.slice(1));
      group.append(new Option(link.textContent, link.hash));
      const content = [...article.children].filter(node => !node.classList.contains('topic-links'));
      const text = normalize([label, link.textContent, methods.get(article.id), ...content.map(node => node.textContent)].join(' '));
      return { item: link.parentElement, article, text };
    });
    function expand(open) {
      list.hidden = !open;
      toggle.setAttribute('aria-expanded', String(open));
    }
    toggle.addEventListener('click', () => expand(list.hidden));
    return {section, heading, label, toggle, topics, expand};
  });

  function filter() {
    const query = normalize(search.value).trim();
    let total = 0;
    for (const {section, topics, expand} of groups) {
      let matches = 0;
      for (const {item, article, text} of topics) {
        item.hidden = !text.includes(query);
        article.hidden = item.hidden;
        if (!item.hidden) matches++;
      }
      section.hidden = !matches;
      expand(!mobile.matches || Boolean(query));
      total += matches;
    }
    status.textContent = !total ? 'No topics found. Try a shorter search.'
      : total + (total === 1 ? ' topic' : ' topics');
  }

  function layout() {
    for (const {heading, toggle, label} of groups) {
      heading.replaceChildren(mobile.matches ? toggle : label);
    }
    filter();
  }
  search.addEventListener('input', () => {
    filter();
    if (toolbar.getBoundingClientRect().top <= 1) toolbar.parentElement.scrollIntoView();
  });
  // Following a cross-reference or a saved fragment can leave the search results.
  function reveal(hash) {
    const target = document.getElementById(hash.slice(1));
    if (search.value && (hash === '#directions' || target?.closest('article[hidden]'))) {
      search.value = '';
      filter();
      target.scrollIntoView();
    }
  }
  window.addEventListener('hashchange', () => reveal(location.hash));
  document.querySelectorAll('.findings a[href^="#"]').forEach(link => {
    link.addEventListener('click', () => reveal(link.hash));
  });
  jump.addEventListener('change', () => {
    if (jump.value) {
      reveal(jump.value);
      location.hash = jump.value;
      jump.value = '';
    }
  });
  mobile.addEventListener('change', layout);
  layout();
  toolbar.hidden = false;
})();
