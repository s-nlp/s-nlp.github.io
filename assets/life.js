'use strict';

(() => {
  const gallery = document.getElementById('life');
  const groups = [...gallery.querySelectorAll('.life-set')];
  const photos = [...gallery.querySelectorAll('.life-frame')];
  const controls = gallery.querySelector('.life-controls');
  const count = controls.querySelector('.life-count');
  let page = 0;

  function showGroup(index) {
    page = (index + groups.length) % groups.length;
    groups.forEach((group, i) => { group.hidden = i !== page; });
    const group = groups[page];
    const first = photos.indexOf(group.querySelector('.life-frame')) + 1;
    const last = first + group.children.length - 1;
    const range = document.createElement('strong');
    range.textContent = first + '–' + last;
    count.replaceChildren(range, ' / ' + photos.length);
  }

  gallery.querySelector('.life-prev').addEventListener('click', () => showGroup(page - 1));
  gallery.querySelector('.life-next').addEventListener('click', () => showGroup(page + 1));
  gallery.addEventListener('keydown', event => {
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
    event.preventDefault();
    showGroup(page + (event.key === 'ArrowLeft' ? -1 : 1));
  });

  const swipeArea = gallery.querySelector('.life-photos');
  let start;
  swipeArea.addEventListener('touchstart', event => {
    start = event.touches.length === 1 ? event.touches[0] : null;
  }, {passive:true});
  swipeArea.addEventListener('touchcancel', () => { start = null; });
  swipeArea.addEventListener('touchend', event => {
    if (!start) return;
    const dx = event.changedTouches[0].clientX - start.clientX;
    const dy = event.changedTouches[0].clientY - start.clientY;
    start = null;
    if (Math.abs(dx) < 42 || Math.abs(dx) < 1.5 * Math.abs(dy)) return;
    showGroup(page + (dx < 0 ? 1 : -1));
  }, {passive:true});

  showGroup(0);
  controls.hidden = groups.length < 2;
})();
