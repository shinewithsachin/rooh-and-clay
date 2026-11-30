import { Link } from 'react-router-dom';
import ProductArt from '../components/ProductArt';
import ProductCard, { CardSkeleton, Photo } from '../components/ProductCard';
import { SmartLink } from '../components/SmartLink';
import { Stars } from '../components/Stars';
import type { ArtKind, Category, Palette, ProductList, ReviewHighlight } from '../types';
import { paymentLine, shippingLine, useStore } from '../store';
import { useApi } from '../useApi';

const COLLECTION_ART: Record<string, { art: ArtKind; palette: Palette }> = {
  shila: { art: 'tray', palette: ['#efe6da', '#c46a45', '#5a6b55'] },
  lau: { art: 'jar', palette: ['#f3ead8', '#c46a45', '#2f2a26'] },
  mrittika: { art: 'handi', palette: ['#b3593a', '#7a3b22', '#2f1d14'] },
};

const PLACEHOLDER_COLLECTIONS: Partial<Category>[] = [{ slug: 'shila' }, { slug: 'lau' }, { slug: 'mrittika' }];

const VALUES = [
  ['Made by hand', 'Every piece is poured, thrown or cast by artisans in small batches.'],
  ['Honest materials', 'Soy wax, natural clay and low-impact Jesmonite. Nothing toxic, nothing fake.'],
  ['Plastic-free shipping', 'Packed in paper, jute and recycled card. Ships safely across India.'],
];

