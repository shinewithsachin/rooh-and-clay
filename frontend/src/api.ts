interface ErrorBody {
  error?: { code?: string; message?: string; fields?: { path: string; message: string }[] };
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string | undefined;
  readonly fields: { path: string; message: string }[];

  constructor(status: number, body: ErrorBody | null) {
    super(body?.error?.message || 'Something went wrong. Please try again.');
    this.status = status;
    this.code = body?.error?.code;
    this.fields = body?.error?.fields ?? [];
  }

  fieldError(name: string): string | undefined {
    return this.fields.find((f) => f.path === name || f.path.endsWith(`.${name}`))?.message;
  }
}

const NO_REFRESH = new Set(['/auth/login', '/auth/register', '/auth/refresh', '/auth/logout', '/auth/forgot', '/auth/reset']);

// One shared refresh call, so a burst of expired requests triggers a single rotation.
let refreshing: Promise<boolean> | null = null;
function refreshSession(): Promise<boolean> {
  refreshing ??= fetch('/api/auth/refresh', {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'X-Requested-With': 'rooh-and-clay' },
  })
    .then((r) => r.ok)
    .catch(() => false)
    .finally(() => {
      refreshing = null;
    });
  return refreshing;
}

interface RequestOptions {
  method?: string;
  body?: unknown;
  signal?: AbortSignal;
  retry?: boolean;
}

async function request<T>(path: string, { method = 'GET', body, signal, retry = true }: RequestOptions = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      method,
      signal,
      credentials: 'same-origin',
      headers: {
        'X-Requested-With': 'rooh-and-clay',
        // FormData sets its own multipart boundary header.
        ...(body !== undefined && !(body instanceof FormData) && { 'Content-Type': 'application/json' }),
      },
      body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') throw err;
    throw new ApiError(0, { error: { message: 'You appear to be offline. Check your connection and try again.' } });
  }

  if (res.status === 401 && retry && !NO_REFRESH.has(path) && (await refreshSession())) {
    return request<T>(path, { method, body, signal, retry: false });
  }
  if (res.status === 204) return null as T;

  const data: unknown = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, data as ErrorBody | null);
  return data as T;
}

export const api = {
  get: <T>(path: string, opts?: { signal?: AbortSignal }) => request<T>(path, opts),
  post: <T = unknown>(path: string, body?: unknown) => request<T>(path, { method: 'POST', body }),
  put: <T = unknown>(path: string, body: unknown) => request<T>(path, { method: 'PUT', body }),
  patch: <T = unknown>(path: string, body: unknown) => request<T>(path, { method: 'PATCH', body }),
  del: (path: string) => request<null>(path, { method: 'DELETE' }),
  upload: <T>(path: string, file: File) => {
    const form = new FormData();
    form.append('file', file);
    return request<T>(path, { method: 'POST', body: form });
  },
  download,
};

/**
 * Saves a file from the API (e.g. an invoice PDF) under the server's filename. Fetching it
 * (rather than linking) lets an expired session refresh first, and avoids popup blockers.
 */
async function download(path: string, fallbackName: string): Promise<void> {
  const get = () =>
    fetch(`/api${path}`, { credentials: 'same-origin', headers: { 'X-Requested-With': 'rooh-and-clay' } }).catch(() => null);
  let res = await get();
  if (res?.status === 401 && (await refreshSession())) res = await get();
  if (!res) throw new ApiError(0, { error: { message: 'You appear to be offline. Check your connection and try again.' } });
  if (!res.ok) throw new ApiError(res.status, (await res.json().catch(() => null)) as ErrorBody | null);

  const blob = await res.blob();
  const name = /filename="([^"]+)"/.exec(res.headers.get('content-disposition') ?? '')?.[1] ?? fallbackName;
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}
