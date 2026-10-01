import { ApiError, checkHealth, extractDataset } from './api.js';
import { datasetFilename, toCSV, toJSON } from './export.js';
import { MAX_FIELDS, SUGGESTED_FIELDS, addFields, parseFieldInput } from './fields.js';
import {
  formatDuration,
  isHttpUrl,
  looksLikeImageUrl,
  normalizeUrlInput,
  pluralize,
  truncate,
  validateUrlInput,
} from './utils.js';

const EXAMPLE = {
  url: 'https://books.toscrape.com',
  fields: ['Title', 'Price', 'Rating', 'Availability', 'Image', 'Link'],
};
const STORAGE_KEY = 'webharvest:last-input';
const CELL_MAX_CHARS = 120;

const $ = (selector) => document.querySelector(selector);

const el = {
  form: $('#extract-form'),
  url: $('#url-input'),
  urlError: $('#url-error'),
  chipInput: $('#chip-input'),
  chips: $('#field-chips'),
  fieldInput: $('#field-input'),
  fieldCount: $('#field-count'),
  fieldsError: $('#fields-error'),
  suggestions: $('#suggestions'),
  exampleBtn: $('#example-btn'),
  submitBtn: $('#submit-btn'),
  output: $('#output'),
  loading: $('#state-loading'),
  cancelBtn: $('#cancel-btn'),
  error: $('#state-error'),
  errorTitle: $('#error-title'),
  errorMessage: $('#error-message'),
  errorHint: $('#error-hint'),
  empty: $('#state-empty'),
  results: $('#state-results'),
  resultsMeta: $('#results-meta'),
  notice: $('#detection-notice'),
  warnings: $('#warnings'),
  coverage: $('#coverage'),
  tabTable: $('#tab-table'),
  tabJson: $('#tab-json'),
  viewTable: $('#view-table'),
  viewJson: $('#view-json'),
  table: $('#data-table'),
  copyBtn: $('#copy-btn'),
  apiStatus: $('#api-status'),
  toast: $('#toast'),
};

const state = {
  fields: [],
  result: null,
  controller: null,
};

// ---------------------------------------------------------------------------
// Small DOM helpers
// ---------------------------------------------------------------------------

function h(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (key === 'class') node.className = value;
    else if (key === 'text') node.textContent = value;
    else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? '' : value);
  }
  for (const child of [].concat(children)) {
    if (child !== null && child !== undefined) {
      node.append(child instanceof Node ? child : document.createTextNode(String(child)));
    }
  }
  return node;
}

let toastTimer;
function showToast(message) {
  el.toast.textContent = message;
  el.toast.hidden = false;
  el.toast.classList.add('visible');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    el.toast.classList.remove('visible');
    setTimeout(() => (el.toast.hidden = true), 200);
  }, 2400);
}

function setFieldError(node, message) {
  node.textContent = message;
  node.hidden = !message;
}

// ---------------------------------------------------------------------------
// Persistence (best effort; the app works without it)
// ---------------------------------------------------------------------------

function saveInput() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({ url: el.url.value, fields: state.fields }));
  } catch {
    /* storage unavailable */
  }
}

function loadInput() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null');
    if (saved && typeof saved.url === 'string' && Array.isArray(saved.fields)) return saved;
  } catch {
    /* storage unavailable or corrupt */
  }
  return null;
}

// ---------------------------------------------------------------------------
// Field chips
// ---------------------------------------------------------------------------

function renderChips() {
  el.chips.replaceChildren(
    ...state.fields.map((name, index) =>
      h('li', { class: 'chip' }, [
        h('span', { text: name }),
        h('button', {
          type: 'button',
          class: 'chip-remove',
          'aria-label': `Remove ${name}`,
          text: '×',
          onclick: () => removeField(index),
        }),
      ]),
    ),
  );
  el.fieldCount.textContent = `${state.fields.length} / ${MAX_FIELDS}`;
  el.fieldInput.placeholder = state.fields.length
    ? 'Add another column…'
    : 'Type a column name and press Enter';

  const chosen = new Set(state.fields.map((f) => f.toLowerCase()));
  el.suggestions.replaceChildren(
    ...SUGGESTED_FIELDS.filter((name) => !chosen.has(name.toLowerCase())).map((name) =>
      h('button', {
        type: 'button',
        class: 'suggestion',
        text: `+ ${name}`,
        'aria-label': `Add column ${name}`,
        onclick: () => {
          addFromText(name);
          el.fieldInput.focus();
        },
      }),
    ),
  );
}

