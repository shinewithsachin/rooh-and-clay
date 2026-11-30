import { useCallback, useEffect, useRef, useState, type ChangeEvent, type FormEvent, type InputHTMLAttributes, type ReactNode } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api, ApiError } from '../api';
import { useAuth } from '../context/AuthContext';
import { BagNotices } from '../components/BagLine';
import { UnboxingNote } from '../components/Care';
import { useCart } from '../context/CartContext';
import { useToast } from '../context/ToastContext';
import { STATES } from '../india';
import { formatPrice } from '../format';
import { savedCoupon, shippingFor, useStore } from '../store';
import type { CouponCheck, Offer, Order, PaymentMethod } from '../types';
import { invalidateApiCache, useApi } from '../useApi';
import { usePincode, type PinLookup } from '../usePincode';
import { MobileActionBar, OrderSummary } from './Bag';

/** A UUID; crypto.randomUUID needs a secure context, so fall back to getRandomValues (e.g. on a LAN IP). */
function newCheckoutToken(): string {
  if (typeof crypto.randomUUID === 'function') return crypto.randomUUID();
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6]! & 0x0f) | 0x40;
  b[8] = (b[8]! & 0x3f) | 0x80;
  const h = [...b].map((x) => x.toString(16).padStart(2, '0')).join('');
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}

function PinStatus({ lookup }: { lookup: PinLookup }) {
  switch (lookup.status) {
    case 'loading':
      return <small className="pin-status">Looking up your PIN code…</small>;
    case 'found':
      return (
        <small className="pin-status pin-status--ok">
          ✓ Delivering to {lookup.info.city}, {lookup.info.state}
        </small>
      );
    case 'unknown':
      return (
        <small className="pin-status pin-status--warn">
          We couldn't find this PIN code. Please check it, or fill in your city and state below.
        </small>
      );
    default:
      return null;
  }
}

const PAYMENT_OPTIONS: Record<PaymentMethod, { title: string; text: string }> = {
  upi: { title: 'UPI · Google Pay, PhonePe, Paytm', text: 'Pay right after placing your order: tap to open your UPI app, or scan a QR code.' },
  cod: { title: 'Cash on delivery', text: 'Pay in cash when your parcel arrives.' },
};

