import { useState, type FormEvent } from 'react';
import { ApiError, api } from '../api';
import { useToast } from '../context/ToastContext';
import { formatDate, formatPrice } from '../format';
import type { Order, UpiPayment } from '../types';
import { useApi } from '../useApi';

/** "Cash on delivery", "UPI · paid on 6 Oct" and so on. */
export function paymentLabel(order: Pick<Order, 'paymentMethod' | 'payment'>): string {
  if (order.paymentMethod === 'cod') return order.payment.paidAt ? 'Cash on delivery · paid' : 'Cash on delivery';
  return order.payment.paidAt ? `UPI · paid ${formatDate(order.payment.paidAt)}` : 'UPI · awaiting payment';
}

/**
 * Paying a UPI order: on a phone, one tap opens GPay, PhonePe or Paytm with the amount filled in;
 * on a computer, scan the QR code. The customer then gives the UPI reference so the shop can match it.
 */
export function UpiPayPanel({ order, onChange }: { order: Order; onChange: () => void }) {
  const { data, error } = useApi<UpiPayment>(`/orders/${order.id}/upi`);
  const toast = useToast();
  const [reference, setReference] = useState(order.payment.reference ?? '');
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const copy = async (text: string, what: string) => {
    try {
      await navigator.clipboard.writeText(text);
      toast(`${what} copied`, 'success');
    } catch {
      toast('Could not copy. Select it and copy instead.', 'error');
    }
  };

  const report = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setFormError(null);
    try {
      await api.post(`/orders/${order.id}/payment`, { reference: reference.replace(/\s/g, '') });
      toast('Thank you! We will confirm your payment shortly.', 'success');
      onChange();
    } catch (err) {
      setFormError(err instanceof ApiError && err.fieldError('reference')
        ? 'Enter the UPI reference (UTR) from your payment app: 12 digits, sometimes letters too.'
        : err instanceof Error ? err.message : 'Could not save the reference');
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="panel pay-panel" aria-labelledby="pay-title">
      <p className="eyebrow">One more step</p>
      <h3 id="pay-title">Pay {formatPrice(order.totalPaise)} by UPI</h3>
      <p className="hint">We start making your order as soon as the payment arrives.</p>
      {error && <p className="form-error">{error.message}</p>}
      {data && (
        <div className="pay-panel__grid">
          <div className="pay-panel__how">
            <a className="btn btn--primary pay-panel__app" href={data.link}>Pay {formatPrice(data.amountPaise)} with a UPI app</a>
            <p className="pay-panel__or">You can also pay to this UPI ID from any app:</p>
            <p className="pay-panel__id">
              <strong>{data.upiId}</strong>
              <button type="button" className="link-btn" onClick={() => copy(data.upiId, 'UPI ID')}>Copy</button>
            </p>
            <dl className="pay-panel__facts">
              <dt>Name</dt><dd>{data.payeeName}</dd>
              <dt>Amount</dt><dd>{formatPrice(data.amountPaise)}</dd>
              <dt>Note</dt><dd>Order {order.id}</dd>
            </dl>
          </div>
          <figure className="pay-panel__qr">
            <img src={data.qr} alt={`UPI QR code to pay ${formatPrice(data.amountPaise)} to ${data.payeeName}`} width={180} height={180} />
            <figcaption>Scan with any UPI app</figcaption>
          </figure>
        </div>
      )}
      <form className="pay-panel__report" onSubmit={report}>
        <label className="field">
          <span>Paid? Add the UPI reference (UTR) so we can confirm it quickly</span>
          <div className="coupon__row">
            <input className={`input ${formError ? 'input--error' : ''}`} value={reference} inputMode="numeric" maxLength={30}
              placeholder="12-digit reference" onChange={(e) => setReference(e.target.value)} />
            <button className="btn btn--ghost btn--small" disabled={busy || reference.replace(/\s/g, '').length < 6}>
              {order.payment.reference ? 'Update' : "I've paid"}
            </button>
          </div>
          {formError && <small className="field__error">{formError}</small>}
        </label>
        {order.payment.reference && (
          <p className="notice">Thank you! You told us the reference <strong>{order.payment.reference}</strong>. We'll confirm the payment shortly.</p>
        )}
      </form>
    </section>
  );
}
