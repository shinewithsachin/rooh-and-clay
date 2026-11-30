import { useEffect, useRef } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useToast } from '../context/ToastContext';
import { savedCoupon } from '../store';
import type { Offer } from '../types';
import { useApi } from '../useApi';
import ProductArt from './ProductArt';

export default function WelcomeDialog({ onClosed }: { onClosed: () => void }) {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const toast = useToast();
  const offer = useApi<{ offers: Offer[] }>('/offers').data?.offers[0];
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const d = dialog.current;
    if (d && !d.open) d.showModal();
  }, []);

  const close = () => dialog.current?.close();
  const go = (to: '/register' | '/login') => {
    if (offer) savedCoupon.set(offer.code);
    close();
    navigate(to, { state: { from: pathname } });
  };
  const copy = async () => {
    if (!offer) return;
    savedCoupon.set(offer.code);
    try {
      await navigator.clipboard.writeText(offer.code);
      toast(`${offer.code} copied. We'll also apply it at checkout.`, 'success');
    } catch {
      toast(`We'll apply ${offer.code} at checkout for you.`, 'success');
    }
  };

  return (
    <dialog
      ref={dialog}
      className="welcome"
      aria-labelledby="welcome-title"
      onClose={onClosed}
      onClick={(e) => { if (e.target === dialog.current) close(); }}
    >
      <div className="welcome__art" aria-hidden="true">
        <ProductArt art="diya" palette={['#c46a45', '#f3ead8', '#7a3b22']} seed="welcome" />
      </div>
      <div className="welcome__body">
        <button type="button" className="icon-btn welcome__close" onClick={close} aria-label="Close">✕</button>
        <p className="eyebrow">Welcome to Rooh &amp; Clay</p>
        <h2 id="welcome-title">{offer ? <>{offer.headline} <em>for you</em></> : <>Made by hand, <em>for your home</em></>}</h2>
        <p className="welcome__text">
          {offer
            ? <>{offer.description}. Create a free account, then use this code at checkout:</>
            : <>Create a free account to check out in seconds, follow every order, and hear about new pieces first.</>}
        </p>
        {offer && (
          <button type="button" className="welcome__code" onClick={copy} aria-label={`Copy code ${offer.code}`}>
            <span>{offer.code}</span>
            <small>Tap to copy{offer.conditions ? ` · ${offer.conditions}` : ''}</small>
          </button>
        )}
        <div className="welcome__actions">
          <button type="button" className="btn btn--primary btn--block" onClick={() => go('/register')}>Create my account</button>
          <button type="button" className="btn btn--ghost btn--block" onClick={() => go('/login')}>I already have an account</button>
        </div>
        <button type="button" className="link-btn welcome__later" onClick={close}>Maybe later</button>
      </div>
    </dialog>
  );
}

