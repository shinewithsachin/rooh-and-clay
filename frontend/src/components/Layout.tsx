import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';
import { formatPrice } from '../format';
import { freeShippingAbove, paymentLine, shippingLine, useStore } from '../store';
import { BagLine, BagNotices } from './BagLine';
import Logo from './Logo';
import { SmartLink } from './SmartLink';
import { WhatsAppFloat } from './Care';
import { WelcomePopup } from './Welcome';

const COLLECTIONS = [
  { slug: 'shila', name: 'Shila', sub: 'Stone Atelier' },
  { slug: 'lau', name: 'Lau', sub: 'Candle Studio' },
  { slug: 'mrittika', name: 'Mrittika', sub: 'Earthen Kitchen' },
];

function BagIcon() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
      <path d="M5 8h14l-1.2 11.2a2 2 0 0 1-2 1.8H8.2a2 2 0 0 1-2-1.8L5 8Z" />
      <path d="M9 8V6a3 3 0 0 1 6 0v2" />
    </svg>
  );
}

function SearchIcon() {
  return (
    <svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
      <circle cx="11" cy="11" r="6.5" />
      <path d="m16 16 4.5 4.5" strokeLinecap="round" />
    </svg>
  );
}

function InstagramIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true">
      <rect x="3" y="3" width="18" height="18" rx="5" /><circle cx="12" cy="12" r="4" /><circle cx="17.3" cy="6.7" r="0.9" fill="currentColor" stroke="none" />
    </svg>
  );
}

function FacebookIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
      <path d="M13.5 21v-7.5h2.6l.4-3h-3V8.6c0-.9.3-1.5 1.5-1.5h1.6V4.4c-.3 0-1.2-.1-2.3-.1-2.3 0-3.8 1.4-3.8 3.9v2.3H7.9v3h2.6V21h3Z" />
    </svg>
  );
}

/** Search from any page: opens a bar under the header and shows results on the shop page. */
function HeaderSearch({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const [term, setTerm] = useState('');
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    input.current?.focus();
  }, []);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const q = term.trim();
    if (!q) return;
    navigate(`/shop?q=${encodeURIComponent(q)}`);
    onClose();
  };
  return (
    <form className="header-search" role="search" onSubmit={submit}>
      <div className="container header-search__inner">
        <input ref={input} className="input" type="search" value={term} maxLength={60} aria-label="Search the shop"
          placeholder="Search candles, kulhads, trays…" onChange={(e) => setTerm(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Escape') onClose(); }} />
        <button className="btn btn--primary btn--small" disabled={!term.trim()}>Search</button>
        <button type="button" className="icon-btn" onClick={onClose} aria-label="Close search">✕</button>
      </div>
    </form>
  );
}

function UserIcon() {
  return (
    <svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
      <circle cx="12" cy="8" r="4" />
      <path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6" />
    </svg>
  );
}

function BagDrawer() {
  const { items, subtotal, blocked, open, setOpen, refresh } = useCart();
  const navigate = useNavigate();
  const freeAbove = freeShippingAbove(useStore());
  const remaining = freeAbove ? freeAbove - subtotal : 0;

  useEffect(() => {
    if (!open) return;
    void refresh(); // live stock and prices each time the bag opens
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false);
    window.addEventListener('keydown', onKey);
    document.body.style.overflow = 'hidden';
    return () => {
      window.removeEventListener('keydown', onKey);
      document.body.style.overflow = '';
    };
  }, [open, setOpen, refresh]);

  return (
    <>
      <div className={`scrim ${open ? 'is-open' : ''}`} onClick={() => setOpen(false)} aria-hidden="true" />
      <aside className={`drawer ${open ? 'is-open' : ''}`} aria-label="Your bag" inert={!open}>
        <div className="drawer__head">
          <h2>Your bag</h2>
          <button className="icon-btn" onClick={() => setOpen(false)} aria-label="Close bag">✕</button>
        </div>
        {items.length === 0 ? (
          <div className="drawer__empty">
            <p>Your bag is waiting to be filled.</p>
            <button className="btn btn--primary" onClick={() => { setOpen(false); navigate('/shop'); }}>
              Explore the collections
            </button>
          </div>
        ) : (
          <>
            {freeAbove !== null && (
              <div className="ship-meter">
                {remaining > 0 ? (
                  <p>You are <strong>{formatPrice(remaining)}</strong> away from free shipping</p>
                ) : (
                  <p>You have unlocked <strong>free shipping</strong></p>
                )}
                <div className="ship-meter__bar">
                  <span style={{ width: `${freeAbove ? Math.min(100, (subtotal / freeAbove) * 100) : 100}%` }} />
                </div>
              </div>
            )}
            <div className="drawer__notices"><BagNotices /></div>
            <ul className="drawer__items">
              {items.map((i) => <BagLine key={i.key} item={i} onNavigate={() => setOpen(false)} />)}
            </ul>
            <div className="drawer__foot">
              <div className="row-between">
                <span>Subtotal</span>
                <strong>{formatPrice(subtotal)}</strong>
              </div>
              {blocked && <p className="line__warn">Remove sold-out items to check out.</p>}
              <button className="btn btn--primary btn--block" disabled={blocked} onClick={() => { setOpen(false); navigate('/checkout'); }}>
                Checkout
              </button>
              <button className="btn btn--ghost btn--block" onClick={() => { setOpen(false); navigate('/bag'); }}>
                View bag
              </button>
            </div>
          </>
        )}
      </aside>
    </>
  );
}

