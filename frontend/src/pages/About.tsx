import { Link } from 'react-router-dom';
import Logo from '../components/Logo';
import ProductArt from '../components/ProductArt';
import type { ArtKind, Palette } from '../types';

const CRAFTS: { slug: string; name: string; sub: string; art: ArtKind; palette: Palette; text: string }[] = [
  {
    slug: 'shila',
    name: 'Shila',
    sub: 'The Stone Atelier',
    art: 'tray',
    palette: ['#efe6da', '#c46a45', '#5a6b55'],
    text: 'Shila means stone. Our trays, vessels and objects are cast in Jesmonite, a water-based mix of mineral and resin, then demoulded and sanded by hand. No two speckles land the same way twice.',
  },
  {
    slug: 'lau',
    name: 'Lau',
    sub: 'The Candle Studio',
    art: 'jar',
    palette: ['#f3ead8', '#c46a45', '#2f2a26'],
    text: 'Lau is the flame. Our candles are hand-poured in soy wax with cotton wicks, and many are poured to order: you choose the size, the fragrance, the colour and the words on the label.',
  },
  {
    slug: 'mrittika',
    name: 'Mrittika',
    sub: 'The Earthen Kitchen',
    art: 'handi',
    palette: ['#b3593a', '#7a3b22', '#2f1d14'],
    text: 'Mrittika is earth. Handi, matka, kulhad and tawa: everyday clay pieces from a tradition older than any of us, made to be cooked in, poured from and used every day.',
  },
];

const JOURNEY = [
  ['You choose', 'Pick a piece, or design your own candle down to the label.'],
  ['We make it', 'Each order is cast, poured or finished by hand in small batches.'],
  ['Packed with care', 'Checked piece by piece and packed to travel safely.'],
  ['At your door', 'Shipped across India, with tracking all the way to your door.'],
];

export default function About() {
  return (
    <div className="about">
      <section className="about-hero">
        <div className="container about-hero__grid">
          <div>
            <p className="eyebrow">Our story</p>
            <h1>
              <em>Rooh</em> means soul.<br />Clay is where it takes shape.
            </h1>
            <p className="lede">
              Rooh &amp; Clay began with a simple belief: the things you live with every day should be made slowly, by
              hand, from honest materials. Stone you can feel, a flame you chose, clay that has been part of Indian
              kitchens for generations.
            </p>
          </div>
          <div className="about-hero__mark" aria-hidden="true">
            <Logo variant="mark" />
          </div>
        </div>
      </section>

      <section className="section container">
        <div className="section__head">
          <p className="eyebrow">Three crafts, one home</p>
          <h2>Stone, flame and earth</h2>
          <p className="lede">Our mark is an arched doorway holding a lit diya: the stone of Shila, the flame of Lau and the clay bowl of Mrittika, together.</p>
        </div>
        <div className="crafts">
          {CRAFTS.map((c) => (
            <article key={c.slug} className="craft">
              <div className="craft__art"><ProductArt art={c.art} palette={c.palette} seed={`about-${c.slug}`} /></div>
              <div>
                <p className="eyebrow">{c.sub}</p>
                <h3>{c.name}</h3>
                <p>{c.text}</p>
                <Link to={`/collections/${c.slug}`} className="link-arrow">Explore {c.name} →</Link>
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="section container">
        <div className="section__head">
          <p className="eyebrow">From our hands to yours</p>
          <h2>How every order comes to life</h2>
        </div>
        <ol className="journey">
          {JOURNEY.map(([title, text], i) => (
            <li key={title}>
              <span className="journey__step">{String(i + 1).padStart(2, '0')}</span>
              <h3>{title}</h3>
              <p>{text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="custom-band">
        <div className="container about-cta">
          <div>
            <p className="eyebrow eyebrow--light">Made for you</p>
            <h2>Bring a little rooh home</h2>
            <p>Start with a candle poured to your recipe, or browse everything we make.</p>
          </div>
          <div className="about-cta__buttons">
            <Link to="/product/signature-lau-jar" className="btn btn--light">Design your candle</Link>
            <Link to="/shop" className="btn btn--ghost btn--on-dark">Shop all pieces</Link>
          </div>
        </div>
      </section>
    </div>
  );
}
