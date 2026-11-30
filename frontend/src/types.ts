export type Role = 'customer' | 'admin';

export interface User {
  id: number;
  name: string;
  email: string;
  role: Role;
}

export interface Category {
  slug: string;
  name: string;
  subtitle: string;
  tagline: string;
  description: string;
  productCount: number;
  /** Best product photo in the collection, once the shop has uploaded one. */
  imageUrl: string | null;
}

export type ArtKind =
  | 'tray' | 'coaster' | 'vase' | 'bookend' | 'bowl' | 'jar' | 'pillar' | 'cube'
  | 'diya' | 'taper' | 'handi' | 'matka' | 'kulhad' | 'tawa' | 'platter';

export type Palette = [string, string, string];

export interface Product {
  id: number;
  slug: string;
  name: string;
  short: string;
  description: string;
  pricePaise: number;
  /** MRP before discount; null when the product isn't discounted. */
  compareAtPaise: number | null;
  /** Whole-number "% off" against the MRP (0 when not discounted). */
  discountPercent: number;
  inStock: boolean;
  lowStock: boolean;
  /** How many a shopper may order: stock, capped at the per-order limit (10). */
  maxQuantity: number;
  material: string;
  dimensions: string;
  care: string;
  art: ArtKind;
  palette: Palette;
  /** Cover photo (first of `images`), or null to show the illustration. */
  imageUrl: string | null;
  images: string[];
  badge: string | null;
  customizable: boolean;
  featured: boolean;
  category: { slug: string; name: string };
  /** Published reviews: average stars and how many, or null before the first review. */
  rating?: Rating | null;
}

export interface Rating {
  average: number;
  count: number;
}

export interface AdminProduct extends Product {
  stock: number;
  isActive: boolean;
}

export interface ProductList {
  products: Product[];
  page: number;
  totalPages: number;
  total: number;
}

export interface CandleSize { id: string; name: string; detail: string; deltaPaise: number }
export interface CandleScent { id: string; name: string; notes: string; deltaPaise: number }
export interface WaxColour { id: string; name: string; hex: string }

export interface CandleOptions {
  sizes: CandleSize[];
  scents: CandleScent[];
  waxColours: WaxColour[];
  giftWrapPaise: number;
  labelMaxLength: number;
}

/** What the shopper picked; sent to the API, which prices it. */
export interface Customization {
  size: string;
  scent: string;
  waxColour: string;
  label: string;
  giftWrap: boolean;
}

/** Human-readable version shown in the bag and stored with the order. */
export interface CustomizationSummary {
  size: string;
  scent: string;
  waxColour: string;
  waxHex?: string;
  label: string;
  giftWrap: boolean;
}

export type OrderStatus = 'placed' | 'confirmed' | 'shipped' | 'delivered' | 'cancelled';

export type PaymentMethod = 'cod' | 'upi';

export interface Shipping {
  name: string;
  phone: string;
  line1: string;
  line2: string;
  city: string;
  state: string;
  pincode: string;
}

export interface OrderItem {
  productId: number;
  name: string;
  unitPricePaise: number;
  quantity: number;
  customization: CustomizationSummary | null;
}

export interface Shipment {
  courier: string;
  trackingNumber: string;
  trackingUrl: string | null;
  shippedAt: number;
  deliveredAt: number | null;
}

export interface StockMovement {
  change: number;
  stockAfter: number;
  reason: 'initial' | 'order' | 'cancel' | 'adjust';
  note: string;
  orderId: string | null;
  by: string | null;
  at: number;
}

export interface OrderEvent {
  status: OrderStatus;
  at: number;
  by: 'customer' | 'admin' | 'system';
  byName?: string | null;
}

export interface Order {
  id: string;
  status: OrderStatus;
  subtotalPaise: number;
  shippingPaise: number;
  totalPaise: number;
  discountPaise: number;
  couponCode: string | null;
  paymentMethod: PaymentMethod;
  payment: { status: 'paid' | 'pending' | 'cod'; paidAt: number | null; reference: string | null };
  notes: string;
  shipping: Shipping;
  items: OrderItem[];
  invoice: { number: string; date: number } | null;
  events: OrderEvent[];
  shipments: Shipment[];
  createdAt: number;
  updatedAt: number;
}

export interface AdminOrder extends Order {
  customerEmail: string | null;
  next: OrderStatus[];
}

export interface AdminOrderDetail {
  order: AdminOrder;
  customer: { name: string; email: string | null; joinedAt: number | null; orderCount: number; totalSpentPaise: number };
  products: Record<string, { slug: string; art: ArtKind; palette: Palette; imageUrl: string | null; isActive: boolean; stock: number }>;
  invoiceMissing: string[];
}

