// Pure helpers that turn extracted rows into downloadable files.

// Values starting with these characters are interpreted as formulas by
// spreadsheet apps (CSV injection). We prefix them with an apostrophe.
const FORMULA_PREFIX = /^[=+@\t\r]|^-(?![\d.\s])/;

export function escapeCsvValue(value) {
  if (value === null || value === undefined) return '';
  let text = String(value);
  if (FORMULA_PREFIX.test(text)) text = `'${text}`;
  if (/[",\r\n]/.test(text)) text = `"${text.replace(/"/g, '""')}"`;
  return text;
}

/** RFC 4180 CSV with a header row. Missing values become empty cells. */
export function toCSV(fields, rows) {
  const lines = [fields.map(escapeCsvValue).join(',')];
  for (const row of rows) {
    lines.push(fields.map((field) => escapeCsvValue(row[field])).join(','));
  }
  return `${lines.join('\r\n')}\r\n`;
}

export function toJSON(rows) {
  return `${JSON.stringify(rows, null, 2)}\n`;
}

/** e.g. "books-toscrape-com-2026-01-31.csv" */
export function datasetFilename(url, extension, date = new Date()) {
  let host = 'dataset';
  try {
    host = new URL(url).hostname.replace(/^www\./, '') || host;
  } catch {
    // keep the default name
  }
  const slug = host.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
  const day = date.toISOString().slice(0, 10);
  return `${slug || 'dataset'}-${day}.${extension}`;
}