export default function Home() {
  const categories = useApi<{ categories: Category[] }>('/categories');
  const featured = useApi<ProductList>('/products?featured=1&limit=8');
  const store = useStore();
  const highlights = useApi<{ reviews: ReviewHighlight[] }>('/reviews/highlights').data?.reviews ?? [];
  // Your own photos replace the drawings as soon as a collection has one.
  const photoFor = (slug: string) => categories.data?.categories.find((c) => c.slug === slug)?.imageUrl ?? null;
  const promo = store?.storefront?.promo;
  const values = [...VALUES, ['Easy to pay', `${paymentLine(store)}. ${shippingLine(store)}.`]];

  return (
    <>
      <section className="hero">
        <div className="container hero__grid">
          <div className="hero__copy">
            <p className="eyebrow">Stone · Flame · Earth</p>
            <h1>
              Handcrafted for the <em>soul</em>,<br />shaped from the earth.
            </h1>
            <p className="lede">
              Terrazzo-speckled Jesmonite, candles poured to your recipe and slow-cooking mitti from potter families.
              Three crafts, one home.
            </p>
            <div className="hero__cta">
              <Link to="/shop" className="btn btn--primary">Shop the collections</Link>
              <Link to="/product/signature-lau-jar" className="btn btn--ghost">Design your candle</Link>
            </div>
          </div>
          <div className="hero__art" aria-hidden="true">
            <div className="hero__tile hero__tile--a">
              {photoFor('shila') ? <Photo src={photoFor('shila')!} alt="" eager /> : <ProductArt art="vase" palette={['#f1ebe2', '#d08a6a', '#3d3a37']} seed="hero-vase" />}
            </div>
            <div className="hero__tile hero__tile--b">
              {photoFor('lau') ? <Photo src={photoFor('lau')!} alt="" eager /> : <ProductArt art="jar" palette={['#e8b9ad', '#a9744f', '#3b2a20']} seed="hero-jar" label="for you" />}
            </div>
            <div className="hero__tile hero__tile--c">
              {photoFor('mrittika') ? <Photo src={photoFor('mrittika')!} alt="" eager /> : <ProductArt art="matka" palette={['#c46a45', '#8a4a2f', '#3b2418']} seed="hero-matka" />}
            </div>
          </div>
        </div>
      </section>

      <div className="marquee" aria-hidden="true">
        <div className="marquee__track">
          {Array.from({ length: 2 }, (_, k) => (
            <span key={k}>
              Hand-poured soy candles ✦ Wheel-thrown mitti ✦ Cast Jesmonite ✦ Made in India ✦ Plastic-free packaging ✦ Custom labels ✦{' '}
            </span>
          ))}
        </div>
      </div>

      {promo && (
        <section className="container promo-wrap">
          <div className="promo">
            <div className="promo__art" aria-hidden="true">
              <ProductArt art="diya" palette={['#f3c9a8', '#f6f0e7', '#8e3d20']} seed="promo" />
            </div>
            <div className="promo__copy">
              {promo.eyebrow && <p className="eyebrow eyebrow--light">{promo.eyebrow}</p>}
              <h2>{promo.title}</h2>
              {promo.text && <p>{promo.text}</p>}
              {promo.button && promo.link && <SmartLink to={promo.link} className="btn btn--light">{promo.button}</SmartLink>}
            </div>
          </div>
        </section>
      )}

      <section className="section container">
        <div className="section__head">
          <p className="eyebrow">The three crafts</p>
          <h2>Choose your element</h2>
        </div>
        <div className="collections">
          {(categories.data?.categories ?? PLACEHOLDER_COLLECTIONS).map((c) => (
            <Link key={c.slug} to={`/collections/${c.slug}`} className={`collection collection--${c.slug}`}>
              <div className="collection__art">
                {c.imageUrl
                  ? <Photo src={c.imageUrl} alt="" />
                  : <ProductArt {...COLLECTION_ART[c.slug ?? 'shila']} seed={`col-${c.slug}`} />}
              </div>
              <div className="collection__body">
                <p className="eyebrow">{c.subtitle || ' '}</p>
                <h3>{c.name || ' '}</h3>
                <p>{c.tagline}</p>
                <span className="collection__more">
                  {c.productCount ? `${c.productCount} pieces` : 'Explore'} →
                </span>
              </div>
            </Link>
          ))}
        </div>
      </section>

      <section className="section container">
        <div className="section__head section__head--row">
          <div>
            <p className="eyebrow">Loved right now</p>
            <h2>Studio favourites</h2>
          </div>
          <Link to="/shop" className="link-arrow">Shop everything →</Link>
        </div>
        <div className="grid">
          {featured.loading
            ? Array.from({ length: 8 }, (_, i) => <CardSkeleton key={i} />)
            : featured.data?.products.map((p) => <ProductCard key={p.id} product={p} />)}
        </div>
        {featured.error && <p className="form-error">{featured.error.message}</p>}
      </section>

      <section className="custom-band">
        <div className="container custom-band__grid">
          <div className="custom-band__art">
            <ProductArt art="jar" palette={['#a7b49a', '#7d8c70', '#2f2a26']} seed="band" label="Asha ♥ Ravi" />
          </div>
          <div>
            <p className="eyebrow eyebrow--light">Lau · The Candle Studio</p>
            <h2>Pour a candle that is entirely yours</h2>
            <p>
              Pick the size, one of six fragrances, the wax colour and a hand-lettered label. Made for weddings,
              housewarmings, Diwali hampers or simply for you.
            </p>
            <ol className="steps">
              <li><span>01</span> Size</li>
              <li><span>02</span> Scent</li>
              <li><span>03</span> Colour</li>
              <li><span>04</span> Label</li>
            </ol>
            <Link to="/product/signature-lau-jar" className="btn btn--light">Start designing</Link>
          </div>
        </div>
      </section>

      {highlights.length > 0 && (
        <section className="section container">
          <div className="section__head">
            <p className="eyebrow">From our customers</p>
            <h2>Loved in homes across India</h2>
          </div>
          <div className="quotes">
            {highlights.slice(0, 3).map((r) => (
              <figure key={r.id} className="quote">
                <Stars value={r.rating} size="sm" />
                <blockquote>{r.title ? <strong>{r.title}. </strong> : null}{r.body}</blockquote>
                <figcaption>
                  <Link to={`/product/${r.product.slug}`} className="quote__product">
                    <span className="quote__thumb">
                      {r.product.imageUrl
                        ? <Photo src={r.product.imageUrl} alt="" size="thumb" />
                        : <ProductArt art={r.product.art} palette={r.product.palette} seed={r.product.slug} />}
                    </span>
                    <span>
                      <strong>{r.author}</strong>
                      <small>{r.verified ? 'Verified buyer · ' : ''}{r.product.name}</small>
                    </span>
                  </Link>
                </figcaption>
              </figure>
            ))}
          </div>
        </section>
      )}

      <section className="section container values">
        {values.map(([title, text]) => (
          <div key={title} className="value">
            <h3>{title}</h3>
            <p>{text}</p>
          </div>
        ))}
      </section>
    </>
  );
}
