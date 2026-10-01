// Thin client for the WebHarvest HTTP API (served from the same origin).

export class ApiError extends Error {
  constructor(message, { code = 'error', status = 0 } = {}) {
    super(message);
    this.name = 'ApiError';
    this.code = code;
    this.status = status;
  }
}

const REQUEST_TIMEOUT_MS = 60_000;

async function readJson(response) {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

export async function checkHealth({ signal } = {}) {
  const response = await fetch('/api/health', { signal, cache: 'no-store' });
  if (!response.ok) throw new ApiError('API unavailable', { status: response.status });
  return response.json();
}

/**
 * POST /api/extract. Resolves with the response body or rejects with ApiError.
 * The request is aborted after REQUEST_TIMEOUT_MS or when `signal` aborts.
 */
export async function extractDataset({ url, fields }, { signal } = {}) {
  const timeout = AbortSignal.timeout(REQUEST_TIMEOUT_MS);
  const combined =
    signal && typeof AbortSignal.any === 'function' ? AbortSignal.any([signal, timeout]) : (signal ?? timeout);

  let response;
  try {
    response = await fetch('/api/extract', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url, fields }),
      signal: combined,
    });
  } catch (error) {
    if (signal?.aborted) throw new ApiError('Request cancelled.', { code: 'cancelled' });
    if (timeout.aborted) {
      throw new ApiError('The request took too long. Try again or choose a smaller page.', {
        code: 'timeout',
      });
    }
    throw new ApiError(
      'Could not reach the WebHarvest server. Make sure the backend is running.',
      { code: 'network' },
    );
  }

  const body = await readJson(response);
  if (!response.ok) {
    throw new ApiError(body?.message || `Request failed with status ${response.status}.`, {
      code: body?.error || 'error',
      status: response.status,
    });
  }
  if (!body || !Array.isArray(body.rows)) {
    throw new ApiError('The server returned an unexpected response.', { code: 'bad_response' });
  }
  return body;
}
