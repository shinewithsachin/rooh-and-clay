import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react';
import { Link, useParams } from 'react-router-dom';
import { Price } from '../components/Price';
import { PageLoader } from '../components/RequireAuth';
import ProductArt from '../components/ProductArt';
import ProductCard, { Photo } from '../components/ProductCard';
import { ProductReviews } from '../components/Reviews';
import { RatingLine } from '../components/Stars';
import { useCart } from '../context/CartContext';
import { formatPrice } from '../format';
import { paymentLine, reportWindow, shippingLine, useStore } from '../store';
import type { CandleOptions, CandleScent, CandleSize, Customization, Product as ProductT, Rating, ReviewSummary, WaxColour } from '../types';
import { useApi } from '../useApi';
import { useJsonLd, usePageMeta } from '../usePageMeta';
import NotFound from './NotFound';

const LABEL_PATTERN = /^[\p{L}\p{N} .,'&!?♥-]*$/u;

interface CustomizerProps {
  options: CandleOptions;
  value: Customization;
  onChange: (next: Customization) => void;
}

function Customizer({ options, value, onChange }: CustomizerProps) {
  const set = <K extends keyof Customization>(key: K, v: Customization[K]) => onChange({ ...value, [key]: v });
  const labelOk = LABEL_PATTERN.test(value.label);

  return (
    <div className="customizer">
      <fieldset>
        <legend><span>01</span> Choose a size</legend>
        <div className="choice-grid choice-grid--3">
          {options.sizes.map((s) => (
            <label key={s.id} className={`choice ${value.size === s.id ? 'is-active' : ''}`}>
              <input type="radio" name="size" value={s.id} checked={value.size === s.id} onChange={() => set('size', s.id)} />
              <strong>{s.name}</strong>
              <small>{s.detail}</small>
              <small className="choice__delta">{s.deltaPaise ? `+ ${formatPrice(s.deltaPaise)}` : 'Included'}</small>
            </label>
          ))}
        </div>
      </fieldset>

      <fieldset>
        <legend><span>02</span> Pick a fragrance</legend>
        <div className="choice-grid choice-grid--2">
          {options.scents.map((s) => (
            <label key={s.id} className={`choice choice--row ${value.scent === s.id ? 'is-active' : ''}`}>
              <input type="radio" name="scent" value={s.id} checked={value.scent === s.id} onChange={() => set('scent', s.id)} />
              <span>
                <strong>{s.name}</strong>
                <small>{s.notes}</small>
              </span>
              {s.deltaPaise > 0 && <small className="choice__delta">+ {formatPrice(s.deltaPaise)}</small>}
            </label>
          ))}
        </div>
      </fieldset>

      <fieldset>
        <legend><span>03</span> Wax colour · <em>{options.waxColours.find((w) => w.id === value.waxColour)?.name}</em></legend>
        <div className="swatches">
          {options.waxColours.map((w) => (
            <label key={w.id} className={`swatch ${value.waxColour === w.id ? 'is-active' : ''}`} title={w.name}>
              <input type="radio" name="wax" value={w.id} checked={value.waxColour === w.id} onChange={() => set('waxColour', w.id)} />
              <span style={{ background: w.hex }} />
              <span className="sr-only">{w.name}</span>
            </label>
          ))}
        </div>
      </fieldset>

      <fieldset>
        <legend><span>04</span> Personal label <em>(optional)</em></legend>
        <input
          className={`input ${labelOk ? '' : 'input--error'}`}
          value={value.label}
          maxLength={options.labelMaxLength}
          placeholder="e.g. Asha ♥ Ravi, or Happy Diwali"
          onChange={(e) => set('label', e.target.value)}
        />
        <div className="hint row-between">
          <span>{labelOk ? 'Hand-lettered on a kraft label' : 'Letters, numbers and simple punctuation only'}</span>
          <span>{value.label.length}/{options.labelMaxLength}</span>
        </div>
        <label className="check">
          <input type="checkbox" checked={value.giftWrap} onChange={(e) => set('giftWrap', e.target.checked)} />
          Add gift wrap and a handwritten note card (+ {formatPrice(options.giftWrapPaise)})
        </label>
      </fieldset>
    </div>
  );
}

interface Pricing {
  unit: number;
  size?: CandleSize;
  scent?: CandleScent;
  wax?: WaxColour;
}

interface Slide {
  key: string;
  label: string;
  node: ReactNode;
  thumb?: ReactNode;
}

function Gallery({ slides, active, onSelect, name, badge }: {
  slides: Slide[];
  active: number;
  onSelect: (i: number) => void;
  name: string;
  badge: string | null;
}) {
  const current = slides[Math.min(active, slides.length - 1)] ?? slides[0];
  return (
    <div className="gallery">
      <div className="pdp__media" aria-live="polite">
        {current?.node}
        {badge && <span className="badge">{badge}</span>}
      </div>
      {slides.length > 1 && (
        <div className="gallery__thumbs" role="tablist" aria-label={`${name} photos`}>
          {slides.map((s, i) => (
            <button key={s.key} type="button" role="tab" aria-selected={i === active} aria-label={s.label}
              className={`gallery__thumb ${i === active ? 'is-active' : ''}`} onClick={() => onSelect(i)}>
              {s.thumb ?? s.node}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export default function Product() {
  const { slug } = useParams();
  const { data, error, loading } = useApi<{ product: ProductT; related: ProductT[] }>(`/products/${slug}`);
  const product = data?.product;
  const options = useApi<CandleOptions>(product?.customizable ? '/candle-options' : null).data;
  const { add, items } = useCart();
  const [qty, setQty] = useState(1);
  const [slide, setSlide] = useState(0);
  useEffect(() => {
    setSlide(0);
  }, [slug]);
  const [custom, setCustom] = useState<Customization>({ size: 'petite', scent: 'mogra', waxColour: 'ivory', label: '', giftWrap: false });
  const store = useStore();
  // The reviews section loads fresh numbers; until then, use the (briefly cached) ones from the product.
  const [liveRating, setLiveRating] = useState<{ slug: string; rating: Rating | null } | null>(null);
  usePageMeta(product?.name ?? null, product ? `${product.short} Handmade in India by Rooh & Clay.` : undefined);
  useJsonLd(product ? productJsonLd(product, liveRating?.slug === product.slug ? liveRating.rating : product.rating) : null);
  const onSummary = useCallback(
    (s: ReviewSummary) => setLiveRating({ slug: slug ?? '', rating: s.average === null ? null : { average: s.average, count: s.count } }),
    [slug],
  );

  const pricing = useMemo<Pricing>(() => {
    const base = product?.pricePaise ?? 0;
    if (!product?.customizable || !options) return { unit: base };
    const size = options.sizes.find((s) => s.id === custom.size);
    const scent = options.scents.find((s) => s.id === custom.scent);
    const wax = options.waxColours.find((w) => w.id === custom.waxColour);
    if (!size || !scent || !wax) return { unit: base };
    const unit = base + size.deltaPaise + scent.deltaPaise + (custom.giftWrap ? options.giftWrapPaise : 0);
    return { unit, size, scent, wax };
  }, [product, options, custom]);

  if (loading && !data) return <PageLoader />;
  if (error?.status === 404) return <NotFound />;
  if (error) return <div className="container empty"><p>{error.message}</p></div>;
  if (!product) return null;

  const labelOk = LABEL_PATTERN.test(custom.label);
  const rating = liveRating?.slug === product.slug ? liveRating.rating : product.rating;
  // How many more of this product can go in the bag (stock and the per-order limit, minus what's already there).
  const already = items.reduce((n, i) => (i.productId === product.id ? n + i.quantity : n), 0);
  const room = Math.max(0, product.maxQuantity - already);
  const quantity = Math.max(1, Math.min(qty, room));
  const canAdd = product.inStock && room > 0 && (!product.customizable || (Boolean(options) && labelOk));

  const addToBag = () => {
    const done = (r: { added: number }) => r.added > 0 && setQty(1);
    if (!product.customizable || !pricing.size || !pricing.scent || !pricing.wax) return done(add(product, { quantity }));
    const customization = { ...custom, label: custom.label.trim() };
    done(add(product, {
      quantity,
      customization,
      unitPaise: pricing.unit,
      summary: {
        size: pricing.size.name,
        scent: pricing.scent.name,
        waxColour: pricing.wax.name,
        waxHex: pricing.wax.hex,
        label: customization.label,
        giftWrap: customization.giftWrap,
      },
    }));
  };

  const stockHint =
    !product.inStock ? null
    : room === 0 ? `All ${product.maxQuantity} available are already in your bag.`
    : product.lowStock ? `Only ${product.maxQuantity} left${already ? `, ${already} already in your bag` : ''}. Each one is handmade.`
    : already && quantity >= room ? `You can add ${room} more (${product.maxQuantity} per order).`
    : null;

  return (
    <div className="container pdp">
      <nav className="crumbs" aria-label="Breadcrumb">
        <Link to="/shop">Shop</Link> / <Link to={`/collections/${product.category.slug}`}>{product.category.name}</Link> /{' '}
        <span>{product.name}</span>
      </nav>

      <div className="pdp__grid">
        <Gallery
          name={product.name}
          badge={product.badge}
          active={slide}
          onSelect={setSlide}
          slides={[
            // Customisable candles lead with a live preview of the shopper's own design.
            ...(product.customizable || product.images.length === 0
              ? [
                  {
                    key: 'design',
                    label: product.customizable ? 'Your design' : product.name,
                    node: (
                      <ProductArt art={product.art} palette={product.palette} seed={product.slug}
                        wax={pricing.wax?.hex} label={product.customizable ? custom.label.trim() : undefined} title={product.name} />
                    ),
                  },
                ]
              : []),
            ...product.images.map((src, i) => ({
              key: src,
              label: `${product.name}, photo ${i + 1}`,
              node: <Photo src={src} alt={`${product.name}, photo ${i + 1}`} size="large" eager={i === 0} />,
              thumb: <Photo src={src} alt="" size="thumb" />,
            })),
          ]}
        />

        <div className="pdp__info">
          <p className="eyebrow">{product.category.name}</p>
          <h1>{product.name}</h1>
          {rating && (
            <a href="#reviews" className="pdp__rating">
              <RatingLine average={rating.average} count={rating.count} size="md" />
            </a>
          )}
          <div className="pdp__price">
            <Price pricePaise={product.pricePaise} compareAtPaise={product.compareAtPaise}
              discountPercent={product.discountPercent} extrasPaise={pricing.unit - product.pricePaise} />
            {product.discountPercent > 0 && product.compareAtPaise !== null && (
              <span className="pdp__save">You save {formatPrice(product.compareAtPaise - product.pricePaise)}</span>
            )}
            <small>MRP inclusive of all taxes</small>
          </div>
          <p className="lede">{product.description}</p>

          {product.customizable && options && <Customizer options={options} value={custom} onChange={setCustom} />}

          <div className="buy">
            <div className="qty">
              <button onClick={() => setQty(Math.max(1, quantity - 1))} disabled={quantity <= 1} aria-label="Decrease quantity">−</button>
              <span aria-live="polite">{quantity}</span>
              <button onClick={() => setQty(quantity + 1)} disabled={quantity >= room} aria-label="Increase quantity">+</button>
            </div>
            <button className="btn btn--primary btn--grow" disabled={!canAdd} onClick={addToBag}>
              {!product.inStock ? 'Sold out' : room === 0 ? 'All in your bag' : `Add to bag · ${formatPrice(pricing.unit * quantity)}`}
            </button>
          </div>
          {stockHint && <p className="stock-note">{stockHint}</p>}
          <ul className="trust" aria-label="Why shop with us">
            <li><TrustIcon kind="hand" /> Handmade in India</li>
            <li><TrustIcon kind="pay" /> {paymentLine(store)}</li>
            <li><TrustIcon kind="ship" /> Ships in 3 to 5 days{product.customizable ? ' after pouring' : ''}</li>
            <li><TrustIcon kind="return" /> Easy returns with an unboxing video</li>
          </ul>
          <ShareProduct name={product.name} />

          <dl className="specs">
            {product.material && (<><dt>Material</dt><dd>{product.material}</dd></>)}
            {product.dimensions && (<><dt>Size</dt><dd>{product.dimensions}</dd></>)}
            {product.care && (<><dt>Care</dt><dd>{product.care}</dd></>)}
            <dt>Delivery</dt>
            <dd>Ships in 3 to 5 days{product.customizable ? ' after pouring' : ''}. {shippingLine(store)}. {paymentLine(store)}.</dd>
            <dt>Returns</dt>
            <dd>
              Damaged or not happy? Send us your unboxing video on WhatsApp within {reportWindow(store?.reportWithinDays ?? 2)} of
              delivery. <Link to="/refund-policy">Returns policy</Link>
            </dd>
          </dl>
        </div>
      </div>

      <ProductReviews slug={product.slug} onSummary={onSummary} />

      {data.related?.length > 0 && (
        <section className="section">
          <div className="section__head">
            <p className="eyebrow">From the same studio</p>
            <h2>You may also love</h2>
          </div>
          <div className="grid">
            {data.related.map((p) => (
              <ProductCard key={p.id} product={{ ...p, category: product.category }} />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

/** Search engines show price, stock and stars from this (Google "rich results"). */
function productJsonLd(product: ProductT, rating: Rating | null | undefined): Record<string, unknown> {
  const origin = window.location.origin;
  return {
    '@context': 'https://schema.org',
    '@type': 'Product',
    name: product.name,
    description: product.description,
    sku: product.slug,
    brand: { '@type': 'Brand', name: 'Rooh & Clay' },
    ...(product.images.length > 0 && { image: product.images.map((src) => (src.startsWith('http') ? src : origin + src)) }),
    offers: {
      '@type': 'Offer',
      url: `${origin}/product/${product.slug}`,
      priceCurrency: 'INR',
      price: (product.pricePaise / 100).toFixed(2),
      availability: product.inStock ? 'https://schema.org/InStock' : 'https://schema.org/OutOfStock',
    },
    ...(rating && { aggregateRating: { '@type': 'AggregateRating', ratingValue: rating.average, reviewCount: rating.count } }),
  };
}

/** Phones get the native share sheet (WhatsApp, Instagram…); computers get a WhatsApp link. */
function ShareProduct({ name }: { name: string }) {
  const share = async () => {
    const url = window.location.href.split('#')[0]!;
    if (navigator.share) {
      try {
        await navigator.share({ title: `${name} · Rooh & Clay`, url });
        return;
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') return; // closed the share sheet
      }
    }
    window.open(`https://wa.me/?text=${encodeURIComponent(`${name} from Rooh & Clay: ${url}`)}`, '_blank', 'noopener');
  };
  return (
    <button type="button" className="link-btn share-btn" onClick={share}>
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
        <circle cx="18" cy="5" r="2.5" /><circle cx="6" cy="12" r="2.5" /><circle cx="18" cy="19" r="2.5" />
        <path d="m8.2 10.8 7.6-4.4M8.2 13.2l7.6 4.4" />
      </svg>
      Share with a friend
    </button>
  );
}

const TRUST_PATHS = {
  hand: 'M8 13V5.5a1.5 1.5 0 0 1 3 0V11m0-1V4a1.5 1.5 0 0 1 3 0v7m0-5.5a1.5 1.5 0 0 1 3 0V12m0-3a1.5 1.5 0 0 1 3 0v5a7 7 0 0 1-7 7h-1a7 7 0 0 1-5.6-2.8L3.6 15a1.6 1.6 0 0 1 2.4-2l2 2',
  pay: 'M3 7h18v11H3zM3 11h18M7 15h3',
  ship: 'M3 6h11v9H3zM14 9h4l3 3v3h-7M7.5 18.5a1.5 1.5 0 1 1 0-3 1.5 1.5 0 0 1 0 3Zm10 0a1.5 1.5 0 1 1 0-3 1.5 1.5 0 0 1 0 3Z',
  return: 'M9 14 4 9l5-5M4 9h11a5 5 0 0 1 0 10h-3',
} as const;

function TrustIcon({ kind }: { kind: keyof typeof TRUST_PATHS }) {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={TRUST_PATHS[kind]} />
    </svg>
  );
}