/** Coupon code box, with the shop's current offers one tap away. */
function CouponBox({ applied, error, busy, offers, onApply, onRemove }: {
  applied: CouponCheck | null;
  error: string | null;
  busy: boolean;
  offers: Offer[];
  onApply: (code: string) => void;
  onRemove: () => void;
}) {
  const [code, setCode] = useState('');
  if (applied) {
    return (
      <div className="coupon coupon--applied">
        <div>
          <strong>{applied.coupon.code}</strong> applied
          <small>You save {formatPrice(applied.discountPaise)} · {applied.coupon.description}</small>
        </div>
        <button type="button" className="link-btn" onClick={onRemove}>Remove</button>
      </div>
    );
  }
  const others = offers.slice(0, 3);
  return (
    <div className="coupon">
      <label className="field">
        <span>Coupon code</span>
        <div className="coupon__row">
          <input className={`input ${error ? 'input--error' : ''}`} value={code} maxLength={24} autoCapitalize="characters"
            placeholder="e.g. WELCOME10" onChange={(e) => setCode(e.target.value.toUpperCase().replace(/\s/g, ''))}
            onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); if (code) onApply(code); } }} />
          <button type="button" className="btn btn--ghost btn--small" disabled={busy || !code} onClick={() => onApply(code)}>
            {busy ? 'Checking…' : 'Apply'}
          </button>
        </div>
        {error && <small className="field__error" role="alert">{error}</small>}
      </label>
      {others.length > 0 && (
        <ul className="offers">
          {others.map((o) => (
            <li key={o.code}>
              <span>
                <strong>{o.code}</strong> · {o.description}
                {o.conditions && <small>{o.conditions}</small>}
              </span>
              <button type="button" className="link-btn" disabled={busy} onClick={() => onApply(o.code)}>Apply</button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function Checkout() {
  const { user } = useAuth();
  const { items, subtotal, mrpSavings, clear, blocked, refresh } = useCart();
  const store = useStore();
  const offers = useApi<{ offers: Offer[] }>('/offers').data?.offers ?? [];
  const methods = store?.paymentMethods ?? ['cod'];
  const [chosenMethod, setChosenMethod] = useState<PaymentMethod | null>(null);
  const paymentMethod: PaymentMethod = chosenMethod && methods.includes(chosenMethod) ? chosenMethod : methods[0]!;
  const [coupon, setCoupon] = useState<CouponCheck | null>(null);
  const [couponError, setCouponError] = useState<string | null>(null);
  const [checkingCoupon, setCheckingCoupon] = useState(false);
  const navigate = useNavigate();
  const toast = useToast();
  const [form, setForm] = useState({ name: user?.name || '', phone: '', line1: '', line2: '', city: '', state: '', pincode: '', notes: '' });
  const [error, setError] = useState<Error | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const touched = useRef(false);
  // One id per checkout visit: if "Place order" is sent twice (double tap, flaky network),
  // the server returns the order it already placed instead of creating a duplicate.
  const checkoutToken = useRef(newCheckoutToken());
  const autoCity = useRef<string | null>(null);
  const pastOrders = useApi<{ orders: Order[] }>('/orders');
  const pin = usePincode(form.pincode);

  // Returning customers: start from the address on their latest order (until they start typing).
  useEffect(() => {
    const last = pastOrders.data?.orders[0]?.shipping;
    if (!last || touched.current) return;
    setForm((f) => ({ ...f, ...last, line2: last.line2 ?? '' }));
  }, [pastOrders.data]);

  // A recognised PIN fills in state and city. City is only overwritten if it is empty or was
  // filled in by us, so we never clobber something the shopper typed themselves.
  useEffect(() => {
    if (pin.status !== 'found') return;
    const { info } = pin;
    setForm((f) => {
      const cityIsOurs = !f.city.trim() || f.city === autoCity.current;
      return {
        ...f,
        state: info.states.includes(f.state) ? f.state : info.state,
        city: cityIsOurs ? info.city : f.city,
      };
    });
    autoCity.current = info.city;
  }, [pin]);

  // Stock can change while someone shops: re-check it as checkout opens.
  useEffect(() => {
    void refresh();
  }, [refresh]);

  const bagLines = useCallback(
    () =>
      items.filter((i) => !i.unavailable).map((i) => ({
        productId: i.productId,
        quantity: i.quantity,
        ...(i.customization && { customization: i.customization }),
      })),
    [items],
  );

  const applyCoupon = useCallback(
    async (code: string, quiet = false) => {
      setCheckingCoupon(true);
      setCouponError(null);
      try {
        const result = await api.post<CouponCheck>('/coupons/check', { code, items: bagLines() });
        setCoupon(result);
        savedCoupon.set(result.coupon.code);
      } catch (err) {
        setCoupon(null);
        if (!quiet) setCouponError(err instanceof Error ? err.message : 'Could not check this code');
        else savedCoupon.set('');
      } finally {
        setCheckingCoupon(false);
      }
    },
    [bagLines],
  );

  // A code saved from the welcome pop-up is applied automatically; any applied code is
  // re-checked when the bag changes (a minimum order or a cap may no longer fit).
  const appliedCode = coupon?.coupon.code;
  useEffect(() => {
    const code = appliedCode ?? savedCoupon.get();
    if (code && items.length > 0) void applyCoupon(code, !appliedCode);
  }, [subtotal]); // only when the bag's value changes, not on every render of applyCoupon

  const removeCoupon = () => {
    setCoupon(null);
    setCouponError(null);
    savedCoupon.set('');
  };

  // After a failed submit, bring the first problem into view (important on phones).
  useEffect(() => {
    if (!error) return;
    document.querySelector('.input--error, .form-error')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }, [error]);

  if (items.length === 0) {
    return (
      <div className="container empty empty--page">
        <h1>Nothing to check out yet</h1>
        <Link to="/shop" className="btn btn--primary">Explore the collections</Link>
      </div>
    );
  }

  type Field = keyof typeof form;
  const set = (k: Field) => (e: ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => {
    touched.current = true;
    const value = k === 'pincode' || k === 'phone' ? e.target.value.replace(/\D/g, '') : e.target.value;
    setForm((f) => ({ ...f, [k]: value }));
  };
  const fieldError = (k: string) => (error instanceof ApiError ? error.fieldError(k) : undefined);
  const stateHint =
    pin.status === 'found' && form.state && !pin.info.states.includes(form.state)
      ? `PIN code ${pin.info.pincode} is in ${pin.info.state}.`
      : undefined;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    if (blocked) {
      setError(new Error('Please remove sold-out items from your bag to place the order.'));
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const { notes, ...shipping } = form;
      const { order } = await api.post<{ order: Order }>('/orders', {
        items: items.filter((i) => !i.unavailable).map((i) => ({
          productId: i.productId,
          quantity: i.quantity,
          ...(i.customization && { customization: i.customization }),
        })),
        shipping,
        paymentMethod,
        couponCode: coupon?.coupon.code ?? '',
        checkoutToken: checkoutToken.current,
        notes,
      });
      clear();
      savedCoupon.set('');
      invalidateApiCache('/products');
      invalidateApiCache('/orders');
      toast('Order placed. Thank you!', 'success');
      navigate(`/account/orders/${order.id}?placed=1`, { replace: true });
    } catch (err) {
      // Someone else bought the last pieces a moment ago: refresh the bag so it shows what's left.
      if (err instanceof ApiError && err.status === 409) void refresh(true);
      // The coupon stopped working (used up, expired) between applying it and placing the order.
      if (err instanceof ApiError && err.fieldError('couponCode')) {
        setCoupon(null);
        setCouponError(err.fieldError('couponCode') ?? null);
      }
      setError(err instanceof Error ? err : new Error('Could not place the order'));
      setSubmitting(false);
    }
  };

  const field = (k: Field, label: string, props: InputHTMLAttributes<HTMLInputElement> = {}, below?: ReactNode) => (
    <label className="field">
      <span>{label}</span>
      <input className={`input ${fieldError(k) ? 'input--error' : ''}`} value={form[k]} onChange={set(k)} {...props} />
      {fieldError(k) ? <small className="field__error">{fieldError(k)}</small> : below}
    </label>
  );

  const localities = pin.status === 'found' ? pin.info.localities : [];

  return (
    <div className="container page page--with-bar">
      <h1>Checkout</h1>
      <BagNotices />
      <form id="checkout-form" className="two-col" onSubmit={submit} noValidate>
        <div className="panel">
          <h2>Delivery address</h2>
          <div className="form-grid">
            {field('name', 'Full name', { autoComplete: 'name', required: true, maxLength: 80 })}
            {field('phone', 'Mobile number', { autoComplete: 'tel-national', inputMode: 'numeric', required: true, maxLength: 10, placeholder: '10-digit mobile' })}
            {field(
              'pincode',
              'PIN code',
              { autoComplete: 'postal-code', inputMode: 'numeric', required: true, maxLength: 6, placeholder: '6-digit PIN' },
              <PinStatus lookup={pin} />,
            )}
            {field('line2', 'Area or landmark (optional)', {
              autoComplete: 'address-line2',
              maxLength: 120,
              list: localities.length ? 'pin-areas' : undefined,
              placeholder: localities[0] ? `e.g. ${localities[0]}` : undefined,
            })}
            <datalist id="pin-areas">
              {localities.map((l) => <option key={l} value={l} />)}
            </datalist>
            <div className="span-2">{field('line1', 'House no., building, street', { autoComplete: 'address-line1', required: true, maxLength: 120 })}</div>
            {field('city', 'City', { autoComplete: 'address-level2', required: true, maxLength: 60 })}
            <label className="field">
              <span>State</span>
              <select className={`input ${fieldError('state') || stateHint ? 'input--error' : ''}`} value={form.state} onChange={set('state')} required>
                <option value="">Select state</option>
                {STATES.map((s) => <option key={s}>{s}</option>)}
              </select>
              {fieldError('state') ? <small className="field__error">{fieldError('state')}</small> : stateHint && <small className="field__error">{stateHint}</small>}
            </label>
            <div className="span-2">
              <label className="field">
                <span>Order notes (optional)</span>
                <textarea className="input" rows={3} maxLength={300} value={form.notes} onChange={set('notes')} placeholder="Delivery instructions or a gift message" />
              </label>
            </div>
          </div>

          <h2>Payment</h2>
          <div className="pay-options" role="radiogroup" aria-label="How would you like to pay?">
            {methods.map((m) => (
              <label key={m} className={`choice choice--row ${paymentMethod === m ? 'is-active' : ''}`}>
                <input type="radio" name="payment" value={m} checked={paymentMethod === m} onChange={() => setChosenMethod(m)} />
                <span>
                  <strong>{PAYMENT_OPTIONS[m].title}</strong>
                  <small>{PAYMENT_OPTIONS[m].text}</small>
                </span>
              </label>
            ))}
          </div>
          {fieldError('paymentMethod') && <p className="form-error">{fieldError('paymentMethod')}</p>}
        </div>

        {/* Summary and button stick together, so "Place order" never scrolls out of view. */}
        <aside className="checkout-aside">
          <CouponBox applied={coupon} error={couponError} busy={checkingCoupon} offers={offers}
            onApply={(code) => void applyCoupon(code)} onRemove={removeCoupon} />
          <OrderSummary items={items.filter((i) => !i.unavailable)} subtotal={subtotal} mrpSavings={mrpSavings}
            discount={coupon?.discountPaise ?? 0} couponCode={coupon?.coupon.code} />
          {error && !(error instanceof ApiError && error.fieldError('couponCode')) && <p className="form-error" role="alert">{error.message}</p>}
          <button className="btn btn--primary btn--block" disabled={submitting || blocked || checkingCoupon}>
            {submitting ? 'Placing order…' : paymentMethod === 'upi' ? 'Place order and pay by UPI' : 'Place order'}
          </button>
          <p className="hint center">
            Signed in as {user?.email}. By placing your order you agree to our{' '}
            <Link to="/refund-policy">returns policy</Link> and <Link to="/privacy-policy">privacy policy</Link>.
          </p>
          <UnboxingNote compact />
        </aside>
      </form>
      <MobileActionBar
        total={subtotal + shippingFor(store, subtotal) - (coupon?.discountPaise ?? 0)}
        label={submitting ? 'Placing…' : paymentMethod === 'upi' ? 'Place & pay' : 'Place order'}
        disabled={submitting || blocked || checkingCoupon}
        form="checkout-form"
      />
    </div>
  );
}
