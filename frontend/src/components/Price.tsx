import { formatPrice } from '../format';

/**
 * Selling price, with the MRP struck through and "20% off" when the product is discounted.
 * `extrasPaise` (candle options) is added to both, so the comparison stays like for like.
 */
export function Price({ pricePaise, compareAtPaise, discountPercent, extrasPaise = 0, from = false, className = '' }: {
  pricePaise: number;
  compareAtPaise: number | null;
  discountPercent: number;
  extrasPaise?: number;
  from?: boolean;
  className?: string;
}) {
  const discounted = discountPercent > 0 && compareAtPaise !== null && compareAtPaise > pricePaise;
  return (
    <span className={`price ${className}`}>
      {from && <small>from </small>}
      <span className="price__now">{formatPrice(pricePaise + extrasPaise)}</span>
      {discounted && (
        <>
          <s className="price__mrp" aria-label={`MRP ${formatPrice(compareAtPaise + extrasPaise)}`}>{formatPrice(compareAtPaise + extrasPaise)}</s>
          <span className="price__off">{discountPercent}% off</span>
        </>
      )}
    </span>
  );
}
