import { useState, type FormEvent } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { ApiError, api } from '../api';
import PasswordInput from '../components/PasswordInput';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { AuthShell } from './Login';

const RULES = [
  { label: '8+ characters', test: (p: string) => p.length >= 8 },
  { label: 'a letter', test: (p: string) => /[A-Za-z]/.test(p) },
  { label: 'a number', test: (p: string) => /\d/.test(p) },
];

/** Step 1: ask for the email. The answer never reveals whether an account exists. */
export function ForgotPassword() {
  const [email, setEmail] = useState('');
  const [sent, setSent] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await api.post<{ message: string }>('/auth/forgot', { email: email.trim() });
      setSent(r.message);
    } catch (err) {
      setError(err instanceof ApiError && err.fieldError('email') ? 'Enter a valid email address' : err instanceof Error ? err.message : 'Something went wrong');
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell title="Forgot your password?" subtitle="Enter the email you shop with and we'll send you a link to choose a new one.">
      {sent ? (
        <div className="stack">
          <p className="notice notice--ok" role="status">{sent}</p>
          <p className="hint">Can't see it? Check your spam or promotions folder, or wait a minute and try again.</p>
          <Link to="/login" className="btn btn--primary btn--block">Back to sign in</Link>
        </div>
      ) : (
        <form onSubmit={submit} className="stack">
          <label className="field">
            <span>Email</span>
            <input className="input" type="email" autoComplete="email" required maxLength={254} autoFocus
              value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>
          {error && <p className="form-error" role="alert">{error}</p>}
          <button className="btn btn--primary btn--block" disabled={busy}>{busy ? 'Sending…' : 'Email me a reset link'}</button>
          <p className="hint center">Remembered it? <Link to="/login">Sign in</Link></p>
        </form>
      )}
    </AuthShell>
  );
}

/** Step 2: the link from the email lands here with its token. */
export function ResetPassword() {
  const [params] = useSearchParams();
  const token = params.get('token') ?? '';
  const { resetPassword } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const passed = RULES.map((r) => r.test(password));

  if (!token) {
    return (
      <AuthShell title="This link isn't complete" subtitle="Open the link from the email again, or ask for a new one.">
        <Link to="/forgot-password" className="btn btn--primary btn--block">Send me a new link</Link>
      </AuthShell>
    );
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const user = await resetPassword(token, password);
      toast(`Password changed. Welcome back, ${user.name.split(' ')[0]}`, 'success');
      navigate(user.role === 'admin' ? '/admin' : '/', { replace: true });
    } catch (err) {
      setError(err instanceof ApiError && err.fieldError('password') ? err.fieldError('password')! : err instanceof Error ? err.message : 'Could not reset the password');
      setBusy(false);
    }
  };

  return (
    <AuthShell title="Choose a new password" subtitle="You'll be signed in straight away, and signed out on every other device.">
      <form onSubmit={submit} className="stack">
        <label className="field">
          <span>New password</span>
          <PasswordInput autoComplete="new-password" required maxLength={128} autoFocus value={password} onChange={(e) => setPassword(e.target.value)} />
          <ul className="rules" aria-label="Password requirements">
            {RULES.map((r, i) => (
              <li key={r.label} className={passed[i] ? 'is-met' : ''}>
                <span aria-hidden="true">{passed[i] ? '✓' : '○'}</span> {r.label}
              </li>
            ))}
          </ul>
        </label>
        {error && (
          <p className="form-error" role="alert">
            {error} {error.includes('expired') && <Link to="/forgot-password">Get a new link</Link>}
          </p>
        )}
        <button className="btn btn--primary btn--block" disabled={busy || !passed.every(Boolean)}>{busy ? 'Saving…' : 'Save and sign in'}</button>
      </form>
    </AuthShell>
  );
}
