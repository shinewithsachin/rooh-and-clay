import { useState, type FormEvent } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { ApiError, api } from '../../api';
import { InvoiceButton, OrderTimeline, ShipmentInfo } from '../../components/OrderBits';
import { paymentLabel } from '../../components/Payment';
import { Photo } from '../../components/ProductCard';
import ProductArt from '../../components/ProductArt';
import { PageLoader } from '../../components/RequireAuth';
import { useToast } from '../../context/ToastContext';
import { STATUS_LABEL, formatDate, formatDateTime, formatPrice } from '../../format';
import type { AdminOrderDetail, OrderStatus } from '../../types';
import { invalidateApiCache, useApi } from '../../useApi';

const ACTION_LABEL: Partial<Record<OrderStatus, string>> = {
  confirmed: 'Mark confirmed',
  shipped: 'Mark shipped',
  delivered: 'Mark delivered',
  cancelled: 'Cancel order',
};

const COURIERS = [
  'India Post (Speed Post)', 'Delhivery', 'DTDC', 'Blue Dart', 'Ekart', 'Xpressbees', 'Shadowfax', 'Shiprocket',
  'Self delivery',
];

interface ShipmentForm {
  courier: string;
  trackingNumber: string;
  trackingUrl: string;
}

/** Courier + tracking details, asked for when an order is marked shipped (or when fixing them). */
function ShipForm({ initial, submitLabel, onSubmit, onCancel }: {
  initial: ShipmentForm;
  submitLabel: string;
  onSubmit: (value: ShipmentForm) => Promise<void>;
  onCancel: () => void;
}) {
  const [f, setF] = useState<ShipmentForm>(initial);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const fe = (k: string) => error?.fieldError(k);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await onSubmit({ courier: f.courier.trim(), trackingNumber: f.trackingNumber.trim(), trackingUrl: f.trackingUrl.trim() });
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, null));
      setBusy(false);
    }
  };

  return (
    <form className="panel ship-form" onSubmit={submit} noValidate>
      <h3>Shipping details</h3>
      <p className="hint">The customer sees these on their order page, so they can track the parcel.</p>
      <div className="form-grid">
        <label className="field">
          <span>Courier</span>
          <input className={`input ${fe('courier') ? 'input--error' : ''}`} list="couriers" value={f.courier} maxLength={60}
            placeholder="e.g. Delhivery" autoFocus onChange={(e) => setF({ ...f, courier: e.target.value })} />
          <datalist id="couriers">{COURIERS.map((c) => <option key={c} value={c} />)}</datalist>
          {fe('courier') && <small className="field__error">{fe('courier')}</small>}
        </label>
        <label className="field">
          <span>Tracking / AWB number</span>
          <input className={`input ${fe('trackingNumber') ? 'input--error' : ''}`} value={f.trackingNumber} maxLength={40}
            placeholder="Optional for self delivery" onChange={(e) => setF({ ...f, trackingNumber: e.target.value })} />
          {fe('trackingNumber') && <small className="field__error">{fe('trackingNumber')}</small>}
        </label>
        <label className="field span-2">
          <span>Tracking link (optional)</span>
          <input className={`input ${fe('trackingUrl') ? 'input--error' : ''}`} value={f.trackingUrl} maxLength={500}
            placeholder="https://… from the courier's website" onChange={(e) => setF({ ...f, trackingUrl: e.target.value })} />
          {fe('trackingUrl') && <small className="field__error">{fe('trackingUrl')}</small>}
        </label>
      </div>
      {error && !error.fields.length && <p className="form-error">{error.message}</p>}
      <div className="row-end">
        <button type="button" className="btn btn--ghost" onClick={onCancel}>Cancel</button>
        <button className="btn btn--primary" disabled={busy || f.courier.trim().length < 2}>{busy ? 'Saving…' : submitLabel}</button>
      </div>
    </form>
  );
}

