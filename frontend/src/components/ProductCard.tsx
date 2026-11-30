import { memo } from 'react';
import { Link } from 'react-router-dom';
import { useCart } from '../context/CartContext';
import type { ArtKind, Palette, Product } from '../types';
import { Price } from './Price';
import ProductArt, { type ProductArtProps } from './ProductArt';
import { RatingLine } from './Stars';

const UPLOADED = /^\/uploads\/(products|reviews)\/[0-9a-f]{32}\.webp$/;

/** Uploaded photos have a 640px sibling; let the browser pick it for small slots. */
export function Photo({ src, alt, size = 'card', className = '', eager = false }: {
  src: string;
  alt: string;
  size?: 'card' | 'large' | 'thumb';
  className?: string;
  eager?: boolean;
}) {
  const small = UPLOADED.test(src) ? src.replace(/\.webp$/, '-sm.webp') : null;
  const sizes = { card: '(max-width: 560px) 50vw, 300px', large: '(max-width: 860px) 100vw, 620px', thumb: '120px' }[size];
  return (
    <img
      className={`product-art ${className}`}
      src={size === 'large' || !small ? src : small}
      srcSet={small ? `${small} 640w, ${src} 1600w` : undefined}
      sizes={small ? sizes : undefined}
      alt={alt}
      loading={eager ? 'eager' : 'lazy'}
      decoding="async"
    />
  );
}

type ImageProps = { product: Product; className?: string; size?: 'card' | 'large' | 'thumb'; eager?: boolean } &
  Omit<ProductArtProps, 'art' | 'palette' | 'seed' | 'title' | 'className'>;

export function ProductImage({ product, className = '', size = 'card', eager, ...rest }: ImageProps) {
  if (product.imageUrl) {
    return <Photo src={product.imageUrl} alt={product.name} size={size} className={className} eager={eager} />;
  }
  return <ProductArt art={product.art} palette={product.palette} seed={product.slug} title={product.name} className={className} {...rest} />;
}

/** Small thumbnail used in the bag: the cover photo if there is one, otherwise the illustration. */
export function LineThumb({ item }: {
  item: { name: string; slug: string; art: ArtKind; palette: Palette; imageUrl: string | null; summary: { waxHex?: string; label: string } | null };
}) {
  // A customised candle shows the design the shopper chose rather than the stock photo.
  if (item.imageUrl && !item.summary) return <Photo src={item.imageUrl} alt={item.name} size="thumb" />;
  return <ProductArt art={item.art} palette={item.palette} seed={item.slug} wax={item.summary?.waxHex} label={item.summary?.label} />;
}

function ProductCard({ product }: { product: Product }) {
  const { add } = useCart();

  return (
    <article className="card">
      <Link to={`/product/${product.slug}`} className="card__media">
        <ProductImage product={product} />
        {product.images[1] && <Photo src={product.images[1]} alt="" className="card__alt" />}
        {product.badge && <span className="badge">{product.badge}</span>}
        {!product.inStock && <span className="badge badge--muted">Sold out</span>}
        {product.inStock && product.discountPercent > 0 && <span className="badge badge--sale">{product.discountPercent}% off</span>}
      </Link>
      <div className="card__body">
        {product.category && <p className="eyebrow">{product.category.name}</p>}
        <h3 className="card__title">
          <Link to={`/product/${product.slug}`}>{product.name}</Link>
        </h3>
        <p className="card__short">{product.short}</p>
        {product.rating && <RatingLine average={product.rating.average} count={product.rating.count} />}
        <div className="card__foot">
          <Price pricePaise={product.pricePaise} compareAtPaise={product.compareAtPaise}
            discountPercent={product.discountPercent} from={product.customizable} />
          {product.customizable ? (
            <Link to={`/product/${product.slug}`} className="btn btn--small btn--ghost">Customise</Link>
          ) : (
            <button className="btn btn--small" disabled={!product.inStock} onClick={() => add(product)}>
              {product.inStock ? 'Add' : 'Sold out'}
            </button>
          )}
        </div>
      </div>
    </article>
  );
}

export default memo(ProductCard);

export function CardSkeleton() {
  return (
    <div className="card card--skeleton" aria-hidden="true">
      <div className="card__media shimmer" />
      <div className="card__body">
        <div className="shimmer line-sk" />
        <div className="shimmer line-sk line-sk--short" />
      </div>
    </div>
  );
}