export interface InvoiceSettings {
  businessName: string;
  legalName: string;
  addressLine1: string;
  addressLine2: string;
  city: string;
  state: string;
  pincode: string;
  phone: string;
  email: string;
  website: string;
  invoiceNote: string;
}

export interface AdminStats {
  revenuePaise: number;
  orders: number;
  pendingOrders: number;
  customers: number;
  lowStock: { id: number; name: string; stock: number }[];
  byCategory: { name: string; revenuePaise: number }[];
}

/** A review as shoppers see it: first name and initial only. */
export interface Review {
  id: number;
  rating: number;
  title: string;
  body: string;
  images: string[];
  author: string;
  verified: boolean;
  createdAt: number;
  editedAt: number | null;
  reply: { body: string; at: number } | null;
}

export interface ReviewSummary {
  average: number | null;
  count: number;
  withPhotos: number;
  distribution: Record<'5' | '4' | '3' | '2' | '1', number>;
}

export interface ReviewPage {
  summary: ReviewSummary;
  reviews: Review[];
  page: number;
  hasMore: boolean;
}

export type ReviewStatus = 'published' | 'hidden';

export interface ProductBrief {
  id: number;
  slug: string;
  name: string;
  art: ArtKind;
  palette: Palette;
  imageUrl: string | null;
}

export interface MyReview extends Review {
  status: ReviewStatus;
}

export interface MyReviews {
  reviews: (MyReview & { product: ProductBrief })[];
  toReview: { product: ProductBrief; orderId: string; deliveredAt: number }[];
}

export interface ReviewForm {
  product: ProductBrief;
  review: MyReview | null;
  canReview: boolean;
  orderId: string | null;
}

export interface AdminReview extends Review {
  status: ReviewStatus;
  customer: { name: string; email: string };
  product: { slug: string; name: string };
  orderId: string | null;
}

/** Business and customer-care details shown on policy and order pages (from Studio → Settings). */
export interface StoreInfo {
  businessName: string;
  legalName: string;
  address: string;
  email: string;
  phone: string;
  whatsapp: string;
  grievanceOfficer: string;
  reportWithinDays: number;
  /** Ways to pay at checkout, in order of preference. */
  paymentMethods: PaymentMethod[];
  upiId: string;
  payeeName: string;
  shippingFeePaise: number;
  /** Orders at or above this value ship free; null means never free. */
  freeShippingAbovePaise: number | null;
  storefront: {
    announcement: string;
    announcementLink: string;
    /** The seasonal home-page banner, or null when it is off or past its end date. */
    promo: { eyebrow: string; title: string; text: string; button: string; link: string } | null;
    instagramUrl: string;
    facebookUrl: string;
  };
}

export interface StorefrontSettings {
  announcement: string;
  announcementLink: string;
  promoEnabled: boolean;
  promoEyebrow: string;
  promoTitle: string;
  promoText: string;
  promoButton: string;
  promoLink: string;
  /** YYYY-MM-DD, or empty for no end date. */
  promoEndsOn: string;
  instagramUrl: string;
  facebookUrl: string;
}

export interface ReviewHighlight extends Review {
  product: ProductBrief;
}

export interface CheckoutSettings {
  upiId: string;
  payeeName: string;
  codEnabled: boolean;
  shippingFeePaise: number;
  freeShippingAbovePaise: number | null;
}

/** A code the shop advertises (welcome pop-up, checkout). */
export interface Offer {
  code: string;
  description: string;
  headline: string;
  conditions: string;
  endsAt: number | null;
}

export interface CouponCheck {
  coupon: Offer;
  subtotalPaise: number;
  discountPaise: number;
  shippingPaise: number;
  totalPaise: number;
}

export interface AdminCoupon {
  id: number;
  code: string;
  description: string;
  headline: string;
  kind: 'percent' | 'flat';
  /** Percent, or paise for a flat discount. */
  value: number;
  minOrderPaise: number;
  maxDiscountPaise: number | null;
  startsAt: number | null;
  endsAt: number | null;
  usageLimit: number | null;
  perCustomerLimit: number;
  firstOrderOnly: boolean;
  isPublic: boolean;
  isActive: boolean;
  used: number;
  discountGivenPaise?: number;
  createdAt: number;
}

export interface UpiPayment {
  link: string;
  qr: string;
  upiId: string;
  payeeName: string;
  amountPaise: number;
}

export interface SupportSettings {
  whatsapp: string;
  grievanceOfficer: string;
  reportWithinDays: number;
}
