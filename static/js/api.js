// Fetch helpers for the panel's JSON endpoints.

export class HttpError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "HttpError";
    this.status = status;
  }
}

/**
 * GET a JSON endpoint.
 * - `signal` lets the caller cancel (the poller does this when it stops).
 * - `timeout` aborts a request that hangs, so the poll loop can never stall.
 */
export async function fetchJSON(url, { signal, timeout = 8000 } = {}) {
  const controller = new AbortController();
  const timer = setTimeout(
    () => controller.abort(new DOMException("The request timed out.", "TimeoutError")),
    timeout,
  );
  const forwardAbort = () => controller.abort(signal.reason);
  if (signal?.aborted) forwardAbort();
  signal?.addEventListener("abort", forwardAbort, { once: true });

  try {
    const response = await fetch(url, {
      signal: controller.signal,
      headers: { Accept: "application/json" },
      credentials: "same-origin",
      cache: "no-store",
    });
    if (!response.ok) {
      let message = `Request failed (HTTP ${response.status}).`;
      try {
        message = (await response.json()).error || message;
      } catch {
        /* body was not JSON */
      }
      throw new HttpError(message, response.status);
    }
    return await response.json();
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", forwardAbort);
  }
}

export function fetchServerStatuses({ serverId, signal } = {}) {
  const query = serverId ? `?id=${encodeURIComponent(serverId)}` : "";
  return fetchJSON(`/api/servers/status${query}`, { signal });
}

/** A 401 means the session expired: send the user back to the login page. */
export function redirectIfSignedOut(error) {
  if (error instanceof HttpError && error.status === 401) {
    window.location.assign(`/login?next=${encodeURIComponent(window.location.pathname)}`);
    return true;
  }
  return false;
}
