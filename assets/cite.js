'use strict';

(() => {
  const entry = document.getElementById('bib-entry');
  if (entry) document.querySelector('.bib-copy').hidden = false;

  const status = document.createElement('div');
  status.className = 'copy-status';
  status.setAttribute('role', 'status');
  document.body.append(status);
  let timer;

  function manualCopy(text, source) {
    const dialog = document.createElement('dialog');
    dialog.className = 'manual-copy';
    dialog.setAttribute('aria-label', 'Copy BibTeX');
    const label = document.createElement('label');
    label.textContent = 'Select and copy the BibTeX entry from ' + source + '.';
    const field = document.createElement('textarea');
    field.readOnly = true;
    field.value = text;
    label.append(field);
    const close = document.createElement('button');
    close.className = 'button';
    close.textContent = 'Close';
    close.addEventListener('click', () => dialog.close());
    dialog.addEventListener('close', () => dialog.remove());
    dialog.append(label, close);
    document.body.append(dialog);
    dialog.showModal();
    field.focus();
    field.select();
  }

  document.addEventListener('click', async event => {
    const button = event.target.closest('.bib-copy');
    if (!button) return;
    const generated = button.dataset.origin;
    const record = entry || generated ? null : bibliography[button.dataset.slug];
    const text = entry ? entry.textContent : button.dataset.entry || record.text;
    let source;
    if (generated) {
      source = 'the ' + generated;
    } else {
      const url = entry ? document.querySelector('.citation-tools a').href : record.source;
      source = new URL(url).hostname === 'aclanthology.org' ? 'ACL Anthology' : 'DBLP';
    }
    clearTimeout(timer);
    status.textContent = '';
    try {
      await navigator.clipboard.writeText(text);
      status.textContent = generated ? 'Copied BibTeX generated from ' + source : 'BibTeX copied from ' + source;
      timer = setTimeout(() => { status.textContent = ''; }, 2500);
    } catch {
      manualCopy(text, source);
    }
  });
})();
