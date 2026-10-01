// Small, DOM-free utilities.

export function isHttpUrl(value) {
  if (typeof value !== 'string' || !/^https?:\/\//i.test(value)) return false;
  try {
    const url = new URL(value);
    return url.protocol === 'http:' || url.protocol === 'https:';
  } catch {
    return false;
  }
}

const IMAGE_EXTENSION = /\.(?:png|jpe?g|gif|webp|avif|svg|bmp)(?:[?#].*)?$/i;

export function looksLikeImageUrl(value) {
  return isHttpUrl(value) && IMAGE_EXTENSION.test(value);
}

export function truncate(text, max) {
  const value = String(text ?? '');
  return value.length > max ? `${value.slice(0, max - 1)}…` : value;
}

/** Add https:// when the user typed a bare domain. Returns '' for blank input. */
export function normalizeUrlInput(raw) {
  const value = String(raw ?? '').trim();
  if (!value) return '';
  return /^[a-z][a-z0-9+.-]*:\/\//i.test(value) ? value : `https://${value}`;
}

/** Returns an error message, or '' when the URL looks usable. */
export function validateUrlInput(raw) {
  const url = normalizeUrlInput(raw);
  if (!url) return 'Enter the address of the page you want to extract data from.';
  if (!isHttpUrl(url)) return 'Only http:// and https:// links are supported.';
  const { hostname } = new URL(url);
  if (!hostname.includes('.') && hostname !== 'localhost') {
    return 'That doesn’t look like a complete web address (e.g. example.com).';
  }
  return '';
}

export function formatDuration(ms) {
  if (!Number.isFinite(ms)) return '';
  return ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`;
}

export function pluralize(count, singular, plural = `${singular}s`) {
  return `${count.toLocaleString('en-US')} ${count === 1 ? singular : plural}`;
}
