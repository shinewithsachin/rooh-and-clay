import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import ProductArt from '../components/ProductArt';
import { Photo } from '../components/ProductCard';
import { Stars } from '../components/Stars';
import { STATUS_LABEL, formatDate, formatPrice } from '../format';
import type { MyReviews, Order } from '../types';
import { useApi } from '../useApi';

export default function Account() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const { data, loading, error } = useApi<{ orders: Order[] }>('/orders');
  const reviews = useApi<MyReviews>('/reviews/mine').data;
  if (!user) return null;

  return (
    <div className="container page">
      <div className="row-between account__head">
        <div>
          <p className="eyebrow">Your account</p>
          <h1>Namaste, {user.name.split(' ')[0]}</h1>
          <p className="hint">{user.email}</p>
        </div>
        <button className="btn btn--ghost" onClick={() => {
            // Leave the protected page first; otherwise the sign-in guard redirects to /login before we get home.
            navigate('/', { replace: true });
            void logout();
          }}>
          Sign out
        </button>
      </div>

      {reviews && reviews.toReview.length > 0 && (
        <section className="to-review">
          <h2>Waiting for your review</h2>
          <p className="hint">Your words and photos help other shoppers, and help us make each piece better.</p>
          <ul className="to-review__list">
            {reviews.toReview.map((t) => (
              <li key={t.product.id} className="to-review__item">
                <span className="to-review__art">
                  {t.product.imageUrl
                    ? <Photo src={t.product.imageUrl} alt="" size="thumb" />
                    : <ProductArt art={t.product.art} palette={t.product.palette} seed={t.product.slug} />}
                </span>
                <span>
                  <strong>{t.product.name}</strong>
                  <small>Delivered {formatDate(t.deliveredAt)}</small>
                </span>
                <Link to={`/review/${t.product.slug}`} state={{ from: '/account' }} className="btn btn--small">Rate &amp; review</Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      <h2>Your orders</h2>
      {loading && <p className="hint">Loading your orders…</p>}
      {error && <p className="form-error">{error.message}</p>}
      {data?.orders.length === 0 && (
        <div className="empty">
          <p>No orders yet. Your first handmade piece is waiting.</p>
          <Link className="btn btn--primary" to="/shop">Start shopping</Link>
        </div>
      )}
      <ul className="order-list">
        {data?.orders.map((o) => (
          <li key={o.id}>
            <Link to={`/account/orders/${o.id}`} className="order-row">
              <span>
                <strong>{o.id}</strong>
                <small>{formatDate(o.createdAt)} · {o.items.reduce((n, i) => n + i.quantity, 0)} items</small>
              </span>
              <span className={`status status--${o.status}`}>
                {o.paymentMethod === 'upi' && o.payment.status === 'pending' && o.status !== 'cancelled' ? 'Payment pending' : STATUS_LABEL[o.status]}
              </span>
              <span className="order-row__total">{formatPrice(o.totalPaise)}</span>
            </Link>
          </li>
        ))}
      </ul>

      {reviews && reviews.reviews.length > 0 && (
        <section className="my-reviews">
          <h2>Your reviews</h2>
          <ul className="order-list">
            {reviews.reviews.map((r) => (
              <li key={r.id}>
                <Link to={`/review/${r.product.slug}`} state={{ from: '/account' }} className="order-row">
                  <span>
                    <strong>{r.product.name}</strong>
                    <small>{formatDate(r.createdAt)}{r.status === 'hidden' ? ' · not shown on the shop' : ''}</small>
                  </span>
                  <Stars value={r.rating} size="sm" />
                  <span className="order-row__total">Edit</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