function addFromText(text) {
  const names = parseFieldInput(text);
  if (!names.length) return;
  const { fields, rejected } = addFields(state.fields, names);
  state.fields = fields;
  setFieldError(
    el.fieldsError,
    rejected.length
      ? fields.length >= MAX_FIELDS
        ? `You can add up to ${MAX_FIELDS} columns.`
        : 'Column names must be 80 characters or fewer.'
      : '',
  );
  renderChips();
  saveInput();
}

function removeField(index) {
  state.fields.splice(index, 1);
  setFieldError(el.fieldsError, '');
  renderChips();
  saveInput();
  el.fieldInput.focus();
}

el.fieldInput.addEventListener('keydown', (event) => {
  if (event.key === 'Enter' || event.key === ',') {
    if (el.fieldInput.value.trim()) {
      event.preventDefault();
      addFromText(el.fieldInput.value);
      el.fieldInput.value = '';
    } else if (event.key === ',') {
      event.preventDefault();
    }
    // An empty Enter falls through and submits the form.
  } else if (event.key === 'Backspace' && !el.fieldInput.value && state.fields.length) {
    removeField(state.fields.length - 1);
  }
});

el.fieldInput.addEventListener('paste', (event) => {
  const text = event.clipboardData?.getData('text') ?? '';
  if (/[\n,;]/.test(text)) {
    event.preventDefault();
    addFromText(text);
  }
});

el.fieldInput.addEventListener('blur', () => {
  if (el.fieldInput.value.trim()) {
    addFromText(el.fieldInput.value);
    el.fieldInput.value = '';
  }
});

el.chipInput.addEventListener('click', (event) => {
  if (event.target === el.chipInput || event.target === el.chips) el.fieldInput.focus();
});

el.url.addEventListener('input', () => {
  setFieldError(el.urlError, '');
  el.url.removeAttribute('aria-invalid');
  saveInput();
});

// ---------------------------------------------------------------------------
// Output states
// ---------------------------------------------------------------------------

function showState(name) {
  el.loading.hidden = name !== 'loading';
  el.error.hidden = name !== 'error';
  el.empty.hidden = name !== 'empty';
  el.results.hidden = name !== 'results';
  el.output.setAttribute('aria-busy', String(name === 'loading'));
}

function setBusy(busy) {
  el.submitBtn.disabled = busy;
  el.submitBtn.classList.toggle('is-loading', busy);
  el.exampleBtn.disabled = busy;
}

const ERROR_HINTS = {
  network: 'Start the server with “make dev” (or see the README), then reload this page.',
  blocked_url: 'For safety, WebHarvest only fetches public websites.',
  invalid_url: 'Check the address for typos. It should look like https://example.com/page.',
  upstream_status:
    'The site may be down, require a login or block automated requests. Try the link in your browser.',
  unsupported_content: 'Link directly to a web page rather than a PDF, image or other file.',
  too_large: 'Try a more specific page, such as a single category or search results page.',
  timeout: 'The site was slow to respond. Try again in a moment.',
  fetch_failed: 'Make sure the address is correct and the site is reachable.',
};

function showError(error) {
  el.errorTitle.textContent =
    error.code === 'network' ? 'Can’t reach the server' : 'Couldn’t extract this page';
  el.errorMessage.textContent = error.message || 'An unexpected error occurred.';
  el.errorHint.textContent = ERROR_HINTS[error.code] || '';
  el.errorHint.hidden = !el.errorHint.textContent;
  showState('error');
}

// ---------------------------------------------------------------------------
// Results
// ---------------------------------------------------------------------------

