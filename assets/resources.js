'use strict';

(() => {
  const toolbar = document.querySelector('.resource-filters');
  const buttons = toolbar.querySelectorAll('button');
  const area = document.getElementById('resource-area');
  const grid = document.querySelector('.resource-grid');
  const status = document.getElementById('resource-count');
  const areas = new Map(papers.map(p => [p.finding, p.area]));
  const entries = [...grid.children].map(card => {
    const topic = card.querySelector('.resource-topic a').hash.slice(1);
    return {card, area: areas.get(topic), types: card.dataset.types.split(' ')};
  });
  const choices = new Set(entries.map(entry => entry.area).filter(Boolean));
  [...choices].sort().forEach(label => area.add(new Option(label, label)));

  function filter(type) {
    for (const button of buttons) button.setAttribute('aria-pressed', String(button.value === type));
    grid.classList.toggle('filtered', Boolean(type || area.value));
    let count = 0;
    for (const entry of entries) {
      entry.card.hidden = Boolean((type && !entry.types.includes(type)) ||
        (area.value && area.value !== entry.area));
      if (!entry.card.hidden) count++;
    }
    status.textContent = count ? count + (count === 1 ? ' project' : ' projects')
      : 'No projects match both filters. Choose All or change the research area.';
  }

  buttons.forEach(button => button.addEventListener('click', () => filter(button.value)));
  area.addEventListener('change', () => filter(toolbar.querySelector('[aria-pressed=true]').value));
  // A direct link from Findings must reveal its target, even after filtering.
  function revealTarget() {
    const target = document.getElementById(location.hash.slice(1));
    if (target?.hidden && grid.contains(target)) {
      area.value = '';
      filter('');
      target.scrollIntoView();
    }
  }
  window.addEventListener('hashchange', revealTarget);
  filter('');
  toolbar.hidden = false;
  revealTarget();
})();