function Header() {
  const { user } = useAuth();
  const store = useStore();
  const front = store?.storefront; // optional: an older server doesn't send it
  const { count, setOpen } = useCart();
  const [menu, setMenu] = useState(false);
  const [searching, setSearching] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const location = useLocation();

  useEffect(() => {
    setMenu(false);
    setSearching(false);
  }, [location.pathname]);
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  return (
    <header className={`header ${scrolled ? 'is-scrolled' : ''}`}>
      <div className="announce">
        {front?.announcement
          ? front.announcementLink ? <SmartLink to={front.announcementLink}>{front.announcement}</SmartLink> : front.announcement
          : `${shippingLine(store)} · Handmade in small batches`}
      </div>
      <div className="header__bar container">
        <button className="icon-btn header__burger" onClick={() => setMenu((m) => !m)} aria-label="Menu" aria-expanded={menu}>
          <span /><span />
        </button>
        <Link to="/" className="logo" aria-label="Rooh & Clay home">
          <Logo />
        </Link>
        <nav className={`nav ${menu ? 'is-open' : ''}`} aria-label="Main">
          {COLLECTIONS.map((c) => (
            <NavLink key={c.slug} to={`/collections/${c.slug}`} className="nav__link">
              {c.name}
              <small>{c.sub}</small>
            </NavLink>
          ))}
          <NavLink to="/shop" end className="nav__link">
            Shop all
            <small>Everything</small>
          </NavLink>
          <NavLink to="/about" className="nav__link">
            Our story
            <small>About us</small>
          </NavLink>
          {user?.role === 'admin' && (
            <NavLink to="/admin" className="nav__link">
              Studio
              <small>Admin</small>
            </NavLink>
          )}
        </nav>
        <div className="header__actions">
          <button className="icon-btn" onClick={() => setSearching((s) => !s)} aria-label="Search" aria-expanded={searching}>
            <SearchIcon />
          </button>
          <Link
            to={user ? '/account' : '/login'}
            state={user ? undefined : { from: location.pathname + location.search }}
            className="icon-btn"
            aria-label={user ? 'Your account' : 'Sign in'}
          >
            <UserIcon />
          </Link>
          <button className="icon-btn bag-btn" onClick={() => setOpen(true)} aria-label={`Open bag, ${count} items`}>
            <BagIcon />
            {count > 0 && <span className="bag-btn__count">{count}</span>}
          </button>
        </div>
      </div>
      {searching && <HeaderSearch onClose={() => setSearching(false)} />}
    </header>
  );
}

function Footer() {
  const store = useStore();
  const front = store?.storefront;
  return (
    <footer className="footer">
      <div className="container footer__grid">
        <div>
          <Logo variant="reverse" className="footer__logo" />
          <p className="footer__lede">Handcrafted for the soul. Stone, flame and earth, shaped by hand across India.</p>
          {(front?.instagramUrl || front?.facebookUrl) && (
            <div className="footer__social">
              {front.instagramUrl && (
                <a href={front.instagramUrl} target="_blank" rel="noopener noreferrer" aria-label="Rooh & Clay on Instagram"><InstagramIcon /></a>
              )}
              {front.facebookUrl && (
                <a href={front.facebookUrl} target="_blank" rel="noopener noreferrer" aria-label="Rooh & Clay on Facebook"><FacebookIcon /></a>
              )}
            </div>
          )}
        </div>
        <div>
          <h4>Collections</h4>
          {COLLECTIONS.map((c) => (
            <Link key={c.slug} to={`/collections/${c.slug}`}>{c.name} · {c.sub}</Link>
          ))}
        </div>
        <div>
          <h4>Help</h4>
          <Link to="/about">Our story</Link>
          <Link to="/account">Track an order</Link>
          <Link to="/refund-policy">Returns &amp; refunds</Link>
          <Link to="/privacy-policy">Privacy policy</Link>
          <a href="mailto:hello@roohandclay.in">hello@roohandclay.in</a>
        </div>
        <div>
          <h4>Promise</h4>
          <p>Plastic-free packaging</p>
          <p>Fair pay for every artisan</p>
          <p>{paymentLine(store)}</p>
        </div>
      </div>
      <div className="container footer__base">© {new Date().getFullYear()} Rooh &amp; Clay. Made by hand in India.</div>
    </footer>
  );
}

export default function Layout() {
  const { pathname } = useLocation();
  // Braces matter: newer browsers return a Promise from scrollTo, which React would treat as a cleanup function.
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);

  return (
    <>
      <a className="skip-link" href="#main">Skip to content</a>
      <Header />
      <main id="main">
        <Outlet />
      </main>
      <Footer />
      <BagDrawer />
      <WhatsAppFloat />
      <WelcomePopup />
    </>
  );
}