function renderCell(value, kind) {
  if (value === null || value === undefined || value === '') {
    return h('td', { class: 'cell-empty' }, h('span', { 'aria-label': 'No value', text: '—' }));
  }
  if (isHttpUrl(value)) {
    const link = h('a', {
      href: value,
      target: '_blank',
      rel: 'noopener noreferrer nofollow',
      title: value,
      text: truncate(value.replace(/^https?:\/\//, ''), 48),
    });
    if (kind === 'image' || looksLikeImageUrl(value)) {
      const fileName = new URL(value).pathname.split('/').filter(Boolean).pop() || value;
      link.textContent = truncate(fileName, 32);
      const img = h('img', {
        src: value,
        alt: '',
        loading: 'lazy',
        decoding: 'async',
        referrerpolicy: 'no-referrer',
        class: 'thumb',
      });
      img.addEventListener('error', () => img.remove(), { once: true });
      return h('td', {}, h('div', { class: 'cell-media' }, [img, link]));
    }
    return h('td', { class: 'cell-link' }, link);
  }
  const text = String(value);
  return h('td', {
    title: text.length > CELL_MAX_CHARS ? text : undefined,
    text: truncate(text, CELL_MAX_CHARS),
  });
}

function renderTable(result) {
  const kinds = Object.fromEntries(result.field_stats.map((s) => [s.name, s.kind]));
  const head = h(
    'thead',
    {},
    h('tr', {}, [
      h('th', { scope: 'col', class: 'col-index', text: '#' }),
      ...result.fields.map((f) => h('th', { scope: 'col', text: f })),
    ]),
  );
  const body = h(
    'tbody',
    {},
    result.rows.map((row, i) =>
      h('tr', {}, [
        h('td', { class: 'col-index', text: String(i + 1) }),
        ...result.fields.map((f) => renderCell(row[f], kinds[f])),
      ]),
    ),
  );
  el.table.replaceChildren(head, body);
}

function coverageLevel(rate) {
  if (rate >= 0.8) return 'high';
  if (rate >= 0.4) return 'mid';
  return 'low';
}

function renderResults(result) {
  state.result = result;
  const rows = result.rows.length;
  const cols = result.fields.length;

  const source = h('a', {
    href: result.url,
    target: '_blank',
    rel: 'noopener noreferrer nofollow',
    text: truncate(result.url.replace(/^https?:\/\//, ''), 60),
  });
  el.resultsMeta.replaceChildren(
    `${pluralize(rows, 'row')} · ${pluralize(cols, 'column')} · ${formatDuration(result.elapsed_ms)} · from `,
    source,
  );

  if (result.mode === 'records') {
    el.notice.className = 'notice notice-ok';
    el.notice.replaceChildren(
      h('strong', { text: `Found ${pluralize(result.record_count, 'repeating item')}` }),
      ' on the page and read each column from inside every item. ',
      h('code', { title: 'Where the items were found', text: result.record_selector }),
    );
  } else {
    el.notice.className = 'notice notice-info';
    el.notice.replaceChildren(
      h('strong', { text: 'Whole-page extraction. ' }),
      'No list of similar items was found, so each column lists every match on the page',
      cols > 1 ? ' and values in the same row may come from different parts of it.' : '.',
    );
  }

  const warnings = result.warnings.filter((w) => !w.includes('independently'));
  el.warnings.replaceChildren(...warnings.map((w) => h('li', { text: w })));
  el.warnings.hidden = warnings.length === 0;

  el.coverage.replaceChildren(
    ...result.field_stats.map((stat) =>
      h(
        'span',
        {
          class: `coverage-pill coverage-${coverageLevel(stat.fill_rate)}`,
          title: `${stat.filled} of ${rows} rows have a value`,
        },
        [h('span', { text: stat.name }), h('b', { text: `${Math.round(stat.fill_rate * 100)}%` })],
      ),
    ),
  );

  renderTable(result);
  el.viewJson.textContent = toJSON(result.rows);
  selectView('table');
  showState('results');
}

function selectView(view) {
  const isTable = view === 'table';
  el.tabTable.setAttribute('aria-selected', String(isTable));
  el.tabJson.setAttribute('aria-selected', String(!isTable));
  el.viewTable.hidden = !isTable;
  el.viewJson.hidden = isTable;
}

el.tabTable.addEventListener('click', () => selectView('table'));
el.tabJson.addEventListener('click', () => selectView('json'));
for (const tab of [el.tabTable, el.tabJson]) {
  tab.addEventListener('keydown', (event) => {
    if (event.key === 'ArrowRight' || event.key === 'ArrowLeft') {
      const next = tab === el.tabTable ? el.tabJson : el.tabTable;
      next.click();
      next.focus();
    }
  });
}

function download(format) {
  const result = state.result;
  if (!result) return;
  const content = format === 'csv' ? toCSV(result.fields, result.rows) : toJSON(result.rows);
  const type = format === 'csv' ? 'text/csv;charset=utf-8' : 'application/json';
  const blob = new Blob([format === 'csv' ? '﻿' : '', content], { type });
  const url = URL.createObjectURL(blob);
  const link = h('a', { href: url, download: datasetFilename(result.url, format) });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

for (const button of document.querySelectorAll('[data-download]')) {
  button.addEventListener('click', () => download(button.dataset.download));
}

el.copyBtn.addEventListener('click', async () => {
  if (!state.result) return;
  const text = el.viewJson.hidden
    ? toCSV(state.result.fields, state.result.rows)
    : toJSON(state.result.rows);
  try {
    await navigator.clipboard.writeText(text);
    showToast(`Copied ${pluralize(state.result.rows.length, 'row')} as ${el.viewJson.hidden ? 'CSV' : 'JSON'}`);
  } catch {
    showToast('Copy failed. Your browser blocked clipboard access.');
  }
});

// ---------------------------------------------------------------------------
// Submit
// ---------------------------------------------------------------------------

function validate() {
  const urlError = validateUrlInput(el.url.value);
  setFieldError(el.urlError, urlError);
  el.url.toggleAttribute('aria-invalid', Boolean(urlError));

  const fieldsError = state.fields.length ? '' : 'Add at least one column, e.g. “Title”.';
  setFieldError(el.fieldsError, fieldsError);

  if (urlError) el.url.focus();
  else if (fieldsError) el.fieldInput.focus();
  return !urlError && !fieldsError;
}

async function runExtraction() {
  if (el.fieldInput.value.trim()) {
    addFromText(el.fieldInput.value);
    el.fieldInput.value = '';
  }
  if (!validate()) return;

  const url = normalizeUrlInput(el.url.value);
  el.url.value = url;
  saveInput();

  state.controller?.abort();
  const controller = new AbortController();
  state.controller = controller;

  setBusy(true);
  showState('loading');
  el.loading.scrollIntoView({ behavior: 'smooth', block: 'nearest' });

  try {
    const result = await extractDataset({ url, fields: state.fields }, { signal: controller.signal });
    if (controller.signal.aborted) return;
    if (result.rows.length === 0) showState('empty');
    else renderResults(result);
  } catch (error) {
    if (error instanceof ApiError && error.code === 'cancelled') {
      showState('none');
      return;
    }
    showError(error instanceof ApiError ? error : new ApiError(String(error)));
  } finally {
    if (state.controller === controller) {
      state.controller = null;
      setBusy(false);
    }
  }
}

el.form.addEventListener('submit', (event) => {
  event.preventDefault();
  runExtraction();
});

el.cancelBtn.addEventListener('click', () => state.controller?.abort());

el.exampleBtn.addEventListener('click', () => {
  el.url.value = EXAMPLE.url;
  state.fields = [];
  addFromText(EXAMPLE.fields.join(','));
  setFieldError(el.urlError, '');
  runExtraction();
});

// ---------------------------------------------------------------------------
// API status
// ---------------------------------------------------------------------------

async function updateApiStatus() {
  const label = el.apiStatus.querySelector('.api-status-label');
  if (location.protocol === 'file:') {
    el.apiStatus.dataset.state = 'offline';
    label.textContent = 'Open via the server';
    showError(
      new ApiError(
        'This page was opened as a local file. Start the backend and open http://localhost:8000 instead.',
        { code: 'network' },
      ),
    );
    return;
  }
  try {
    const health = await checkHealth({ signal: AbortSignal.timeout(5000) });
    el.apiStatus.dataset.state = 'online';
    label.textContent = 'Ready';
    el.apiStatus.title = `WebHarvest API v${health.version}`;
  } catch {
    el.apiStatus.dataset.state = 'offline';
    label.textContent = 'Server offline';
  }
}

// ---------------------------------------------------------------------------
// Init
// ---------------------------------------------------------------------------

const saved = loadInput();
if (saved) {
  el.url.value = saved.url;
  state.fields = addFields([], saved.fields.filter((f) => typeof f === 'string')).fields;
}
renderChips();
showState('none');
updateApiStatus();
