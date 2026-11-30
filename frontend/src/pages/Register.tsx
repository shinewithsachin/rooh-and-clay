import { useState, type FormEvent } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { ApiError } from '../api';
import PasswordInput from '../components/PasswordInput';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { AuthShell, BENEFITS, nextPath } from './Login';

const RULES = [
  { label: 'At least 8 characters', test: (pw: string) => pw.length >= 8 },
  { label: 'A letter', test: (pw: string) => /[A-Za-z]/.test(pw) },
  { label: 'A number', test: (pw: string) => /\d/.test(pw) },
] as const;

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

function Benefits() {
  return (
    <div className="benefits">
      <p className="eyebrow eyebrow--light">Why create an account</p>
      <h2>Your handmade home, a step closer</h2>
      <ul>
        {BENEFITS.map(([title, text]) => (
          <li key={title}>
            <span className="benefits__tick" aria-hidden="true">✓</span>
            <span>
              <strong>{title}</strong>
              <small>{text}</small>
            </span>
          </li>
        ))}
      </ul>
      <p className="benefits__foot">Free to join · No spam · Cash on delivery on every order</p>
    </div>
  );
}

export default function Register() {
  const { user, register } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const [form, setForm] = useState({ name: '', email: '', password: '' });
  const [emailTouched, setEmailTouched] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const from = (location.state as { from?: string } | null)?.from;

  if (user) return <Navigate to={nextPath(from, user)} replace />;

  const passed = RULES.map((r) => r.test(form.password));
  const passwordOk = passed.every(Boolean);
  const emailOk = EMAIL.test(form.email.trim());
  const ready = form.name.trim().length >= 2 && emailOk && passwordOk;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!ready) {
      setEmailTouched(true);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const created = await register(form.name.trim(), form.email.trim(), form.password);
      toast(`Welcome to Rooh & Clay, ${created.name.split(' ')[0]}!`, 'success');
      navigate(nextPath(from, created), { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, null));
      setBusy(false);
    }
  };

  const fe = (k: string) => error?.fieldError(k);

  return (
    <AuthShell title="Create your account" subtitle="It takes less than a minute." aside={<Benefits />}>
      <form onSubmit={submit} className="stack" noValidate>
        <label className="field">
          <span>Full name</span>
          <input className="input" autoComplete="name" required maxLength={80} placeholder="e.g. Asha Verma"
            value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          {fe('name') && <small className="field__error">{fe('name')}</small>}
        </label>
        <label className="field">
          <span>Email</span>
          <input
            className={`input ${emailTouched && form.email && !emailOk ? 'input--error' : ''}`}
            type="email" autoComplete="email" required maxLength={254} placeholder="you@example.com"
            value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} onBlur={() => setEmailTouched(true)}
          />
          {emailTouched && form.email && !emailOk && <small className="field__error">That email address looks incomplete</small>}
          {fe('email') && <small className="field__error">{fe('email')}</small>}
        </label>
        <label className="field">
          <span>Password</span>
          <PasswordInput autoComplete="new-password" required maxLength={128}
            value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
          <ul className="rules" aria-label="Password requirements">
            {RULES.map((r, i) => (
              <li key={r.label} className={passed[i] ? 'is-met' : ''}>
                <span aria-hidden="true">{passed[i] ? '✓' : '○'}</span> {r.label}
              </li>
            ))}
          </ul>
          {fe('password') && <small className="field__error">{fe('password')}</small>}
        </label>
        {error && !error.fields.length && <p className="form-error" role="alert">{error.message}</p>}
        <button className="btn btn--primary btn--block" disabled={busy || !ready}>
          {busy ? 'Creating your account…' : 'Create my account'}
        </button>
        <p className="hint center">
          By creating an account you agree to our <Link to="/privacy-policy">privacy policy</Link>.
        </p>
        <p className="hint center">
          Already have an account? <Link to="/login" state={location.state}>Sign in</Link>
        </p>
      </form>
    </AuthShell>
  );
}
