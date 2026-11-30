import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { api } from '../api';
import { formatPrice } from '../format';
import type { ArtKind, Customization, CustomizationSummary, Palette, Product } from '../types';
import { useToast } from './ToastContext';

const KEY = 'rooh-and-clay:bag:v1';
/** Most of one product per order (the server enforces the same limit). */
export const MAX_PER_ORDER = 10;

export interface BagItem {
  key: string;
  productId: number;
  slug: string;
  name: string;
  art: ArtKind;
  palette: Palette;
  imageUrl: string | null;
  unitPaise: number;
  /** MRP of the base product when it is discounted (shown as savings). */
  compareAtPaise?: number | null;
  /** Customisation surcharge on top of the base price (undefined on bags saved before this existed). */
  extrasPaise?: number;
  quantity: number;
  /** How many of this product can be ordered in total (stock, capped at MAX_PER_ORDER). */
  maxQuantity?: number;
  /** Set when the product has sold out or been withdrawn since it was added. */
  unavailable?: boolean;
  customization: Customization | null;
  summary: CustomizationSummary | null;
}

interface AddOptions {
  quantity?: number;
  customization?: Customization | null;
  unitPaise?: number;
  summary?: CustomizationSummary | null;
}

export interface AddResult {
  added: number;
  requested: number;
  limit: number;
}

interface StockRow {
  id: number;
  name: string;
  available: boolean;
  inStock: boolean;
  maxQuantity: number;
  pricePaise: number;
  compareAtPaise: number | null;
}

interface CartValue {
  items: BagItem[];
  count: number;
  subtotal: number;
  /** How much less than the MRP the bag costs (discounted products only). */
  mrpSavings: number;
  /** True when something in the bag can't be ordered as it stands (sold out). */
  blocked: boolean;
  /** Messages about changes the latest stock check made to the bag. */
  notices: string[];
  dismissNotices: () => void;
  add: (product: Product, options?: AddOptions) => AddResult;
  setQuantity: (key: string, quantity: number) => void;
  remove: (key: string) => void;
  clear: () => void;
  /** Re-check stock and prices with the server (skipped if checked in the last few seconds unless forced). */
  refresh: (force?: boolean) => Promise<void>;
  inBag: (productId: number) => number;
  limitFor: (productId: number) => number;
  open: boolean;
  setOpen: (open: boolean) => void;
}

const CartContext = createContext<CartValue | null>(null);

function load(): BagItem[] {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(KEY) || '[]');
    return Array.isArray(parsed) ? (parsed as BagItem[]) : [];
  } catch {
    return [];
  }
}

const lineKey = (productId: number, customization: Customization | null) =>
  `${productId}:${customization ? JSON.stringify(customization) : ''}`;

const totalFor = (items: BagItem[], productId: number, exceptKey?: string) =>
  items.reduce((n, i) => (i.productId === productId && i.key !== exceptKey ? n + i.quantity : n), 0);

/**
 * The bag lives in the browser for speed. Stock and prices shown here are re-checked with the
 * server whenever the bag or checkout opens, and the server re-checks everything at order time.
 */
