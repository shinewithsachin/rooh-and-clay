import { Link, useLocation } from 'react-router-dom';
import { useCart } from '../context/CartContext';
import { formatDate } from '../format';
import { formatWhatsapp, reportWindow, supportEmail, useStore, whatsappLink } from '../store';
import type { Order } from '../types';

function CameraIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true">
      <rect x="2.5" y="6" width="13" height="12" rx="2.5" />
      <path d="m15.5 10.5 6-3.5v10l-6-3.5" strokeLinejoin="round" />
    </svg>
  );
}

export function WhatsAppIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
      <path d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2Zm0 18.2a8.2 8.2 0 0 1-4.2-1.2l-.3-.2-3 .8.8-2.9-.2-.3A8.2 8.2 0 1 1 12 20.2Zm4.5-6.1c-.2-.1-1.5-.7-1.7-.8-.2-.1-.4-.1-.6.1l-.8 1c-.1.2-.3.2-.5.1a6.7 6.7 0 0 1-3.3-2.9c-.3-.4.2-.4.7-1.3.1-.2 0-.3 0-.4l-.8-1.8c-.2-.5-.4-.4-.6-.4h-.5a1 1 0 0 0-.7.3 3 3 0 0 0-.9 2.2 5.2 5.2 0 0 0 1.1 2.7 11.8 11.8 0 0 0 4.5 4c1.7.7 2.3.8 3.2.6.5-.1 1.5-.6 1.7-1.2.2-.6.2-1.1.2-1.2-.1-.1-.3-.2-.5-.3Z" />
    </svg>
  );
}

/** The "record an unboxing video" reminder, shown before the parcel is opened (product page, checkout, order). */
export function UnboxingNote({ compact = false }: { compact?: boolean }) {
  const store = useStore();
  const days = store?.reportWithinDays ?? 2;
  return (
    <div className={`care-note ${compact ? 'care-note--compact' : ''}`}>
      <CameraIcon />
      <p>
        <strong>Record a video while you open your parcel.</strong>{' '}
        {compact
          ? <>We need it, on WhatsApp within {reportWindow(days)} of delivery, for any refund or replacement. </>
          : <>If anything is damaged, defective or not what you expected, send us that unboxing video on WhatsApp within {reportWindow(days)} of delivery. We need it to approve a refund or replacement. </>}
        <Link to="/refund-policy">Returns policy</Link>
      </p>
    </div>
  );
}

/** On the order page: the unboxing reminder while it travels, then a WhatsApp button to report a problem. */
export function OrderCare({ order }: { order: Order }) {
  const store = useStore();
  if (order.status !== 'shipped' && order.status !== 'delivered') return null;
  const days = store?.reportWithinDays ?? 2;
  const deliveredAt =
    order.shipments.at(-1)?.deliveredAt ?? [...order.events].reverse().find((e) => e.status === 'delivered')?.at ?? null;
  const deadline = deliveredAt ? deliveredAt + days * 24 * 3600 * 1000 : null;
  const message = `Hi ${store?.businessName ?? 'Rooh & Clay'}, I need help with my order ${order.id}. I'm sending my unboxing video and photos here.`;

  return (
    <div className="panel order-care">
      <h3>{order.status === 'shipped' ? 'When your parcel arrives' : 'Something not right?'}</h3>
      {order.status === 'shipped' ? (
        <UnboxingNote />
      ) : (
        <p>
          If a piece arrived damaged, defective or not as expected, send us your unboxing video and photos on WhatsApp
          {deadline ? <> by <strong>{formatDate(deadline)}</strong>, {reportWindow(days)} after delivery</> : <> within {reportWindow(days)} of delivery</>}.
        </p>
      )}
      <div className="order-care__actions">
        {store?.whatsapp ? (
          <a className="btn btn--whatsapp" href={whatsappLink(store.whatsapp, message)} target="_blank" rel="noopener noreferrer">
            <WhatsAppIcon /> WhatsApp {formatWhatsapp(store.whatsapp)}
          </a>
        ) : (
          <a className="btn btn--ghost" href={`mailto:${supportEmail(store)}?subject=${encodeURIComponent(`Order ${order.id}`)}`}>
            Email {supportEmail(store)}
          </a>
        )}
        <Link to="/refund-policy" className="link-arrow">Returns &amp; refunds policy →</Link>
      </div>
    </div>
  );
}

/** Floating "chat on WhatsApp" button; on a product page the message names the product. */
export function WhatsAppFloat() {
  const store = useStore();
  const { pathname } = useLocation();
  const { open } = useCart();
  if (!store?.whatsapp || open || /^\/(checkout|bag|admin)/.test(pathname)) return null;
  const text = pathname.startsWith('/product/')
    ? `Hi Rooh & Clay, I have a question about this piece: ${window.location.origin}${pathname}`
    : 'Hi Rooh & Clay, ';
  return (
    <a className="wa-float" href={whatsappLink(store.whatsapp, text)} target="_blank" rel="noopener noreferrer" aria-label="Chat with us on WhatsApp">
      <WhatsAppIcon />
      <span>Chat with us</span>
    </a>
  );
}