export default function AdminOrder() {
  const { id } = useParams();
  const { data, error, loading, reload } = useApi<AdminOrderDetail>(`/admin/orders/${id}`);
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [params, setParams] = useSearchParams();
  // ?ship=1 (from "Mark shipped" in the orders list) opens the shipping form straight away.
  const [shipForm, setShipForm] = useState<'new' | 'edit' | null>(params.get('ship') ? 'new' : null);

  if (loading && !data) return <PageLoader />;
  if (error || !data) {
    return (
      <div className="container empty empty--page">
        <p>{error?.message ?? 'Order not found'}</p>
        <Link to="/admin?tab=orders">← All orders</Link>
      </div>
    );
  }

  const { order, customer, products, invoiceMissing } = data;
  const s = order.shipping;
  const addressText = [s.name, s.line1, s.line2, `${s.city}, ${s.state} ${s.pincode}`, `Phone: ${s.phone}`].filter(Boolean).join('\n');

  const move = async (next: OrderStatus) => {
    if (next === 'shipped') {
      setShipForm('new');
      return;
    }
    if (next === 'cancelled' && !window.confirm(`Cancel ${order.id}? Stock will be returned to the shop.`)) return;
    setBusy(true);
    try {
      await api.patch(`/admin/orders/${order.id}`, { status: next });
      invalidateApiCache('/admin');
      toast(`${order.id} marked ${STATUS_LABEL[next].toLowerCase()}`, 'success');
      reload();
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Could not update the order', 'error');
    } finally {
      setBusy(false);
    }
  };

  const awaitingUpi = order.paymentMethod === 'upi' && !order.payment.paidAt && order.status !== 'cancelled';

  const markPaid = async () => {
    if (!window.confirm(`Have you checked that ${formatPrice(order.totalPaise)} for ${order.id} arrived in your UPI or bank app?`)) return;
    setBusy(true);
    try {
      await api.post(`/admin/orders/${order.id}/paid`);
      invalidateApiCache('/admin');
      toast('Payment recorded', 'success');
      reload();
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Could not record the payment', 'error');
    } finally {
      setBusy(false);
    }
  };

  const closeShipForm = () => {
    setShipForm(null);
    if (params.get('ship')) setParams({}, { replace: true });
  };

  const saveShipment = async (shipment: ShipmentForm) => {
    if (shipForm === 'edit') {
      await api.put(`/admin/orders/${order.id}/shipment`, shipment);
      toast('Tracking details updated', 'success');
    } else {
      await api.patch(`/admin/orders/${order.id}`, { status: 'shipped', shipment });
      toast(`${order.id} marked shipped`, 'success');
    }
    invalidateApiCache('/admin');
    closeShipForm();
    reload();
  };

  const latestShipment = order.shipments[order.shipments.length - 1];

  const copyAddress = async () => {
    try {
      await navigator.clipboard.writeText(addressText);
      toast('Address copied', 'success');
    } catch {
      toast('Could not copy. Select the address and copy it instead.', 'error');
    }
  };

  return (
    <div className="container page admin-order">
      <Link to="/admin?tab=orders" className="link-arrow">← All orders</Link>

      <div className="admin-order__head">
        <div>
          <p className="eyebrow">Order</p>
          <h1>{order.id}</h1>
          <p className="hint">
            Placed {formatDateTime(order.createdAt)}
            {order.invoice && <> · Invoice {order.invoice.number}</>}
          </p>
        </div>
        <div className="admin-order__actions">
          <span className={`status status--${order.status}`}>{STATUS_LABEL[order.status]}</span>
          <InvoiceButton order={order} className="btn--primary" />
          {order.next.map((n) => (
            <button key={n} className={`btn ${n === 'cancelled' ? 'btn--ghost' : ''}`} disabled={busy} onClick={() => move(n)}>
              {ACTION_LABEL[n] ?? STATUS_LABEL[n]}
            </button>
          ))}
        </div>
      </div>

      {invoiceMissing.length > 0 && (
        <p className="notice">
          Invoices don't show your {invoiceMissing.join(', ')} yet. <Link to="/admin?tab=settings">Add them in Settings</Link> so
          they print on every invoice.
        </p>
      )}

      <OrderTimeline order={order} viewer="admin" />

      {shipForm && (shipForm === 'edit' || order.next.includes('shipped')) && (
        <ShipForm
          initial={shipForm === 'edit' && latestShipment
            ? { courier: latestShipment.courier, trackingNumber: latestShipment.trackingNumber, trackingUrl: latestShipment.trackingUrl ?? '' }
            : { courier: '', trackingNumber: '', trackingUrl: '' }}
          submitLabel={shipForm === 'edit' ? 'Save tracking details' : 'Mark shipped'}
          onSubmit={saveShipment}
          onCancel={closeShipForm}
        />
      )}

      <div className="two-col">
        <div className="stack-lg">
          <section className="panel">
            <h3>Items to prepare</h3>
            <ul className="prep-list">
              {order.items.map((item, k) => {
                const p = products[String(item.productId)];
                const c = item.customization;
                return (
                  <li key={k} className="prep">
                    <div className="prep__thumb">
                      {p?.imageUrl ? <Photo src={p.imageUrl} alt="" size="thumb" />
                        : p ? <ProductArt art={p.art} palette={p.palette} seed={p.slug} wax={undefined} />
                        : null}
                    </div>
                    <div className="prep__body">
                      <div className="row-between">
                        <strong>
                          {p ? <Link to={`/product/${p.slug}`}>{item.name}</Link> : item.name}
                        </strong>
                        <strong>{formatPrice(item.unitPricePaise * item.quantity)}</strong>
                      </div>
                      <p className="hint">
                        Qty <strong className="prep__qty">{item.quantity}</strong> × {formatPrice(item.unitPricePaise)}
                        {p && <> · {p.stock} left in stock</>}
                      </p>
                      {c && (
                        <dl className="prep__custom">
                          <dt>Size</dt><dd>{c.size}</dd>
                          <dt>Scent</dt><dd>{c.scent}</dd>
                          <dt>Wax colour</dt><dd>{c.waxColour}</dd>
                          <dt>Label</dt><dd>{c.label ? <span className="prep__label">“{c.label}”</span> : 'No label'}</dd>
                          <dt>Gift wrap</dt><dd>{c.giftWrap ? 'Yes, with a note card' : 'No'}</dd>
                        </dl>
                      )}
                    </div>
                  </li>
                );
              })}
            </ul>
            <div className="row-between"><span>Subtotal</span><span>{formatPrice(order.subtotalPaise)}</span></div>
            {order.discountPaise > 0 && (
              <div className="row-between summary__discount"><span>Coupon {order.couponCode}</span><span>−{formatPrice(order.discountPaise)}</span></div>
            )}
            <div className="row-between"><span>Shipping</span><span>{order.shippingPaise ? formatPrice(order.shippingPaise) : 'Free'}</span></div>
            <div className="row-between summary__total"><span>Total</span><span>{formatPrice(order.totalPaise)}</span></div>
            {order.status !== 'cancelled' && order.paymentMethod === 'cod' && !order.payment.paidAt && (
              <p className="collect">Collect <strong>{formatPrice(order.totalPaise)}</strong> in cash on delivery</p>
            )}
          </section>

          {order.notes && (
            <section className="panel panel--note">
              <h3>Note from the customer</h3>
              <p>{order.notes}</p>
            </section>
          )}
        </div>

        <aside className="stack-lg">
          <section className={`panel ${awaitingUpi ? 'panel--attention' : ''}`}>
            <h3>Payment</h3>
            <p><strong>{paymentLabel(order)}</strong></p>
            {order.paymentMethod === 'upi' && !order.payment.paidAt && order.status !== 'cancelled' && (
              <>
                <p className="hint">
                  {order.payment.reference
                    ? <>The customer says they paid. UPI reference: <strong>{order.payment.reference}</strong>.</>
                    : <>The customer hasn't confirmed paying yet.</>}
                  {' '}Check {formatPrice(order.totalPaise)} arrived in your UPI or bank app before confirming the order.
                </p>
                <button className="btn btn--primary btn--block" disabled={busy} onClick={markPaid}>Mark payment received</button>
              </>
            )}
            {order.payment.reference && order.payment.paidAt && <p className="hint">UPI reference: {order.payment.reference}</p>}
          </section>

          <section className="panel">
            <h3>Customer</h3>
            <p><strong>{customer.name}</strong></p>
            {customer.email && <p><a href={`mailto:${customer.email}`}>{customer.email}</a></p>}
            <p><a href={`tel:+91${s.phone}`}>+91 {s.phone}</a></p>
            <p className="hint">
              {customer.orderCount} {customer.orderCount === 1 ? 'order' : 'orders'} · {formatPrice(customer.totalSpentPaise)} spent
              {customer.joinedAt && <> · customer since {formatDate(customer.joinedAt)}</>}
            </p>
          </section>

          <section className="panel">
            <div className="row-between">
              <h3>Deliver to</h3>
              <button className="btn btn--ghost btn--small" onClick={copyAddress}>Copy address</button>
            </div>
            <address>
              {s.name}<br />
              {s.line1}<br />
              {s.line2 && <>{s.line2}<br /></>}
              {s.city}, {s.state} {s.pincode}<br />
              {s.phone}
            </address>
          </section>

          {order.shipments.length > 0 && (
            <section className="panel">
              <div className="row-between">
                <h3>Shipment</h3>
                {order.status !== 'cancelled' && (
                  <button className="btn btn--ghost btn--small" onClick={() => setShipForm('edit')}>Edit</button>
                )}
              </div>
              <ShipmentInfo shipments={order.shipments} viewer="admin" />
            </section>
          )}

          {order.invoice && (
            <section className="panel">
              <h3>Invoice</h3>
              <p>
                <strong>{order.invoice.number}</strong>
                <br />
                <span className="hint">Issued {formatDate(order.invoice.date)}</span>
              </p>
              <p className="hint">Print it and place it inside the parcel.</p>
              <InvoiceButton order={order} className="btn--ghost btn--block" />
            </section>
          )}
        </aside>
      </div>
    </div>
  );
}
