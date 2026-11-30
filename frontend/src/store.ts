import { formatPrice } from './format';
import type { StoreInfo } from './types';
import { useApi } from './useApi';

/** Used until an email is added in Studio → Settings → Invoice details. */
export const FALLBACK_EMAIL = 'hello@roohandclay.in';

/** Business and customer-care details (WhatsApp, grievance officer, reporting window) from Studio → Settings. */
export function useStore(): StoreInfo | undefined {
  return useApi<{ store: StoreInfo }>('/store').data?.store;
}

export const supportEmail = (store: StoreInfo | undefined): string => store?.email || FALLBACK_EMAIL;

/** Opens a WhatsApp chat with the shop, with the message typed in for the customer. */
export const whatsappLink = (number: string, text: string): string =>
  `https://wa.me/91${number}?text=${encodeURIComponent(text)}`;

export const formatWhatsapp = (number: string): string => `+91 ${number.slice(0, 5)} ${number.slice(5)}`;

/** "2 days (48 hours)" reads more clearly than "2 days" for a deadline. */
export const reportWindow = (days: number): string => (days <= 3 ? `${days} ${days === 1 ? 'day' : 'days'} (${days * 24} hours)` : `${days} days`);

/** Used until the shop's own settings load (they match the server's defaults). */
const DEFAULT_SHIPPING = { shippingFeePaise: 9900, freeShippingAbovePaise: 199900 as number | null };

/** Delivery charge for a bag, worked out on its value before any coupon (the server does the same). */
export function shippingFor(store: StoreInfo | undefined, subtotalPaise: number): number {
  const { shippingFeePaise, freeShippingAbovePaise } = store ?? DEFAULT_SHIPPING;
  return freeShippingAbovePaise !== null && subtotalPaise >= freeShippingAbovePaise ? 0 : shippingFeePaise;
}

export const freeShippingAbove = (store: StoreInfo | undefined): number | null =>
  (store ?? DEFAULT_SHIPPING).freeShippingAbovePaise;

/** "Free shipping across India on orders over ₹1,999" (or the shop's flat rate when there's no free threshold). */
export function shippingLine(store: StoreInfo | undefined): string {
  const free = freeShippingAbove(store);
  if (free === 0) return 'Free shipping across India';
  if (free === null) return `Shipping across India for ${formatPrice((store ?? DEFAULT_SHIPPING).shippingFeePaise)}`;
  return `Free shipping across India on orders over ${formatPrice(free)}`;
}

/** How customers can pay, in a few words. */
export function paymentLine(store: StoreInfo | undefined): string {
  const methods = store?.paymentMethods ?? ['cod'];
  if (methods.includes('upi') && methods.includes('cod')) return 'Pay by UPI or cash on delivery';
  if (methods.includes('upi')) return 'Pay securely by UPI';
  return 'Cash on delivery available';
}

/** A coupon picked up from the welcome pop-up, applied automatically at checkout. */
const SAVED_COUPON = 'rooh-and-clay:coupon';
export const savedCoupon = {
  get(): string {
    try {
      return localStorage.getItem(SAVED_COUPON) ?? '';
    } catch {
      return '';
    }
  },
  set(code: string): void {
    try {
      if (code) localStorage.setItem(SAVED_COUPON, code);
      else localStorage.removeItem(SAVED_COUPON);
    } catch {
      // storage unavailable: the shopper can still type the code
    }
  },
};
