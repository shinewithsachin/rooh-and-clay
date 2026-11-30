import { Link } from 'react-router-dom';
import { MAX_PER_ORDER, useCart, type BagItem } from '../context/CartContext';
import { formatPrice } from '../format';
import { LineThumb } from './ProductCard';

/** One bag row: quantity is capped at what's available, sold-out items are flagged. */
export function BagLine({ item, large = false, onNavigate }: { item: BagItem; large?: boolean; onNavigate?: () => void }) {
  const { items, setQuantity, remove } = useCart();
  const limit = item.maxQuantity ?? MAX_PER_ORDER;
  const totalOfProduct = items.reduce((n, i) => (i.productId === item.productId ? n + i.quantity : n), 0);
  const atLimit = totalOfProduct >= limit;

  return (
    <li className={`line ${large ? 'line--lg' : ''} ${item.unavailable ? 'is-unavailable' : ''}`}>
      <Link to={`/product/${item.slug}`} onClick={onNavigate} className="line__art">
        <LineThumb item={item} />
      </Link>
      <div className="line__body">
        <p className="line__name">{item.name}</p>
        {item.summary && (
          <p className="line__meta">
            {[item.summary.size, item.summary.scent, item.summary.waxColour].join(' · ')}
            {item.summary.label ? ` · “${item.summary.label}”` : ''}
            {item.summary.giftWrap ? ' · Gift wrapped' : ''}
          </p>
        )}
        {large && !item.unavailable && <p className="line__meta">{formatPrice(item.unitPaise)} each</p>}
        {item.unavailable ? (
          <p className="line__warn">Sold out. Please remove it to check out.</p>
        ) : (
          <div className="line__row">
            <div className="qty qty--sm">
              <button onClick={() => setQuantity(item.key, item.quantity - 1)} aria-label="Decrease quantity">−</button>
              <span aria-live="polite">{item.quantity}</span>
              <button onClick={() => setQuantity(item.key, item.quantity + 1)} disabled={atLimit} aria-label="Increase quantity">+</button>
            </div>
            <span className="line__price">{formatPrice(item.unitPaise * item.quantity)}</span>
          </div>
        )}
        {!item.unavailable && atLimit && limit < MAX_PER_ORDER && <p className="line__hint">Only {limit} available</p>}
        <button className="link-btn" onClick={() => remove(item.key)}>Remove</button>
      </div>
    </li>
  );
}

/** What the latest stock check changed in the bag (sold out, fewer left, new price). */
export function BagNotices() {
  const { notices, dismissNotices } = useCart();
  if (notices.length === 0) return null;
  return (
    <div className="bag-notice" role="status">
      <div>
        <strong>We updated your bag</strong>
        <ul>
          {notices.map((n) => <li key={n}>{n}</li>)}
        </ul>
      </div>
      <button className="icon-btn" onClick={dismissNotices} aria-label="Dismiss">✕</button>
    </div>
  );
}
