import { useState, type FormEvent, type ReactNode } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { ApiError } from '../api';
import Logo from '../components/Logo';
import PasswordInput from '../components/PasswordInput';
import ProductArt from '../components/ProductArt';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';
import { useToast } from '../context/ToastContext';
import type { User } from '../types';

/** Where to go after signing in: back where they came from, else home (admins: the Studio). */
export function nextPath(from: unknown, user: Pick<User, 'role'>): string {
  const safe = typeof from === 'string' && from.startsWith('/') && !from.startsWith('//') && !/^\/(login|register|forgot-password|reset-password)\b/.test(from);
  if (safe) return from;
  return user.role === 'admin' ? '/admin' : '/';
}

export const BENEFITS = [
  ['Track every order', 'See each piece move from placed to confirmed, shipped and delivered.'],
  ['Checkout in seconds', 'Your delivery address is remembered for next time.'],
  ['Change your mind', 'Cancel any order yourself until we confirm it.'],
] as const;

export function AuthShell({ title, subtitle, aside, children }: { title: string; subtitle: string; aside?: ReactNode; children: ReactNode }) {
  return (
    <div className="auth">
      <div className="auth__art">
        {aside ?? (
          <>
            <ProductArt art="diya" palette={['#c46a45', '#f3ead8', '#7a3b22']} seed="auth" />
            <p>“Every piece carries a little rooh of the hands that made it.”</p>
          </>
        )}
      </div>
      <div className="auth__panel">
        <Logo variant="mark" className="auth__logo" />
        <h1>{title}</h1>
        <p className="lede">{subtitle}</p>
        {children}
      </div>
    </div>
  );
}

export default function Login() {
  const { user, login } = useAuth();
  const { count } = useCart();
  const toast = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const [form, setForm] = useState({ email: '', password: '' });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const from = (location.state as { from?: string } | null)?.from;
  const fromCheckout = from === '/checkout';

  if (user) return <Navigate to={nextPath(from, user)} replace />;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const signedIn = await login(form.email, form.password);
      toast(`Welcome back, ${signedIn.name.split(' ')[0]}`, 'success');
      navigate(nextPath(from, signedIn), { replace: true });
    } catch (err) {
      const wrong = err instanceof ApiError && err.code === 'INVALID_CREDENTIALS';
      setError(wrong ? 'Incorrect email or password. Tap the eye icon to check what you typed.' : err instanceof Error ? err.message : 'Sign in failed');
      setBusy(false);
    }
  };

  return (
    <AuthShell
      title="Welcome back"
      subtitle={fromCheckout ? 'Sign in to place your order.' : 'Sign in to check out faster and follow your orders.'}
    >
      {fromCheckout && count > 0 && (
        <p className="notice">Your bag is saved ({count} {count === 1 ? 'item' : 'items'}). It will be waiting after you sign in.</p>
      )}
      <form onSubmit={submit} className="stack">
        <label className="field">
          <span>Email</span>
          <input className="input" type="email" autoComplete="email" required maxLength={254}
            value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
        </label>
        <label className="field">
          <span>Password</span>
          <PasswordInput autoComplete="current-password" required maxLength={128}
            value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
        </label>
        <Link to="/forgot-password" className="field__link">Forgot your password?</Link>
        {error && <p className="form-error" role="alert">{error}</p>}
        <button className="btn btn--primary btn--block" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
      </form>

      <div className="signup-card">
        <div>
          <strong>New to Rooh &amp; Clay?</strong>
          <p>Create an account in under a minute.</p>
        </div>
        <Link to="/register" state={location.state} className="btn btn--ghost btn--small">Create account</Link>
      </div>
    </AuthShell>
  );
}