export function CartProvider({ children }: { children: ReactNode }) {
  const toast = useToast();
  const [items, setItems] = useState<BagItem[]>(load);
  const [open, setOpen] = useState(false);
  const [notices, setNotices] = useState<string[]>([]);
  const lastRefresh = useRef(0);
  const itemsRef = useRef(items);
  itemsRef.current = items;

  useEffect(() => {
    try {
      localStorage.setItem(KEY, JSON.stringify(items));
    } catch {
      // storage unavailable (private mode); the bag still works for this visit
    }
  }, [items]);

  const limitFor = useCallback(
    (productId: number) => itemsRef.current.find((i) => i.productId === productId)?.maxQuantity ?? MAX_PER_ORDER,
    [],
  );
  const inBag = useCallback((productId: number) => totalFor(itemsRef.current, productId), []);

  const add = useCallback(
    (product: Product, { quantity = 1, customization = null, unitPaise, summary = null }: AddOptions = {}): AddResult => {
      const limit = Math.min(product.maxQuantity ?? MAX_PER_ORDER, MAX_PER_ORDER);
      const already = totalFor(itemsRef.current, product.id);
      const added = Math.max(0, Math.min(quantity, limit - already));

      if (added === 0) {
        if (limit === 0) toast(`Sorry, ${product.name} is sold out.`, 'error');
        else if (limit < MAX_PER_ORDER) toast(`Only ${limit} available, and all ${limit} are already in your bag.`, 'error');
        else toast(`You can order up to ${MAX_PER_ORDER} of ${product.name} at a time.`, 'error');
        return { added, requested: quantity, limit };
      }
      if (added < quantity) {
        toast(`Only ${limit} available, so we added ${added}${already ? ` (you already had ${already})` : ''}.`);
      }

      const key = lineKey(product.id, customization);
      const unit = unitPaise ?? product.pricePaise;
      setItems((prev) => {
        const next = prev.map((i) => (i.productId === product.id ? { ...i, maxQuantity: limit, unavailable: false } : i));
        if (next.some((i) => i.key === key)) {
          return next.map((i) => (i.key === key ? { ...i, quantity: i.quantity + added } : i));
        }
        return [
          ...next,
          {
            key,
            productId: product.id,
            slug: product.slug,
            name: product.name,
            art: product.art,
            palette: product.palette,
            imageUrl: product.imageUrl,
            unitPaise: unit,
            compareAtPaise: product.compareAtPaise,
            extrasPaise: unit - product.pricePaise,
            quantity: added,
            maxQuantity: limit,
            customization,
            summary,
          },
        ];
      });
      setOpen(true);
      return { added, requested: quantity, limit };
    },
    [toast],
  );

  const setQuantity = useCallback(
    (key: string, quantity: number) => {
      const line = itemsRef.current.find((i) => i.key === key);
      if (!line) return;
      if (quantity <= 0) {
        setItems((prev) => prev.filter((i) => i.key !== key));
        return;
      }
      const limit = line.maxQuantity ?? MAX_PER_ORDER;
      const room = limit - totalFor(itemsRef.current, line.productId, key);
      if (quantity > room) {
        toast(limit < MAX_PER_ORDER ? `Only ${limit} of ${line.name} available.` : `You can order up to ${MAX_PER_ORDER} at a time.`);
        quantity = room;
      }
      if (quantity <= 0) return;
      setItems((prev) => prev.map((i) => (i.key === key ? { ...i, quantity } : i)));
    },
    [toast],
  );

  const remove = useCallback((key: string) => setItems((prev) => prev.filter((i) => i.key !== key)), []);
  const clear = useCallback(() => {
    setItems([]);
    setNotices([]);
  }, []);
  const dismissNotices = useCallback(() => setNotices([]), []);

  const refresh = useCallback(async (force = false) => {
    const current = itemsRef.current;
    if (current.length === 0 || (!force && Date.now() - lastRefresh.current < 5000)) return;
    lastRefresh.current = Date.now();
    const ids = [...new Set(current.map((i) => i.productId))].slice(0, 30);
    let rows: StockRow[];
    try {
      rows = (await api.get<{ products: StockRow[] }>(`/stock?ids=${ids.join(',')}`)).products;
    } catch {
      return; // offline or server busy: keep the bag as is; checkout re-checks anyway
    }
    const byId = new Map(rows.map((r) => [r.id, r]));
    const messages: string[] = [];
    const remaining = new Map<number, number>();

    // Computed from the latest bag (not inside a state updater, which React runs later),
    // so the messages below describe exactly what changed.
    const next = itemsRef.current
      .map((line) => {
        const row = byId.get(line.productId);
        if (!row || !row.inStock) {
          if (!line.unavailable) messages.push(`${line.name} has sold out. Please remove it to check out.`);
          return { ...line, unavailable: true, maxQuantity: 0 };
        }
        const unitPaise =
          line.customization === null ? row.pricePaise
          : line.extrasPaise !== undefined ? row.pricePaise + line.extrasPaise
          : line.unitPaise;
        if (unitPaise !== line.unitPaise) messages.push(`${line.name} is now ${formatPrice(unitPaise)}.`);
        // Share the available quantity across lines of the same product (e.g. two candle designs).
        const left = remaining.get(line.productId) ?? row.maxQuantity;
        const quantity = Math.min(line.quantity, left);
        remaining.set(line.productId, left - quantity);
        if (quantity < line.quantity) {
          messages.push(`Only ${row.maxQuantity} of ${line.name} available, so we updated your bag.`);
        }
        return { ...line, unitPaise, compareAtPaise: row.compareAtPaise, quantity, maxQuantity: row.maxQuantity, unavailable: false };
      })
      .filter((line) => line.unavailable || line.quantity > 0);

    setItems(next);
    if (messages.length) setNotices([...new Set(messages)]);
  }, []);

  // Check once when the shop opens with something already in the bag.
  useEffect(() => {
    void refresh(true);
  }, [refresh]);

  const value = useMemo<CartValue>(() => {
    const live = items.filter((i) => !i.unavailable);
    const count = items.reduce((n, i) => n + i.quantity, 0);
    const subtotal = live.reduce((n, i) => n + i.unitPaise * i.quantity, 0);
    const blocked = items.some((i) => i.unavailable);
    // MRP minus selling price, for discounted products (candle options are priced the same either way).
    const mrpSavings = live.reduce((n, i) => {
      const base = i.unitPaise - (i.extrasPaise ?? 0);
      return i.compareAtPaise && i.compareAtPaise > base ? n + (i.compareAtPaise - base) * i.quantity : n;
    }, 0);
    return { items, count, subtotal, mrpSavings, blocked, notices, dismissNotices, add, setQuantity, remove, clear, refresh, inBag, limitFor, open, setOpen };
  }, [items, notices, dismissNotices, add, setQuantity, remove, clear, refresh, inBag, limitFor, open]);

  return <CartContext.Provider value={value}>{children}</CartContext.Provider>;
}

export function useCart(): CartValue {
  const ctx = useContext(CartContext);
  if (!ctx) throw new Error('useCart must be used inside <CartProvider>');
  return ctx;
}
