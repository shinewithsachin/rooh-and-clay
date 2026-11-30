import { useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { BagLine, BagNotices } from '../components/BagLine';
import { useCart, type BagItem } from '../context/CartContext';
import { formatPrice } from '../format';
import { shippingFor, useStore } from '../store';

export function OrderSummary({ items, subtotal, discount = 0, couponCode, mrpSavings = 0 }: {
  items: BagItem[];
  subtotal: number;
  /** Coupon savings (checkout only). */
  discount?: number;
  couponCode?: string;
  /** How much below MRP the discounted pieces are. */
  mrpSavings?: number;
}) {
  const store = useStore();
  const shipping = shippingFor(store, subtotal);
  const saved = mrpSavings + discount;
  return (
    <div className="summary">
      <h2>Order summary</h2>
      <ul>
        {items.map((i) => (
          <li key={i.key} className="row-between">
            <span>{i.name} × {i.quantity}</span>
            <span>{formatPrice(i.unitPaise * i.quantity)}</span>
          </li>
        ))}
      </ul>
      <div className="row-between"><span>Subtotal</span><span>{formatPrice(subtotal)}</span></div>
      {discount > 0 && (
        <div className="row-between summary__discount"><span>Coupon {couponCode}</span><span>−{formatPrice(discount)}</span></div>
      )}
      <div className="row-between"><span>Shipping</span><span>{shipping ? formatPrice(shipping) : 'Free'}</span></div>
      <div className="row-between summary__total"><span>Total</span><span>{formatPrice(subtotal + shipping - discount)}</span></div>
      {saved > 0 && <p className="summary__saved">You save {formatPrice(saved)} on this order</p>}
      <p className="hint">Final prices are confirmed when you place the order.</p>
    </div>
  );
}

/** Pinned to the bottom of the screen on phones so the main action is always one tap away. */
export function MobileActionBar({ total, label, onClick, disabled, form }: {
  total: number;
  label: string;
  onClick?: () => void;
  disabled?: boolean;
  form?: string;
}) {
  return (
    <div className="action-bar" role="region" aria-label="Order total">
      <div>
        <small>Total</small>
        <strong>{formatPrice(total)}</strong>
      </div>
      <button className="btn btn--primary" onClick={onClick} disabled={disabled} type={form ? 'submit' : 'button'} form={form}>
        {label}
      </button>
    </div>
  );
}

export default function Bag() {
  const { items, subtotal, mrpSavings, blocked, refresh } = useCart();
  const store = useStore();
  const navigate = useNavigate();

  useEffect(() => {
    void refresh(); // live stock and prices whenever the bag page opens
  }, [refresh]);

  if (items.length === 0) {
    return (
      <div className="container empty empty--page">
        <h1>Your bag is empty</h1>
        <p>Find something made by hand for your home.</p>
        <Link to="/shop" className="btn btn--primary">Explore the collections</Link>
      </div>
    );
  }

  const total = subtotal + shippingFor(store, subtotal);

  return (
    <div className="container page page--with-bar">
      <h1>Your bag</h1>
      <BagNotices />
      <div className="two-col">
        <ul className="bag-list">
          {items.map((i) => <BagLine key={i.key} item={i} large />)}
        </ul>
        <aside className="checkout-aside">
          <OrderSummary items={items.filter((i) => !i.unavailable)} subtotal={subtotal} mrpSavings={mrpSavings} />
          {blocked && <p className="line__warn">Remove sold-out items to check out.</p>}
          <button className="btn btn--primary btn--block" disabled={blocked} onClick={() => navigate('/checkout')}>
            Proceed to checkout
          </button>
          <p className="hint center">Have a coupon code? Add it at checkout.</p>
        </aside>
      </div>
      <MobileActionBar total={total} label="Checkout" disabled={blocked} onClick={() => navigate('/checkout')} />
    </div>
  );
}
