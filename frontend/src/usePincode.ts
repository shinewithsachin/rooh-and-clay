import { useEffect, useState } from 'react';
import { ApiError, api } from './api';
import { PIN_PATTERN } from './india';

export interface PinInfo {
  pincode: string;
  city: string;
  state: string;
  states: string[];
  localities: string[];
}

type PinResponse = { pincode: string; found: false } | ({ found: true } & PinInfo);

export type PinLookup =
  | { status: 'idle' | 'loading' | 'unknown' | 'unavailable' }
  | { status: 'found'; info: PinInfo };

const IDLE: PinLookup = { status: 'idle' };
const LOADING: PinLookup = { status: 'loading' };

// Answers never change during a visit, so each PIN is fetched at most once.
const cache = new Map<string, PinLookup>();

/** Looks up city/state as soon as a complete PIN code is typed. */
export function usePincode(pincode: string): PinLookup {
  const [result, setResult] = useState<PinLookup>(IDLE);

  useEffect(() => {
    if (!PIN_PATTERN.test(pincode)) {
      setResult(IDLE);
      return;
    }
    const cached = cache.get(pincode);
    if (cached) {
      setResult(cached);
      return;
    }
    setResult(LOADING);
    const ctrl = new AbortController();
    api
      .get<PinResponse>(`/pincodes/${pincode}`, { signal: ctrl.signal })
      .then((r) => {
        const next: PinLookup = r.found ? { status: 'found', info: r } : { status: 'unknown' };
        cache.set(pincode, next);
        setResult(next);
      })
      .catch((err: unknown) => {
        // Lookup is a convenience: if it fails, the shopper simply types city and state.
        if (err instanceof ApiError) setResult({ status: 'unavailable' });
      });
    return () => ctrl.abort();
  }, [pincode]);

  return result;
}
