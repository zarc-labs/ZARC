/* SPDX-License-Identifier: MIT */
(function () {
  'use strict';
  const schema = 'zarc.local-studio-project/1';
  function validate(value, revision, catalog) {
    if (!value || typeof value !== 'object' || Array.isArray(value) ||
        Object.keys(value).sort().join(',') !== 'cases,name,schema,source_commit,timeout') {
      throw new Error('Invalid project fields');
    }
    if (value.schema !== schema || !/^[0-9a-f]{40}$/.test(revision) || value.source_commit !== revision) {
      throw new Error('Project schema or exact source revision differs');
    }
    if (typeof value.name !== 'string' || value.name.length < 1 || value.name.length > 80 ||
        /[^\x20-\x7e]/.test(value.name)) throw new Error('Use 1–80 printable ASCII characters for the project name');
    if (!Number.isInteger(value.timeout) || value.timeout < 1 || value.timeout > 3600) throw new Error('Timeout must be 1–3600 seconds');
    if (!Array.isArray(value.cases) || value.cases.length < 1 || value.cases.length > catalog.length ||
        new Set(value.cases).size !== value.cases.length || value.cases.some(x => !catalog.includes(x))) {
      throw new Error('Select unique cases from the fixed native catalog');
    }
    if (catalog.filter(x => value.cases.includes(x)).join(',') !== value.cases.join(',')) {
      throw new Error('Use catalog order in the browser editor; custom order is supported by the local CLI');
    }
    return {schema, name: value.name, source_commit: revision, cases: value.cases.slice(), timeout: value.timeout};
  }
  // A single explicitly saved draft per exact revision. Never migrate implicitly.
  function projectStore(storage, revision, catalog) {
    if (!/^[0-9a-f]{40}$/.test(revision)) throw new Error('Invalid source revision');
    const key = 'zarc.studio.project/1:' + revision;
    return {
      save(value) {
        const normalized = validate(value, revision, catalog);
        storage.setItem(key, JSON.stringify(normalized));
        return normalized;
      },
      restore() {
        const raw = storage.getItem(key);
        if (raw === null) return null;
        if (raw.length > 16384) throw new Error('Saved draft exceeds 16 KiB');
        return validate(JSON.parse(raw), revision, catalog);
      },
      clear() { storage.removeItem(key); }
    };
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = {validate, projectStore};
  if (typeof document === 'undefined') return;
  const root = document.getElementById('studio-project');
  if (!root) return;
  const revision = root.dataset.revision;
  const choices = Array.from(root.querySelectorAll('input[data-studio-case]'));
  const catalog = choices.map(x => x.value);
  const name = document.getElementById('studio-name');
  const timeout = document.getElementById('studio-timeout');
  const output = document.getElementById('studio-output');
  const status = document.getElementById('studio-status');
  const file = document.getElementById('studio-import');
  const download = document.getElementById('studio-download');
  const save = document.getElementById('studio-save');
  const restore = document.getElementById('studio-restore');
  const clear = document.getElementById('studio-clear');
  const storageStatus = document.getElementById('studio-storage-status');
  const newProject = document.getElementById('studio-new');
  function apply(value) {
    name.value = value.name;
    timeout.value = String(value.timeout);
    choices.forEach(x => { x.checked = value.cases.includes(x.value); });
    preview();
  }
  function storageAction(action) {
    try { storageStatus.textContent = action(projectStore(window.localStorage, revision, catalog)); }
    catch (error) { storageStatus.textContent = 'Local draft operation refused: ' + error.message + '. JSON download remains available.'; }
  }
  function current() {
    return validate({schema, name: name.value, source_commit: revision,
      cases: choices.filter(x => x.checked).map(x => x.value), timeout: Number(timeout.value)}, revision, catalog);
  }
  function preview() {
    try {
      output.textContent = JSON.stringify(current(), null, 2);
      status.textContent = 'Valid project plan — native execution NOT RUN';
      download.disabled = false;
    } catch (error) {
      output.textContent = '';
      status.textContent = error.message;
      download.disabled = true;
    }
  }
  root.addEventListener('input', preview);
  root.addEventListener('submit', event => event.preventDefault());
  file.addEventListener('change', async () => {
    try {
      const selected = file.files[0];
      if (!selected || selected.size > 16384) throw new Error('Select a JSON project no larger than 16 KiB');
      // Normalize validated fields before any export; never preserve raw input.
      const raw = await selected.text();
      const value = validate(JSON.parse(raw), revision, catalog);
      apply(value);
    } catch (error) {
      status.textContent = 'Import refused: ' + error.message;
    } finally { file.value = ''; }
  });
  download.addEventListener('click', () => {
    try {
      const data = JSON.stringify(current(), null, 2) + '\n';
      const url = URL.createObjectURL(new Blob([data], {type:'application/json'}));
      const link = document.createElement('a');
      link.href = url;
      link.download = 'zarc-studio-project.json';
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) { status.textContent = error.message; }
  });
  save.addEventListener('click', () => storageAction(store => {
    store.save(current());
    return 'Draft saved in this browser for this exact source revision.';
  }));
  restore.addEventListener('click', () => storageAction(store => {
    const value = store.restore();
    if (value === null) return 'No saved draft for this source revision.';
    apply(value);
    return 'Saved draft restored. Native execution NOT RUN.';
  }));
  clear.addEventListener('click', () => storageAction(store => {
    store.clear();
    return 'Saved draft removed. Current editor contents unchanged.';
  }));
  newProject.addEventListener('click', () => {
    root.reset();
    preview();
    storageStatus.textContent = 'New project initialized. Any saved browser draft remains unchanged.';
  });
  preview();
}());
