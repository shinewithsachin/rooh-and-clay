import { useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { api } from '../api';
import { OrderCare, UnboxingNote } from '../components/Care';
import { InvoiceButton, OrderTimeline, ShipmentInfo } from '../components/OrderBits';
import { UpiPayPanel, paymentLabel } from '../components/Payment';
import { PageLoader } from '../components/RequireAuth';
import { Stars } from '../components/Stars';
import { useToast } from '../context/ToastContext';
import { STATUS_LABEL, formatDate, formatPrice } from '../format';
import type { MyReviews, Order } from '../types';
import { invalidateApiCache, useApi } from '../useApi';

export default function OrderDetail() {
  const { id } = useParams();
  const [params] = useSearchParams();
  const { data, loading, error, reload } = useApi<{ order: Order }>(`/orders/${id}`);
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  // Delivered orders invite a review of each piece (or show the one already written).
  const delivered = data?.order.status === 'delivered';
  const mine = useApi<MyReviews>(delivered ? '/reviews/mine' : null).data;

  if (loading && !data) return <PageLoader />;
  if (error || !data) return <div className="container empty empty--page"><p>{error?.message ?? 'Order not found'}</p><Link to="/account">Back to account</Link></div>;
  const order = data.order;
  const awaitingUpi = order.paymentMethod === 'upi' && order.payment.status === 'pending' && order.status !== 'cancelled';

  const cancel = async () => {
    if (!window.confirm('Cancel this order?')) return;
    setBusy(true);
    try {
      await api.post(`/orders/${order.id}/cancel`);
      invalidateApiCache('/orders');
      invalidateApiCache('/products');
      toast('Order cancelled');
      reload();
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Could not cancel', 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="container page">
      {params.get('placed') && (
        <div className="success-banner">
          <h1>Thank you, your order is placed</h1>
          <p>
            {awaitingUpi
              ? <>One more step: pay {formatPrice(order.totalPaise)} by UPI below, and we'll start making your pieces.</>
              : <>We are preparing your pieces by hand. You will pay {formatPrice(order.totalPaise)} on delivery.</>}
          </p>
          <InvoiceButton order={order} className="btn--ghost btn--small success-banner__invoice" />
          <UnboxingNote compact />
        </div>
      )}
      <Link to="/account" className="link-arrow">← All orders</Link>
      <div className="row-between order-head">
        <div>
          <h2>Order {order.id}</h2>
          <p className="hint">
            Placed on {formatDate(order.createdAt)}
            {order.invoice && <> · Invoice {order.invoice.number}</>}
          </p>
        </div>
        <span className={`status status--${order.status}`}>{STATUS_LABEL[order.status]}</span>
      </div>

      {awaitingUpi && <UpiPayPanel order={order} onChange={reload} />}
      <OrderTimeline order={order} viewer="customer" />
      <ShipmentInfo shipments={order.shipments} viewer="customer" />
      <OrderCare order={order} />

      <div className="two-col">
        <div className="panel">
          <h3>Items</h3>
          <ul className="order-items">
            {order.items.map((i, k) => (
              <li key={k} className="row-between">
                <span>
                  {i.name} × {i.quantity}
                  {i.customization && (
                    <small>
                      {[i.customization.size, i.customization.scent, i.customization.waxColour].join(' · ')}
                      {i.customization.label ? ` · “${i.customization.label}”` : ''}
                      {i.customization.giftWrap ? ' · Gift wrapped' : ''}
                    </small>
                  )}
                </span>
                <span>{formatPrice(i.unitPricePaise * i.quantity)}</span>
                {delivered && mine && <ItemReview productId={i.productId} mine={mine} orderId={order.id} />}
              </li>
            ))}
          </ul>
          <div className="row-between"><span>Subtotal</span><span>{formatPrice(order.subtotalPaise)}</span></div>
          {order.discountPaise > 0 && (
            <div className="row-between summary__discount"><span>Coupon {order.couponCode}</span><span>−{formatPrice(order.discountPaise)}</span></div>
          )}
          <div className="row-between"><span>Shipping</span><span>{order.shippingPaise ? formatPrice(order.shippingPaise) : 'Free'}</span></div>
          <div className="row-between summary__total"><span>Total</span><span>{formatPrice(order.totalPaise)}</span></div>
          <p className="hint">Payment: {paymentLabel(order)}</p>
        </div>
        <div className="panel">
          <h3>Delivering to</h3>
          <address>
            {order.shipping.name}<br />
            {order.shipping.line1}<br />
            {order.shipping.line2 && <>{order.shipping.line2}<br /></>}
            {order.shipping.city}, {order.shipping.state} {order.shipping.pincode}<br />
            {order.shipping.phone}
          </address>
          <InvoiceButton order={order} className="btn--block" />
          {order.status === 'placed' && (
            <button className="btn btn--ghost btn--block" onClick={cancel} disabled={busy}>Cancel order</button>
          )}
        </div>
      </div>
    </div>
  );
}

function ItemReview({ productId, mine, orderId }: { productId: number; mine: MyReviews; orderId: string }) {
  const from = { from: `/account/orders/${orderId}` };
  const review = mine.reviews.find((r) => r.product.id === productId);
  if (review) {
    return (
      <span className="item-review">
        <Stars value={review.rating} size="sm" label={`You rated it ${review.rating} out of 5`} />
        <Link to={`/review/${review.product.slug}`} state={from}>Edit your review</Link>
      </span>
    );
  }
  const pending = mine.toReview.find((t) => t.product.id === productId);
  if (!pending) return null; // e.g. a piece no longer sold
  return (
    <span className="item-review">
      <Link to={`/review/${pending.product.slug}`} state={from} className="btn btn--small">Rate &amp; review</Link>
    </span>
  );
}
