import { useState } from 'react';
import { api } from '../api';
import { useToast } from '../context/ToastContext';
import { STATUS_LABEL, formatDateTime } from '../format';
import type { Order, OrderStatus, Shipment } from '../types';

const FLOW: OrderStatus[] = ['placed', 'confirmed', 'shipped', 'delivered'];

function DownloadIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
      <path d="M12 4v11m0 0-4-4m4 4 4-4M5 19h14" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

/** Downloads the order's PDF invoice (the server checks the shopper may see it). */
export function InvoiceButton({ order, className = '' }: { order: Pick<Order, 'id' | 'invoice'>; className?: string }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  if (!order.invoice) return null;
  const { number } = order.invoice;

  const download = async () => {
    setBusy(true);
    try {
      await api.download(`/orders/${order.id}/invoice`, `Rooh-and-Clay-Invoice-${number.replaceAll('/', '-')}.pdf`);
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Could not download the invoice', 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <button type="button" className={`btn ${className}`} onClick={download} disabled={busy}>
      <DownloadIcon />
      {busy ? 'Preparing invoice…' : 'Download invoice'}
    </button>
  );
}

/** Progress steps with the date and time each one happened. */
export function OrderTimeline({ order, viewer }: { order: Order; viewer: 'customer' | 'admin' }) {
  const when = (status: OrderStatus) => [...order.events].reverse().find((e) => e.status === status);

  if (order.status === 'cancelled') {
    const event = when('cancelled');
    const who =
      !event || event.by === 'system' ? ''
      : event.by === 'customer' ? (viewer === 'customer' ? ' by you' : ' by the customer')
      : viewer === 'customer' ? ' by Rooh & Clay' : ` by ${event.byName ?? 'an admin'}`;
    return (
      <p className="cancelled-note">
        Cancelled{who}{event ? ` on ${formatDateTime(event.at)}` : ''}. Any stock was returned to the shop.
      </p>
    );
  }

  const step = FLOW.indexOf(order.status);
  return (
    <ol className="timeline">
      {FLOW.map((s, i) => {
        const event = when(s);
        return (
          <li key={s} className={i <= step ? 'is-done' : ''}>
            <span />
            {STATUS_LABEL[s]}
            {event && i <= step && (
              <small>
                {formatDateTime(event.at)}
                {viewer === 'admin' && event.by === 'admin' && event.byName ? ` · ${event.byName}` : ''}
              </small>
            )}
          </li>
        );
      })}
    </ol>
  );
}

/** Courier, tracking number and dates for each parcel sent for an order. */
export function ShipmentInfo({ shipments, viewer }: { shipments: Shipment[]; viewer: 'customer' | 'admin' }) {
  if (shipments.length === 0) return null;
  return (
    <div className="shipments">
      {shipments.map((s, i) => (
        <div key={i} className="shipment">
          <p className="shipment__title">
            <span>
              {viewer === 'customer' ? 'Shipped via ' : ''}
              <strong>{s.courier}</strong>
            </span>
            {s.deliveredAt && <span className="status status--delivered">Delivered</span>}
          </p>
          {s.trackingNumber && (
            <p className="shipment__awb">
              Tracking no. <strong>{s.trackingNumber}</strong>
            </p>
          )}
          <p className="hint">
            Sent {formatDateTime(s.shippedAt)}
            {s.deliveredAt && <> · delivered {formatDateTime(s.deliveredAt)}</>}
          </p>
          {s.trackingUrl && (
            <a className="link-arrow" href={s.trackingUrl} target="_blank" rel="noopener noreferrer">
              Track {viewer === 'customer' ? 'your parcel' : 'parcel'} →
            </a>
          )}
        </div>
      ))}
    </div>
  );
}
