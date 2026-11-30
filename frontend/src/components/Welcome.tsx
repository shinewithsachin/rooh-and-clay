import { lazy, Suspense, useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';

// Loaded only when the pop-up is about to open, so it adds nothing to normal page loads.
const WelcomeDialog = lazy(() => import('./WelcomeDialog'));

const SEEN_KEY = 'rooh-and-clay:welcome-seen';
const SHOW_AGAIN_AFTER_DAYS = 30;
// Never interrupt someone signing in, paying, or working in the Studio.
const QUIET_PAGES = /^\/(login|register|checkout|bag|forgot-password|reset-password|admin|account|review)/;

function seenRecently(): boolean {
  try {
    const at = Number(localStorage.getItem(SEEN_KEY));
    return Number.isFinite(at) && Date.now() - at < SHOW_AGAIN_AFTER_DAYS * 86_400_000;
  } catch {
    return true; // storage blocked: don't risk showing it on every page
  }
}

function markSeen(): void {
  try {
    localStorage.setItem(SEEN_KEY, String(Date.now()));
  } catch {
    // ignore
  }
}

/**
 * A one-time welcome for new visitors: shown after a few seconds of browsing (never on arrival,
 * which search engines penalise on phones), at most once a month, and never to signed-in customers.
 * When the shop has a public coupon, it offers that code for the first order.
 */
export function WelcomePopup() {
  const { user, ready } = useAuth();
  const { open: bagOpen } = useCart();
  const { pathname } = useLocation();
  const [show, setShow] = useState(false);
  const eligible = ready && !user && !QUIET_PAGES.test(pathname) && !seenRecently();

  useEffect(() => {
    if (!eligible || bagOpen) return;
    let done = false;
    const open = () => {
      if (done) return;
      done = true;
      markSeen();
      setShow(true);
    };
    const timer = window.setTimeout(open, 9000);
    const onScroll = () => {
      if (window.scrollY > window.innerHeight * 0.9) open();
    };
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener('scroll', onScroll);
    };
  }, [eligible, bagOpen]);

  if (!show) return null;
  return (
    <Suspense fallback={null}>
      <WelcomeDialog onClosed={() => setShow(false)} />
    </Suspense>
  );
}
