import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError, api } from './api';

// Session-level memory cache so revisiting a page renders instantly while it revalidates.
const memory = new Map<string, unknown>();

interface ApiState<T> {
  data: T | undefined;
  error: ApiError | null;
  loading: boolean;
}

/** GET with abort-on-unmount, stale-while-revalidate and a manual reload. Pass null to skip. */
export function useApi<T>(path: string | null): ApiState<T> & { reload: () => void } {
  const [state, setState] = useState<ApiState<T>>(() => ({
    data: path ? (memory.get(path) as T | undefined) : undefined,
    error: null,
    loading: Boolean(path) && !memory.has(path ?? ''),
  }));
  const [nonce, setNonce] = useState(0);
  const current = useRef(path);

  useEffect(() => {
    current.current = path;
    if (!path) return;
    const ctrl = new AbortController();
    setState({ data: memory.get(path) as T | undefined, error: null, loading: !memory.has(path) });
    api
      .get<T>(path, { signal: ctrl.signal })
      .then((data) => {
        memory.set(path, data);
        if (current.current === path) setState({ data, error: null, loading: false });
      })
      .catch((error: unknown) => {
        if (error instanceof ApiError) setState((s) => ({ ...s, error, loading: false }));
      });
    return () => ctrl.abort();
  }, [path, nonce]);

  const reload = useCallback(() => {
    if (path) memory.delete(path);
    setNonce((n) => n + 1);
  }, [path]);

  return { ...state, reload };
}

export function invalidateApiCache(prefix = ''): void {
  for (const key of memory.keys()) if (key.startsWith(prefix)) memory.delete(key);
}
