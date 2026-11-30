import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { api } from '../api';
import type { User } from '../types';
import { invalidateApiCache } from '../useApi';

interface AuthValue {
  user: User | null;
  ready: boolean;
  login: (email: string, password: string) => Promise<User>;
  register: (name: string, email: string, password: string) => Promise<User>;
  /** Sets a new password from an emailed reset link, and signs in. */
  resetPassword: (token: string, password: string) => Promise<User>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthValue | null>(null);

// Session cookies are httpOnly, so JavaScript cannot see them. This flag remembers that the
// browser has signed in, so anonymous visitors skip the session check (two API calls) entirely.
const SIGNED_IN_HINT = 'rooh-and-clay:signed-in';

function setHint(signedIn: boolean): void {
  try {
    if (signedIn) localStorage.setItem(SIGNED_IN_HINT, '1');
    else localStorage.removeItem(SIGNED_IN_HINT);
  } catch {
    // storage unavailable: fall back to always checking
  }
}

function hasHint(): boolean {
  try {
    return localStorage.getItem(SIGNED_IN_HINT) === '1';
  } catch {
    return true;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    if (!hasHint()) {
      setReady(true);
      return;
    }
    api
      .get<{ user: User }>('/auth/me')
      .then((d) => setUser(d.user))
      .catch(() => {
        setHint(false);
        setUser(null);
      })
      .finally(() => setReady(true));
  }, []);

  const signedIn = useCallback((u: User) => {
    invalidateApiCache();
    setHint(true);
    setUser(u);
    return u;
  }, []);

  const login = useCallback(
    async (email: string, password: string) =>
      signedIn((await api.post<{ user: User }>('/auth/login', { email, password })).user),
    [signedIn],
  );

  const register = useCallback(
    async (name: string, email: string, password: string) =>
      signedIn((await api.post<{ user: User }>('/auth/register', { name, email, password })).user),
    [signedIn],
  );

  const resetPassword = useCallback(
    async (token: string, password: string) =>
      signedIn((await api.post<{ user: User }>('/auth/reset', { token, password })).user),
    [signedIn],
  );

  const logout = useCallback(async () => {
    try {
      await api.post('/auth/logout');
    } finally {
      invalidateApiCache();
      setHint(false);
      setUser(null);
    }
  }, []);

  const value = useMemo(
    () => ({ user, ready, login, register, resetPassword, logout }),
    [user, ready, login, register, resetPassword, logout],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>');
  return ctx;
}
