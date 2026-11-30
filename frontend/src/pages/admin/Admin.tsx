import { useEffect, useRef, useState, type ChangeEvent, type DragEvent, type FormEvent, type InputHTMLAttributes } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { api, ApiError } from '../../api';
import ProductArt from '../../components/ProductArt';
import { paymentLabel } from '../../components/Payment';
import { Price } from '../../components/Price';
import { Photo } from '../../components/ProductCard';
import { PhotoViewer, ReviewCard } from '../../components/Reviews';
import { useToast } from '../../context/ToastContext';
import { STATUS_LABEL, formatDate, formatDateTime, formatPrice } from '../../format';
import { STATES } from '../../india';
import type {
  AdminCoupon, AdminOrder, AdminProduct, AdminReview, AdminStats, ArtKind, CheckoutSettings, InvoiceSettings, OrderStatus, Palette,
  ReviewStatus, StockMovement, StorefrontSettings, SupportSettings,
} from '../../types';
import { invalidateApiCache, useApi } from '../../useApi';
import { usePincode } from '../../usePincode';

const ARTS: ArtKind[] = ['tray', 'coaster', 'vase', 'bookend', 'bowl', 'jar', 'pillar', 'cube', 'diya', 'taper', 'handi', 'matka', 'kulhad', 'tawa', 'platter'];

function Overview() {
  const { data, error } = useApi<AdminStats>('/admin/stats');
  if (error) return <p className="form-error">{error.message}</p>;
  if (!data) return <p className="hint">Loading…</p>;
  const maxRevenue = Math.max(1, ...data.byCategory.map((c) => c.revenuePaise));

  return (
    <div className="stack-lg">
      <div className="tiles">
        <div className="tile"><small>Revenue</small><strong>{formatPrice(data.revenuePaise)}</strong></div>
        <div className="tile"><small>Orders</small><strong>{data.orders}</strong></div>
        <div className="tile"><small>To fulfil</small><strong>{data.pendingOrders}</strong></div>
        <div className="tile"><small>Customers</small><strong>{data.customers}</strong></div>
      </div>
      <div className="two-col two-col--even">
        <div className="panel">
          <h3>Revenue by collection</h3>
          <ul className="bars">
            {data.byCategory.map((c) => (
              <li key={c.name}>
                <span>{c.name}</span>
                <span className="bars__track"><span style={{ width: `${(c.revenuePaise / maxRevenue) * 100}%` }} /></span>
                <span>{formatPrice(c.revenuePaise)}</span>
              </li>
            ))}
          </ul>
        </div>
        <div className="panel">
          <h3>Low stock</h3>
          {data.lowStock.length === 0 ? (
            <p className="hint">Everything is well stocked.</p>
          ) : (
            <ul className="order-items">
              {data.lowStock.map((p) => (
                <li key={p.id} className="row-between">
                  <span>{p.name}</span>
                  <span className={p.stock === 0 ? 'status status--cancelled' : 'status status--placed'}>{p.stock} left</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}

interface ProductForm {
  id?: number;
  /** Stock when the editor opened; the server refuses the save if an order changed it meanwhile. */
  originalStock?: number;
  categorySlug: string;
  name: string;
  slug: string;
  short: string;
  description: string;
  /** Selling price (₹). */
  price: string;
  /** MRP before discount (₹); empty when not discounted. */
  compareAt: string;
  /** Discount in % off the MRP, kept in step with the two prices. */
  discount: string;
  stock: string;
  material: string;
  dimensions: string;
  care: string;
  art: ArtKind;
  palette: Palette;
  images: string[];
  badge: string;
  customizable: boolean;
  featured: boolean;
  isActive: boolean;
}

type TextField = Exclude<{ [K in keyof ProductForm]-?: ProductForm[K] extends string ? K : never }[keyof ProductForm], 'art'>;
type BoolField = 'customizable' | 'featured' | 'isActive';

const EMPTY: ProductForm = {
  categorySlug: 'shila', name: '', slug: '', short: '', description: '', price: '', compareAt: '', discount: '', stock: '10',
  material: '', dimensions: '', care: '', art: 'tray', palette: ['#efe6da', '#c46a45', '#5a6b55'],
  images: [], badge: '', customizable: false, featured: false, isActive: true,
};

const MAX_PHOTOS = 8;
const MAX_PHOTO_MB = 10;
const PHOTO_TYPES = ['image/jpeg', 'image/png', 'image/webp'];

/** Upload from the device (drag and drop or browse), paste a link, reorder and remove. */
function PhotoManager({ images, onChange }: { images: string[]; onChange: (update: (prev: string[]) => string[]) => void }) {
  const toast = useToast();
  const fileInput = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(0);
  const [dragging, setDragging] = useState(false);
  const [link, setLink] = useState('');
  const room = MAX_PHOTOS - images.length - uploading;

  const uploadFiles = async (files: File[]) => {
    if (files.length > room) toast(`A product can have up to ${MAX_PHOTOS} photos`, 'error');
    for (const file of files.slice(0, Math.max(0, room))) {
      if (!PHOTO_TYPES.includes(file.type)) {
        toast(`${file.name}: please use a JPEG, PNG or WebP photo`, 'error');
        continue;
      }
      if (file.size > MAX_PHOTO_MB * 1024 * 1024) {
        toast(`${file.name} is larger than ${MAX_PHOTO_MB} MB`, 'error');
        continue;
      }
      setUploading((n) => n + 1);
      try {
        const { url } = await api.upload<{ url: string }>('/admin/uploads', file);
        onChange((prev) => [...prev, url]);
      } catch (err) {
        toast(`${file.name}: ${err instanceof Error ? err.message : 'upload failed'}`, 'error');
      } finally {
        setUploading((n) => n - 1);
      }
    }
  };

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDragging(false);
    void uploadFiles(Array.from(e.dataTransfer.files));
  };

  const addLink = () => {
    const url = link.trim();
    if (!/^https:\/\/[^\s"'<>()]+$/.test(url)) {
      toast('Paste a full link starting with https://', 'error');
      return;
    }
    onChange((prev) => (prev.includes(url) || prev.length >= MAX_PHOTOS ? prev : [...prev, url]));
    setLink('');
  };

  const move = (from: number, to: number) =>
    onChange((prev) => {
      const next = [...prev];
      const [item] = next.splice(from, 1);
      if (item !== undefined) next.splice(to, 0, item);
      return next;
    });

  return (
    <div className="photos">
      <div className="photos__head">
        <span>Photos</span>
        <small>{images.length}/{MAX_PHOTOS} · first photo is the cover</small>
      </div>
      <ul className="photos__grid">
        {images.map((src, i) => (
          <li key={src} className="photos__item">
            <Photo src={src} alt={`Photo ${i + 1}`} size="thumb" />
            {i === 0 && <span className="photos__cover">Cover</span>}
            <div className="photos__tools">
              {i > 0 && <button type="button" onClick={() => move(i, i - 1)} aria-label="Move earlier">←</button>}
              {i < images.length - 1 && <button type="button" onClick={() => move(i, i + 1)} aria-label="Move later">→</button>}
              {i > 0 && <button type="button" onClick={() => move(i, 0)} title="Make cover">★</button>}
              <button type="button" onClick={() => onChange((prev) => prev.filter((x) => x !== src))} aria-label="Remove photo">✕</button>
            </div>
          </li>
        ))}
        {Array.from({ length: uploading }, (_, i) => (
          <li key={`up-${i}`} className="photos__item photos__item--loading"><span className="spinner" /></li>
        ))}
        {room > 0 && (
          <li>
            <button
              type="button"
              className={`photos__drop ${dragging ? 'is-dragging' : ''}`}
              onClick={() => fileInput.current?.click()}
              onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
            >
              <strong>+ Add photos</strong>
              <small>Drop here or browse</small>
            </button>
          </li>
        )}
      </ul>
      <input
        ref={fileInput}
        type="file"
        accept={PHOTO_TYPES.join(',')}
        multiple
        hidden
        onChange={(e) => {
          void uploadFiles(Array.from(e.target.files ?? []));
          e.target.value = '';
        }}
      />
      <div className="photos__link">
        <input className="input" placeholder="Or paste a photo link (https://…)" value={link} maxLength={500}
          onChange={(e) => setLink(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); addLink(); } }} />
        <button type="button" className="btn btn--ghost btn--small" onClick={addLink} disabled={!link.trim() || room <= 0}>Add link</button>
      </div>
      <p className="hint">JPEG, PNG or WebP, up to {MAX_PHOTO_MB} MB each. Photos are resized, optimised and stripped of location data automatically.</p>
    </div>
  );
}

const slugify = (s: string) => s.toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 80);

const REASON: Record<StockMovement['reason'], (m: StockMovement) => string> = {
  initial: (m) => m.note || 'Opening stock',
  order: (m) => `Sold${m.orderId ? ` · ${m.orderId}` : ''}`,
  cancel: (m) => `Returned${m.orderId ? ` · ${m.orderId} cancelled` : ''}`,
  adjust: (m) => `Edited${m.by ? ` by ${m.by}` : ''}`,
};

/** Why this product's stock is what it is: the latest sales, returns and edits. */
function StockHistory({ productId }: { productId: number }) {
  const { data, error } = useApi<{ movements: StockMovement[] }>(`/admin/products/${productId}/stock-history`);
  if (error) return <p className="form-error">{error.message}</p>;
  if (!data) return null;
  return (
    <details className="stock-history" open={data.movements.length > 0 && data.movements.length <= 6}>
      <summary>Stock history ({data.movements.length === 30 ? 'latest 30' : data.movements.length})</summary>
      {data.movements.length === 0 ? (
        <p className="hint">No stock changes yet.</p>
      ) : (
        <table className="table table--compact">
          <thead><tr><th>When</th><th>Change</th><th>Why</th><th>Stock after</th></tr></thead>
          <tbody>
            {data.movements.map((m, i) => (
              <tr key={i}>
                <td>{formatDateTime(m.at)}</td>
                <td className={m.change > 0 ? 'delta delta--up' : 'delta delta--down'}>{m.change > 0 ? `+${m.change}` : `−${-m.change}`}</td>
                <td>{REASON[m.reason](m)}</td>
                <td>{m.stockAfter}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </details>
  );
}

const toNumber = (v: string) => (v.trim() === '' ? NaN : Number(v));

/**
 * MRP, discount and selling price stay in step: type an MRP and a discount and the selling price
 * is worked out (rounded to the rupee), or type both prices and the discount is shown.
 */
function PriceFields({ f, setF, error }: {
  f: ProductForm;
  setF: (update: (s: ProductForm) => ProductForm) => void;
  error: ApiError | null;
}) {
  const percentFrom = (mrp: number, price: number) =>
    mrp > 0 && price > 0 && mrp > price ? String(Math.floor(((mrp - price) / mrp) * 100)) : '';

  const setPrice = (price: string) => setF((s) => ({ ...s, price, discount: percentFrom(toNumber(s.compareAt), toNumber(price)) }));
  const setMrp = (compareAt: string) => setF((s) => {
    const mrp = toNumber(compareAt);
    const d = toNumber(s.discount);
    // With a discount already chosen, a new MRP moves the selling price; otherwise the discount follows.
    if (mrp > 0 && d > 0 && d < 100) return { ...s, compareAt, price: String(Math.round(mrp * (100 - d) / 100)) };
    return { ...s, compareAt, discount: percentFrom(mrp, toNumber(s.price)) };
  });
  const setDiscount = (discount: string) => setF((s) => {
    const d = toNumber(discount);
    if (!(d > 0 && d < 100)) return { ...s, discount, ...(discount.trim() === '' && { compareAt: '' }) };
    // No MRP yet: today's price becomes the MRP, and the discount comes off it.
    const mrp = toNumber(s.compareAt) > 0 ? toNumber(s.compareAt) : toNumber(s.price);
    if (!(mrp > 0)) return { ...s, discount };
    return { ...s, discount, compareAt: String(mrp), price: String(Math.round(mrp * (100 - d) / 100)) };
  });

  const price = toNumber(f.price);
  const mrp = toNumber(f.compareAt);
  const mrpError = error?.fieldError('compareAtPaise');
  const priceError = error?.fieldError('pricePaise');
  return (
    <div className="span-2 price-fields">
      <div className="price-fields__grid">
        <label className="field">
          <span>MRP (₹) <em className="optional">for a discount</em></span>
          <input className={`input ${mrpError ? 'input--error' : ''}`} type="number" min={1} step="1" value={f.compareAt}
            placeholder="e.g. 1499" onChange={(e) => setMrp(e.target.value)} />
        </label>
        <label className="field">
          <span>Discount (%)</span>
          <input className="input" type="number" min={1} max={90} step="1" value={f.discount} placeholder="e.g. 20"
            onChange={(e) => setDiscount(e.target.value)} />
        </label>
        <label className="field">
          <span>Selling price (₹)</span>
          <input className={`input ${priceError ? 'input--error' : ''}`} type="number" min={1} step="1" required value={f.price}
            onChange={(e) => setPrice(e.target.value)} />
        </label>
      </div>
      {(mrpError || priceError) && <small className="field__error">{mrpError ?? priceError}</small>}
      {price > 0 && (
        <p className="hint price-fields__preview">
          Shoppers see:{' '}
          <Price pricePaise={price * 100} compareAtPaise={mrp > price ? mrp * 100 : null}
            discountPercent={mrp > price ? Math.floor(((mrp - price) / mrp) * 100) : 0} />
          {!(mrp > price) && ' (no discount: add an MRP above the selling price to show one)'}
        </p>
      )}
    </div>
  );
}

function ProductEditor({ initial, onDone }: { initial: ProductForm; onDone: (saved: boolean) => void }) {
  const toast = useToast();
  const [f, setF] = useState<ProductForm>(initial);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);

  const setText = (k: TextField) => (e: ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
    setF((s) => ({ ...s, [k]: e.target.value }));
  const setBool = (k: BoolField) => (e: ChangeEvent<HTMLInputElement>) => setF((s) => ({ ...s, [k]: e.target.checked }));
  const setColour = (i: number, colour: string) =>
    setF((s) => ({ ...s, palette: s.palette.map((x, j) => (j === i ? colour : x)) as Palette }));
  const fe = (k: string) => error?.fieldError(k);

  const save = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const body = {
      categorySlug: f.categorySlug, name: f.name, slug: f.slug || slugify(f.name), short: f.short,
      description: f.description, pricePaise: Math.round(Number(f.price) * 100),
      compareAtPaise: f.compareAt ? Math.round(Number(f.compareAt) * 100) : null, stock: Number(f.stock),
      material: f.material, dimensions: f.dimensions, care: f.care, art: f.art, palette: f.palette,
      images: f.images, badge: f.badge || null, customizable: f.customizable, featured: f.featured, isActive: f.isActive,
      ...(f.originalStock !== undefined && { expectedStock: f.originalStock }),
    };
    try {
      if (f.id) await api.put(`/admin/products/${f.id}`, body);
      else await api.post('/admin/products', body);
      invalidateApiCache('/products');
      invalidateApiCache('/categories');
      toast(f.id ? 'Product updated' : 'Product created', 'success');
      onDone(true);
    } catch (err) {
      const apiError = err instanceof ApiError ? err : new ApiError(0, null);
      setError(apiError);
      setBusy(false);
      // An order changed the stock while this was open: load the real number so the next save is deliberate.
      if (f.id && apiError.fieldError('stock')) {
        const fresh = (await api.get<{ products: AdminProduct[] }>('/admin/products')).products.find((x) => x.id === f.id);
        if (fresh) setF((s) => ({ ...s, originalStock: fresh.stock }));
      }
    }
  };

  const input = (k: TextField, label: string, props: InputHTMLAttributes<HTMLInputElement> = {}) => (
    <label className="field">
      <span>{label}</span>
      <input className={`input ${fe(k) ? 'input--error' : ''}`} value={f[k]} onChange={setText(k)} {...props} />
      {fe(k) && <small className="field__error">{fe(k)}</small>}
    </label>
  );

  return (
    <form className="panel editor" onSubmit={save}>
      <div className="row-between">
        <h3>{f.id ? `Edit ${initial.name}` : 'New product'}</h3>
        <button type="button" className="icon-btn" onClick={() => onDone(false)} aria-label="Close editor">✕</button>
      </div>
      <div className="editor__grid">
        <div className="editor__preview">
          {f.images[0] ? <Photo src={f.images[0]} alt="" size="large" /> : <ProductArt art={f.art} palette={f.palette} seed={f.slug || f.name || 'new'} />}
          <p className="hint">{f.images.length ? 'Cover photo' : 'No photos yet: the illustration is shown instead.'}</p>
          <div className="swatches">
            {f.palette.map((c, i) => (
              <label key={i} className="swatch swatch--picker" title={`Colour ${i + 1}`}>
                <input type="color" value={c} onChange={(e) => setColour(i, e.target.value)} />
                <span style={{ background: c }} />
              </label>
            ))}
          </div>
        </div>
        <div className="form-grid">
          <label className="field">
            <span>Collection</span>
            <select className="input" value={f.categorySlug} onChange={setText('categorySlug')}>
              <option value="shila">Shila · Jesmonite</option>
              <option value="lau">Lau · Candles</option>
              <option value="mrittika">Mrittika · Mitti</option>
            </select>
          </label>
          <label className="field">
            <span>Illustration</span>
            <select className="input" value={f.art} onChange={(e) => setF((s) => ({ ...s, art: e.target.value as ArtKind }))}>
              {ARTS.map((a) => <option key={a}>{a}</option>)}
            </select>
          </label>
          {input('name', 'Name', { required: true, maxLength: 80 })}
          {input('slug', 'URL slug', { placeholder: slugify(f.name) || 'auto from name', maxLength: 80 })}
          <PriceFields f={f} setF={setF} error={error} />
          {input('stock', f.originalStock !== undefined && String(f.originalStock) !== f.stock ? `Stock (now ${f.originalStock} in the shop)` : 'Stock', { type: 'number', min: 0, step: '1', required: true })}
          {input('badge', 'Badge', { maxLength: 24, placeholder: 'New, Bestseller…' })}
          <div className="span-2">{input('short', 'Short line', { required: true, maxLength: 140 })}</div>
          <label className="field span-2">
            <span>Description</span>
            <textarea className="input" rows={3} value={f.description} onChange={setText('description')} required maxLength={2000} />
          </label>
          {input('material', 'Material', { maxLength: 120 })}
          {input('dimensions', 'Size', { maxLength: 120 })}
          <div className="span-2">{input('care', 'Care', { maxLength: 300 })}</div>
          <div className="span-2">
            <PhotoManager images={f.images} onChange={(update) => setF((s) => ({ ...s, images: update(s.images) }))} />
          </div>
          <div className="span-2 checks">
            <label className="check"><input type="checkbox" checked={f.featured} onChange={setBool('featured')} /> Featured</label>
            <label className="check"><input type="checkbox" checked={f.customizable} onChange={setBool('customizable')} /> Candle customiser</label>
            <label className="check"><input type="checkbox" checked={f.isActive} onChange={setBool('isActive')} /> Visible in shop</label>
          </div>
          {f.id && <div className="span-2"><StockHistory productId={f.id} /></div>}
        </div>
      </div>
      {error && <p className="form-error" role="alert">{error.message}</p>}
      <div className="row-end">
        <button type="button" className="btn btn--ghost" onClick={() => onDone(false)}>Cancel</button>
        <button className="btn btn--primary" disabled={busy}>{busy ? 'Saving…' : 'Save product'}</button>
      </div>
    </form>
  );
}

const toForm = (p: AdminProduct): ProductForm => ({
  id: p.id, categorySlug: p.category.slug, name: p.name, slug: p.slug, short: p.short, description: p.description,
  price: String(p.pricePaise / 100), compareAt: p.compareAtPaise ? String(p.compareAtPaise / 100) : '',
  discount: p.discountPercent ? String(p.discountPercent) : '', stock: String(p.stock),
  material: p.material, dimensions: p.dimensions, care: p.care, art: p.art, palette: p.palette, images: p.images ?? [],
  badge: p.badge ?? '', customizable: p.customizable, featured: p.featured, isActive: p.isActive, originalStock: p.stock,
});

function Products() {
  const { data, error, reload } = useApi<{ products: AdminProduct[] }>('/admin/products');
  const [editing, setEditing] = useState<ProductForm | null>(null);
  const toast = useToast();

  const archive = async (p: AdminProduct) => {
    if (!window.confirm(`Hide “${p.name}” from the shop? Past orders keep their record.`)) return;
    try {
      await api.del(`/admin/products/${p.id}`);
      invalidateApiCache('/products');
      toast('Product hidden');
      reload();
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Could not hide product', 'error');
    }
  };

  if (editing) {
    return <ProductEditor initial={editing} onDone={(saved) => { setEditing(null); if (saved) reload(); }} />;
  }

  return (
    <div className="stack">
      <div className="row-between">
        <p className="hint">{data ? `${data.products.length} products` : 'Loading…'}</p>
        <button className="btn btn--primary btn--small" onClick={() => setEditing(EMPTY)}>+ New product</button>
      </div>
      {error && <p className="form-error">{error.message}</p>}
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr><th>Product</th><th>Collection</th><th>Price</th><th>Stock</th><th>Status</th><th /></tr>
          </thead>
          <tbody>
            {data?.products.map((p) => (
              <tr key={p.id} className={p.isActive ? '' : 'is-muted'}>
                <td>
                  <div className="table__product">
                    {p.imageUrl ? <Photo src={p.imageUrl} alt="" size="thumb" /> : <ProductArt art={p.art} palette={p.palette} seed={p.slug} />}
                    <span>{p.name}</span>
                  </div>
                </td>
                <td>{p.category.name}</td>
                <td><Price pricePaise={p.pricePaise} compareAtPaise={p.compareAtPaise} discountPercent={p.discountPercent} /></td>
                <td className={p.stock <= 5 ? 'warn' : ''}>{p.stock}</td>
                <td>{p.isActive ? 'Live' : 'Hidden'}</td>
                <td className="table__actions">
                  <button className="link-btn" onClick={() => setEditing(toForm(p))}>Edit</button>
                  {p.isActive && <button className="link-btn" onClick={() => archive(p)}>Hide</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

const STATUS_FILTERS: (OrderStatus | '')[] = ['', 'placed', 'confirmed', 'shipped', 'delivered', 'cancelled'];

function Orders() {
  const [status, setStatus] = useState<OrderStatus | ''>('');
  const { data, error, reload } = useApi<{ orders: AdminOrder[] }>(`/admin/orders${status ? `?status=${status}` : ''}`);
  const toast = useToast();
  const navigate = useNavigate();
  const [busyId, setBusyId] = useState<string | null>(null);

  const move = async (order: AdminOrder, next: OrderStatus) => {
    if (next === 'shipped') {
      navigate(`/admin/orders/${order.id}?ship=1`); // courier and tracking number are entered there
      return;
    }
    if (next === 'cancelled' && !window.confirm(`Cancel ${order.id}? Stock will be returned.`)) return;
    setBusyId(order.id);
    try {
      await api.patch(`/admin/orders/${order.id}`, { status: next });
      invalidateApiCache('/admin');
      toast(`${order.id} marked ${STATUS_LABEL[next].toLowerCase()}`, 'success');
      reload();
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Could not update order', 'error');
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="stack">
      <div className="pills">
        {STATUS_FILTERS.map((s) => (
          <button key={s || 'all'} className={`pill ${status === s ? 'is-active' : ''}`} onClick={() => setStatus(s)}>
            {s ? STATUS_LABEL[s] : 'All'}
          </button>
        ))}
      </div>
      {error && <p className="form-error">{error.message}</p>}
      {data?.orders.length === 0 && <p className="hint">No orders here yet.</p>}
      {data && data.orders.length > 0 && <p className="hint">Click an order to see everything about it.</p>}
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr><th>Order</th><th>Customer</th><th>Items</th><th>Total</th><th>Status</th><th>Actions</th></tr>
          </thead>
          <tbody>
            {data?.orders.map((o) => (
              <tr key={o.id} className="is-clickable" onClick={() => navigate(`/admin/orders/${o.id}`)}>
                <td>
                  <Link to={`/admin/orders/${o.id}`} onClick={(e) => e.stopPropagation()}><strong>{o.id}</strong></Link>
                  <br /><small>{formatDate(o.createdAt)}</small>
                </td>
                <td>{o.shipping.name}<br /><small>{o.customerEmail} · {o.shipping.phone}<br />{o.shipping.city}, {o.shipping.pincode}</small></td>
                <td>
                  {o.items.map((i, k) => (
                    <div key={k}>
                      {i.name} × {i.quantity}
                      {i.customization && <small><br />{i.customization.scent} · {i.customization.waxColour}{i.customization.label ? ` · “${i.customization.label}”` : ''}</small>}
                    </div>
                  ))}
                </td>
                <td>
                  {formatPrice(o.totalPaise)}
                  <br />
                  <small className={o.paymentMethod === 'upi' && !o.payment.paidAt && o.status !== 'cancelled' ? 'pay-flag' : ''}>
                    {paymentLabel(o)}
                  </small>
                </td>
                <td><span className={`status status--${o.status}`}>{STATUS_LABEL[o.status]}</span></td>
                <td className="table__actions" onClick={(e) => e.stopPropagation()}>
                  <Link to={`/admin/orders/${o.id}`} className="btn btn--small btn--ghost">View</Link>
                  {o.next.map((n) => (
                    <button key={n} className={`btn btn--small ${n === 'cancelled' ? 'btn--ghost' : ''}`} disabled={busyId === o.id} onClick={() => move(o, n)}>
                      {n === 'cancelled' ? 'Cancel' : `Mark ${STATUS_LABEL[n].toLowerCase()}`}
                    </button>
                  ))}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

const SETTINGS_FIELDS: [keyof InvoiceSettings, string, InputHTMLAttributes<HTMLInputElement>][] = [
  ['businessName', 'Business name', { required: true, maxLength: 80 }],
  ['legalName', 'Registered / legal name (if different)', { maxLength: 120 }],
  ['addressLine1', 'Address', { maxLength: 120, autoComplete: 'address-line1' }],
  ['addressLine2', 'Address line 2', { maxLength: 120, autoComplete: 'address-line2' }],
];

interface ReviewList {
  reviews: AdminReview[];
  summary: { average: number | null; published: number; hidden: number };
}

const REVIEW_FILTERS: { id: '' | ReviewStatus; label: string }[] = [
  { id: '', label: 'All' },
  { id: 'published', label: 'On the shop' },
  { id: 'hidden', label: 'Hidden' },
];

function Reviews() {
  const [status, setStatus] = useState<'' | ReviewStatus>('');
  const { data, error, reload } = useApi<ReviewList>(`/admin/reviews${status ? `?status=${status}` : ''}`);
  const [viewer, setViewer] = useState<{ photos: string[]; start: number } | null>(null);

  return (
    <div className="stack">
      {data && (
        <div className="tiles tiles--3">
          <div className="tile"><small>Average rating</small><strong>{data.summary.average?.toFixed(1) ?? '–'}</strong></div>
          <div className="tile"><small>On the shop</small><strong>{data.summary.published}</strong></div>
          <div className="tile"><small>Hidden</small><strong>{data.summary.hidden}</strong></div>
        </div>
      )}
      <div className="pills">
        {REVIEW_FILTERS.map((f) => (
          <button key={f.id || 'all'} className={`pill ${status === f.id ? 'is-active' : ''}`} onClick={() => setStatus(f.id)}>{f.label}</button>
        ))}
      </div>
      <p className="hint">
        Reviews go live as soon as a verified buyer posts them. Reply to thank people or to explain how you put a
        problem right. Hide a review only if it is abusive, spam or shares personal details: hiding honest negative
        reviews misleads shoppers and can count as an unfair trade practice.
      </p>
      {error && <p className="form-error">{error.message}</p>}
      {data?.reviews.length === 0 && <p className="hint">No reviews here yet.</p>}
      <div className="admin-reviews">
        {data?.reviews.map((r) => (
          <AdminReviewCard key={r.id} review={r} onChanged={reload} onPhoto={(photos, start) => setViewer({ photos, start })} />
        ))}
      </div>
      {viewer && <PhotoViewer photos={viewer.photos} start={viewer.start} onClose={() => setViewer(null)} />}
    </div>
  );
}

function AdminReviewCard({ review, onChanged, onPhoto }: {
  review: AdminReview;
  onChanged: () => void;
  onPhoto: (photos: string[], start: number) => void;
}) {
  const toast = useToast();
  const [replying, setReplying] = useState(false);
  const [reply, setReply] = useState(review.reply?.body ?? '');
  const [busy, setBusy] = useState(false);
  const hidden = review.status === 'hidden';

  const save = async (body: { status?: ReviewStatus; reply?: string }, message: string) => {
    setBusy(true);
    try {
      await api.patch(`/admin/reviews/${review.id}`, body);
      invalidateApiCache('/admin/reviews');
      toast(message, 'success');
      setReplying(false);
      onChanged();
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Could not update the review', 'error');
    } finally {
      setBusy(false);
    }
  };

  const toggle = () => {
    if (!hidden && !window.confirm('Hide this review from the shop? The customer can still see it in their account.')) return;
    void save({ status: hidden ? 'published' : 'hidden' }, hidden ? 'Review is on the shop again' : 'Review hidden');
  };

  return (
    <article className={`panel admin-review ${hidden ? 'is-hidden' : ''}`}>
      <div className="row-between admin-review__head">
        <p>
          <Link to={`/product/${review.product.slug}#reviews`}><strong>{review.product.name}</strong></Link>
          <small>
            {review.customer.name} · {review.customer.email}
            {review.orderId && <> · <Link to={`/admin/orders/${review.orderId}`}>{review.orderId}</Link></>}
          </small>
        </p>
        {hidden && <span className="status status--cancelled">Hidden</span>}
      </div>
      <ReviewCard review={review} onPhoto={onPhoto} />
      {replying ? (
        <div className="admin-review__reply">
          <label className="field">
            <span>Public reply</span>
            <textarea className="input" rows={3} maxLength={1000} value={reply} autoFocus onChange={(e) => setReply(e.target.value)}
              placeholder="Thank them, or explain how you are putting it right. Everyone can read this." />
          </label>
          <div className="row-end">
            <button type="button" className="btn btn--ghost btn--small" onClick={() => { setReplying(false); setReply(review.reply?.body ?? ''); }}>Cancel</button>
            <button type="button" className="btn btn--primary btn--small" disabled={busy || !reply.trim()} onClick={() => save({ reply }, 'Reply posted')}>
              Post reply
            </button>
          </div>
        </div>
      ) : (
        <div className="row-end">
          <button type="button" className="btn btn--ghost btn--small" onClick={() => setReplying(true)}>{review.reply ? 'Edit reply' : 'Reply'}</button>
          {review.reply && (
            <button type="button" className="btn btn--ghost btn--small" disabled={busy} onClick={() => save({ reply: '' }, 'Reply removed')}>Remove reply</button>
          )}
          <button type="button" className="btn btn--small" disabled={busy} onClick={toggle}>{hidden ? 'Show on shop' : 'Hide'}</button>
        </div>
      )}
    </article>
  );
}

function Settings() {
  const invoice = useApi<{ settings: InvoiceSettings; missing: string[] }>('/admin/settings/invoice');
  const support = useApi<{ settings: SupportSettings; missing: string[] }>('/admin/settings/support');
  const checkout = useApi<{ settings: CheckoutSettings }>('/admin/settings/checkout');
  const storefront = useApi<{ settings: StorefrontSettings }>('/admin/settings/storefront');
  const error = invoice.error ?? support.error ?? checkout.error ?? storefront.error;
  if (error) return <p className="form-error">{error.message}</p>;
  if (!invoice.data || !support.data || !checkout.data || !storefront.data) return <p className="hint">Loading…</p>;
  return (
    <div className="stack-lg">
      <CheckoutSettingsForm initial={checkout.data.settings} />
      <StorefrontSettingsForm initial={storefront.data.settings} />
      <SupportSettingsForm initial={support.data.settings} initialMissing={support.data.missing} />
      <InvoiceSettingsForm initial={invoice.data.settings} initialMissing={invoice.data.missing} />
    </div>
  );
}

function SupportSettingsForm({ initial, initialMissing }: { initial: SupportSettings; initialMissing: string[] }) {
  const toast = useToast();
  const [f, setF] = useState({ ...initial, reportWithinDays: String(initial.reportWithinDays) });
  const [missing, setMissing] = useState(initialMissing);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const fe = (k: string) => error?.fieldError(k);

  const save = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await api.put<{ settings: SupportSettings; missing: string[] }>('/admin/settings/support', {
        ...f, reportWithinDays: Number(f.reportWithinDays),
      });
      setF({ ...r.settings, reportWithinDays: String(r.settings.reportWithinDays) });
      setMissing(r.missing);
      invalidateApiCache('/store');
      invalidateApiCache('/admin');
      toast('Customer care details saved', 'success');
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, null));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="panel settings" onSubmit={save} noValidate>
      <h3>Customer care</h3>
      <p className="hint">
        Shown on order pages, the <Link to="/refund-policy" target="_blank">returns policy</Link> and
        the <Link to="/privacy-policy" target="_blank">privacy policy</Link>. The business name, address, phone and
        email on those pages come from the invoice details below.
      </p>
      {missing.length > 0 && <p className="notice">Still missing before launch: {missing.join(', ')}.</p>}
      <div className="form-grid">
        <label className="field">
          <span>WhatsApp number</span>
          <input className={`input ${fe('whatsapp') ? 'input--error' : ''}`} value={f.whatsapp} inputMode="tel" maxLength={20}
            placeholder="98765 43210" onChange={(e) => setF({ ...f, whatsapp: e.target.value })} />
          {fe('whatsapp')
            ? <small className="field__error">{fe('whatsapp')}</small>
            : <small className="hint">Customers send unboxing videos and questions here.</small>}
        </label>
        <label className="field">
          <span>Days to report a problem</span>
          <input className={`input ${fe('reportWithinDays') ? 'input--error' : ''}`} type="number" min={1} max={30} step={1}
            value={f.reportWithinDays} onChange={(e) => setF({ ...f, reportWithinDays: e.target.value })} />
          {fe('reportWithinDays')
            ? <small className="field__error">{fe('reportWithinDays')}</small>
            : <small className="hint">After delivery. 2 days (48 hours) is common for fragile handmade pieces.</small>}
        </label>
        <label className="field span-2">
          <span>Grievance officer</span>
          <input className={`input ${fe('grievanceOfficer') ? 'input--error' : ''}`} value={f.grievanceOfficer} maxLength={80}
            placeholder="Full name" onChange={(e) => setF({ ...f, grievanceOfficer: e.target.value })} />
          <small className="hint">The person who handles complaints, usually you. Indian e-commerce rules require their name on the site.</small>
        </label>
      </div>
      {error && !error.fields.length && <p className="form-error">{error.message}</p>}
      <div className="row-end">
        <button className="btn btn--primary" disabled={busy}>{busy ? 'Saving…' : 'Save customer care'}</button>
      </div>
    </form>
  );
}

function InvoiceSettingsForm({ initial, initialMissing }: { initial: InvoiceSettings; initialMissing: string[] }) {
  const toast = useToast();
  const [f, setF] = useState<InvoiceSettings>(initial);
  const [missing, setMissing] = useState(initialMissing);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const pin = usePincode(f.pincode);

  // A recognised PIN fills in city and state, as at checkout.
  useEffect(() => {
    if (pin.status !== 'found') return;
    const { info } = pin;
    setF((s) => ({ ...s, state: info.states.includes(s.state) ? s.state : info.state, city: s.city || info.city }));
  }, [pin]);

  const set = (k: keyof InvoiceSettings) => (e: ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => {
    const value = k === 'pincode' ? e.target.value.replace(/\D/g, '') : e.target.value;
    setF((s) => ({ ...s, [k]: value }));
  };
  const fe = (k: string) => error?.fieldError(k);

  const save = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await api.put<{ settings: InvoiceSettings; missing: string[] }>('/admin/settings/invoice', f);
      setF(r.settings);
      setMissing(r.missing);
      invalidateApiCache('/admin');
      invalidateApiCache('/store');
      toast('Invoice details saved', 'success');
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, null));
    } finally {
      setBusy(false);
    }
  };

  const input = (k: keyof InvoiceSettings, label: string, props: InputHTMLAttributes<HTMLInputElement> = {}) => (
    <label className="field">
      <span>{label}</span>
      <input className={`input ${fe(k) ? 'input--error' : ''}`} value={f[k]} onChange={set(k)} {...props} />
      {fe(k) && <small className="field__error">{fe(k)}</small>}
    </label>
  );

  return (
    <form className="panel settings" onSubmit={save} noValidate>
      <h3>Invoice details</h3>
      <p className="hint">Printed on every new invoice. Invoices already issued keep the details they were created with.</p>
      {missing.length > 0 && <p className="notice">Still missing: {missing.join(', ')}.</p>}
      <div className="form-grid">
        {SETTINGS_FIELDS.map(([k, label, props]) => <div key={k} className="span-2">{input(k, label, props)}</div>)}
        {input('pincode', 'PIN code', { inputMode: 'numeric', maxLength: 6, autoComplete: 'postal-code' })}
        {input('city', 'City', { maxLength: 60, autoComplete: 'address-level2' })}
        <label className="field">
          <span>State</span>
          <select className={`input ${fe('state') ? 'input--error' : ''}`} value={f.state} onChange={set('state')}>
            <option value="">Select state</option>
            {STATES.map((st) => <option key={st}>{st}</option>)}
          </select>
          {fe('state') && <small className="field__error">{fe('state')}</small>}
        </label>
        {input('phone', 'Phone', { inputMode: 'tel', maxLength: 20, autoComplete: 'tel', placeholder: '+91 98765 43210' })}
        {input('email', 'Email', { type: 'email', maxLength: 254, autoComplete: 'email' })}
        {input('website', 'Website', { maxLength: 80, placeholder: 'roohandclay.in' })}
        <label className="field span-2">
          <span>Note printed at the bottom of invoices</span>
          <textarea className="input" rows={3} maxLength={300} value={f.invoiceNote} onChange={set('invoiceNote')}
            placeholder="e.g. Thank you for supporting handmade. Questions? Write to hello@roohandclay.in" />
        </label>
      </div>
      <p className="hint">
        GST: once you have a GSTIN, invoices will need GST details (HSN codes and tax rates per product). Ask your CA which
        apply to handmade candles, Jesmonite and clay, and we can add them.
      </p>
      {error && !error.fields.length && <p className="form-error">{error.message}</p>}
      <div className="row-end">
        <button className="btn btn--primary" disabled={busy}>{busy ? 'Saving…' : 'Save invoice details'}</button>
      </div>
    </form>
  );
}


interface CouponForm {
  id?: number;
  code: string;
  description: string;
  kind: 'percent' | 'flat';
  value: string;
  minOrder: string;
  maxDiscount: string;
  startsAt: string;
  endsAt: string;
  usageLimit: string;
  perCustomerLimit: string;
  firstOrderOnly: boolean;
  isPublic: boolean;
  isActive: boolean;
}

const NEW_COUPON: CouponForm = {
  code: '', description: '', kind: 'percent', value: '10', minOrder: '', maxDiscount: '', startsAt: '', endsAt: '',
  usageLimit: '', perCustomerLimit: '1', firstOrderOnly: false, isPublic: false, isActive: true,
};

/** A ready-made welcome offer: shown in the pop-up for new visitors. */
const WELCOME_COUPON: CouponForm = {
  ...NEW_COUPON, code: 'WELCOME10', description: '10% off your first order', value: '10', maxDiscount: '300',
  firstOrderOnly: true, isPublic: true,
};

const IST_MS = 5.5 * 3600 * 1000;
// Dates are picked as Indian calendar days: valid from 00:00 on the start day to 23:59 on the end day.
const toIstDate = (ms: number | null) => (ms ? new Date(ms + IST_MS).toISOString().slice(0, 10) : '');
const fromIstDate = (day: string, end: boolean) => (day ? `${day}T${end ? '23:59:59' : '00:00:00'}+05:30` : null);
const rupeesToPaise = (v: string) => (v.trim() === '' ? null : Math.round(Number(v) * 100));

const couponForm = (c: AdminCoupon): CouponForm => ({
  id: c.id, code: c.code, description: c.description, kind: c.kind,
  value: String(c.kind === 'percent' ? c.value : c.value / 100), minOrder: c.minOrderPaise ? String(c.minOrderPaise / 100) : '',
  maxDiscount: c.maxDiscountPaise ? String(c.maxDiscountPaise / 100) : '', startsAt: toIstDate(c.startsAt), endsAt: toIstDate(c.endsAt),
  usageLimit: c.usageLimit ? String(c.usageLimit) : '', perCustomerLimit: String(c.perCustomerLimit),
  firstOrderOnly: c.firstOrderOnly, isPublic: c.isPublic, isActive: c.isActive,
});

const couponBody = (f: CouponForm) => ({
  code: f.code.trim().toUpperCase(),
  description: f.description,
  kind: f.kind,
  value: f.kind === 'percent' ? Math.round(Number(f.value)) : Math.round(Number(f.value) * 100),
  minOrderPaise: rupeesToPaise(f.minOrder) ?? 0,
  maxDiscountPaise: f.kind === 'percent' ? rupeesToPaise(f.maxDiscount) : null,
  startsAt: fromIstDate(f.startsAt, false),
  endsAt: fromIstDate(f.endsAt, true),
  usageLimit: f.usageLimit.trim() ? Math.round(Number(f.usageLimit)) : null,
  perCustomerLimit: Math.max(1, Math.round(Number(f.perCustomerLimit) || 1)),
  firstOrderOnly: f.firstOrderOnly,
  isPublic: f.isPublic,
  isActive: f.isActive,
});

function couponState(c: AdminCoupon): { label: string; tone: string } {
  const now = Date.now();
  if (!c.isActive) return { label: 'Off', tone: 'cancelled' };
  if (c.startsAt && c.startsAt > now) return { label: 'Scheduled', tone: 'confirmed' };
  if (c.endsAt && c.endsAt <= now) return { label: 'Expired', tone: 'cancelled' };
  if (c.usageLimit !== null && c.used >= c.usageLimit) return { label: 'Used up', tone: 'placed' };
  return { label: 'Live', tone: 'delivered' };
}

function CouponEditor({ initial, onDone }: { initial: CouponForm; onDone: (saved: boolean) => void }) {
  const toast = useToast();
  const [f, setF] = useState<CouponForm>(initial);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const fe = (k: string) => error?.fieldError(k);
  const set = <K extends keyof CouponForm>(k: K, v: CouponForm[K]) => setF((s) => ({ ...s, [k]: v }));

  const save = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (f.id) await api.put(`/admin/coupons/${f.id}`, couponBody(f));
      else await api.post('/admin/coupons', couponBody(f));
      invalidateApiCache('/admin/coupons');
      invalidateApiCache('/offers');
      toast(f.id ? 'Coupon updated' : `Coupon ${f.code.toUpperCase()} created`, 'success');
      onDone(true);
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, null));
      setBusy(false);
    }
  };

  const field = (k: 'code' | 'description' | 'value' | 'minOrder' | 'maxDiscount' | 'usageLimit' | 'perCustomerLimit', label: string,
    apiName: string, props: InputHTMLAttributes<HTMLInputElement> = {}, hint?: string) => (
    <label className="field">
      <span>{label}</span>
      <input className={`input ${fe(apiName) ? 'input--error' : ''}`} value={f[k]} onChange={(e) => set(k, e.target.value)} {...props} />
      {fe(apiName) ? <small className="field__error">{fe(apiName)}</small> : hint && <small className="hint">{hint}</small>}
    </label>
  );

  return (
    <form className="panel editor coupon-editor" onSubmit={save} noValidate>
      <div className="row-between">
        <h3>{f.id ? `Edit ${initial.code}` : 'New coupon'}</h3>
        <button type="button" className="icon-btn" onClick={() => onDone(false)} aria-label="Close editor">✕</button>
      </div>
      <div className="form-grid">
        {field('code', 'Code', 'code', { required: true, maxLength: 24, placeholder: 'DIWALI15', style: { textTransform: 'uppercase' } },
          'Letters and numbers, as customers will type it.')}
        {field('description', 'What customers see', 'description', { maxLength: 120, placeholder: '15% off for Diwali' })}
        <label className="field">
          <span>Type</span>
          <select className="input" value={f.kind} onChange={(e) => set('kind', e.target.value as CouponForm['kind'])}>
            <option value="percent">Percentage off</option>
            <option value="flat">Fixed amount off (₹)</option>
          </select>
        </label>
        {f.kind === 'percent'
          ? field('value', 'Discount (%)', 'value', { type: 'number', min: 1, max: 90, step: '1', required: true })
          : field('value', 'Amount off (₹)', 'value', { type: 'number', min: 1, step: '1', required: true })}
        {field('minOrder', 'Minimum order (₹)', 'minOrderPaise', { type: 'number', min: 0, step: '1', placeholder: 'No minimum' })}
        {f.kind === 'percent'
          ? field('maxDiscount', 'Maximum discount (₹)', 'maxDiscountPaise', { type: 'number', min: 1, step: '1', placeholder: 'No cap' },
            'Caps big orders, e.g. 10% off up to ₹300.')
          : <span />}
        <label className="field">
          <span>Starts on</span>
          <input className="input" type="date" value={f.startsAt} onChange={(e) => set('startsAt', e.target.value)} />
          <small className="hint">Empty: from today.</small>
        </label>
        <label className="field">
          <span>Ends on</span>
          <input className={`input ${fe('endsAt') ? 'input--error' : ''}`} type="date" value={f.endsAt} onChange={(e) => set('endsAt', e.target.value)} />
          {fe('endsAt') ? <small className="field__error">{fe('endsAt')}</small> : <small className="hint">Empty: no end date. Ends at 11:59 pm.</small>}
        </label>
        {field('usageLimit', 'Total uses', 'usageLimit', { type: 'number', min: 1, step: '1', placeholder: 'Unlimited' },
          'e.g. 50 for the first 50 orders. Cancelled orders give their use back.')}
        {field('perCustomerLimit', 'Uses per customer', 'perCustomerLimit', { type: 'number', min: 1, max: 100, step: '1', required: true })}
        <div className="span-2 checks">
          <label className="check"><input type="checkbox" checked={f.firstOrderOnly} onChange={(e) => set('firstOrderOnly', e.target.checked)} /> First order only</label>
          <label className="check"><input type="checkbox" checked={f.isPublic} onChange={(e) => set('isPublic', e.target.checked)} /> Show to shoppers (welcome pop-up and checkout)</label>
          <label className="check"><input type="checkbox" checked={f.isActive} onChange={(e) => set('isActive', e.target.checked)} /> Active</label>
        </div>
      </div>
      {error && !error.fields.length && <p className="form-error" role="alert">{error.message}</p>}
      <div className="row-end">
        <button type="button" className="btn btn--ghost" onClick={() => onDone(false)}>Cancel</button>
        <button className="btn btn--primary" disabled={busy || !f.code.trim() || !f.value}>{busy ? 'Saving…' : 'Save coupon'}</button>
      </div>
    </form>
  );
}

function Coupons() {
  const { data, error, reload } = useApi<{ coupons: AdminCoupon[] }>('/admin/coupons');
  const [editing, setEditing] = useState<CouponForm | null>(null);
  const toast = useToast();

  if (editing) return <CouponEditor initial={editing} onDone={(saved) => { setEditing(null); if (saved) reload(); }} />;

  const change = async (c: AdminCoupon, action: 'toggle' | 'delete') => {
    try {
      if (action === 'delete') {
        if (!window.confirm(`Delete ${c.code}? Orders that used it keep their discount. To stop it for now, switch it off instead.`)) return;
        await api.del(`/admin/coupons/${c.id}`);
      } else {
        await api.put(`/admin/coupons/${c.id}`, couponBody({ ...couponForm(c), isActive: !c.isActive }));
      }
      invalidateApiCache('/offers');
      toast(action === 'delete' ? `${c.code} deleted` : c.isActive ? `${c.code} switched off` : `${c.code} switched on`, 'success');
      reload();
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Could not update the coupon', 'error');
    }
  };

  return (
    <div className="stack">
      <div className="row-between">
        <p className="hint">Customers type these at checkout. "Show to shoppers" also puts a code in the welcome pop-up for new visitors.</p>
        <button className="btn btn--primary btn--small" onClick={() => setEditing(NEW_COUPON)}>+ New coupon</button>
      </div>
      {error && <p className="form-error">{error.message}</p>}
      {data?.coupons.length === 0 && (
        <div className="panel starter">
          <h3>Start with a welcome offer</h3>
          <p className="hint">New visitors see it in the welcome pop-up, which turns more of them into customers.</p>
          <button className="btn btn--primary btn--small" onClick={() => setEditing(WELCOME_COUPON)}>Create WELCOME10 (10% off the first order, up to ₹300)</button>
        </div>
      )}
      {data && data.coupons.length > 0 && (
        <div className="table-wrap">
          <table className="table">
            <thead><tr><th>Code</th><th>Discount</th><th>Used</th><th>Valid</th><th>Status</th><th /></tr></thead>
            <tbody>
              {data.coupons.map((c) => {
                const state = couponState(c);
                return (
                  <tr key={c.id} className={c.isActive ? '' : 'is-muted'}>
                    <td>
                      <strong className="code-chip">{c.code}</strong>
                      {c.isPublic && <small className="pill-tag">Shown to shoppers</small>}
                      {c.description && <><br /><small>{c.description}</small></>}
                    </td>
                    <td>
                      {c.headline}
                      <br />
                      <small>
                        {[c.firstOrderOnly && 'First order', c.minOrderPaise > 0 && `Min ${formatPrice(c.minOrderPaise)}`,
                          c.perCustomerLimit > 1 && `${c.perCustomerLimit} per customer`].filter(Boolean).join(' · ') || 'Any order'}
                      </small>
                    </td>
                    <td>
                      {c.used}{c.usageLimit !== null && ` / ${c.usageLimit}`}
                      {c.discountGivenPaise ? <><br /><small>{formatPrice(c.discountGivenPaise)} off given</small></> : null}
                    </td>
                    <td><small>{c.startsAt ? formatDate(c.startsAt) : 'Now'} → {c.endsAt ? formatDate(c.endsAt) : 'No end'}</small></td>
                    <td><span className={`status status--${state.tone}`}>{state.label}</span></td>
                    <td className="table__actions">
                      <button className="link-btn" onClick={() => setEditing(couponForm(c))}>Edit</button>
                      <button className="link-btn" onClick={() => change(c, 'toggle')}>{c.isActive ? 'Switch off' : 'Switch on'}</button>
                      <button className="link-btn" onClick={() => change(c, 'delete')}>Delete</button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function CheckoutSettingsForm({ initial }: { initial: CheckoutSettings }) {
  const toast = useToast();
  const [f, setF] = useState({
    upiId: initial.upiId, payeeName: initial.payeeName, codEnabled: initial.codEnabled,
    shippingFee: String(initial.shippingFeePaise / 100),
    freeAbove: initial.freeShippingAbovePaise === null ? '' : String(initial.freeShippingAbovePaise / 100),
  });
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const fe = (k: string) => error?.fieldError(k);

  const save = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.put('/admin/settings/checkout', {
        upiId: f.upiId.trim(), payeeName: f.payeeName.trim(), codEnabled: f.codEnabled,
        shippingFeePaise: Math.round(Number(f.shippingFee || 0) * 100),
        freeShippingAbovePaise: f.freeAbove.trim() === '' ? null : Math.round(Number(f.freeAbove) * 100),
      });
      invalidateApiCache('/store');
      invalidateApiCache('/admin');
      toast('Payment and shipping settings saved', 'success');
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, null));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="panel settings" onSubmit={save} noValidate>
      <h3>Payments &amp; shipping</h3>
      <p className="hint">
        UPI payments go straight to your account, with no fees and no gateway sign-up. After a UPI order, check the money
        arrived in your UPI or bank app, then press "Mark payment received" on the order.
      </p>
      <div className="form-grid">
        <label className="field">
          <span>UPI ID</span>
          <input className={`input ${fe('upiId') ? 'input--error' : ''}`} value={f.upiId} maxLength={100} placeholder="roohandclay@okaxis"
            onChange={(e) => setF({ ...f, upiId: e.target.value })} />
          {fe('upiId') ? <small className="field__error">{fe('upiId')}</small> : <small className="hint">Leave empty to turn UPI off.</small>}
        </label>
        <label className="field">
          <span>Name shown in the UPI app</span>
          <input className="input" value={f.payeeName} maxLength={60} placeholder="Rooh & Clay" onChange={(e) => setF({ ...f, payeeName: e.target.value })} />
        </label>
        <div className="span-2">
          <label className="check">
            <input type="checkbox" checked={f.codEnabled} onChange={(e) => setF({ ...f, codEnabled: e.target.checked })} />
            Offer cash on delivery
          </label>
          <small className="hint">Speed Post booked at the post office can't collect cash. Switch this off unless your courier collects it.</small>
        </div>
        <label className="field">
          <span>Shipping charge (₹)</span>
          <input className={`input ${fe('shippingFeePaise') ? 'input--error' : ''}`} type="number" min={0} step="1" value={f.shippingFee}
            onChange={(e) => setF({ ...f, shippingFee: e.target.value })} />
          <small className="hint">Charged on orders below the free-shipping amount.</small>
        </label>
        <label className="field">
          <span>Free shipping on orders over (₹)</span>
          <input className={`input ${fe('freeShippingAbovePaise') ? 'input--error' : ''}`} type="number" min={0} step="1" value={f.freeAbove}
            placeholder="Never free" onChange={(e) => setF({ ...f, freeAbove: e.target.value })} />
          <small className="hint">Empty: always charge shipping. 0: always free.</small>
        </label>
      </div>
      {error && !error.fields.length && <p className="form-error">{error.message}</p>}
      <div className="row-end">
        <button className="btn btn--primary" disabled={busy}>{busy ? 'Saving…' : 'Save payments & shipping'}</button>
      </div>
    </form>
  );
}

/** The announcement bar, the seasonal home-page banner and social links. */
function StorefrontSettingsForm({ initial }: { initial: StorefrontSettings }) {
  const toast = useToast();
  const [f, setF] = useState<StorefrontSettings>(initial);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const fe = (k: string) => error?.fieldError(k);
  const set = <K extends keyof StorefrontSettings>(k: K, v: StorefrontSettings[K]) => setF((s) => ({ ...s, [k]: v }));

  const save = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await api.put<{ settings: StorefrontSettings }>('/admin/settings/storefront', { ...f, promoEndsOn: f.promoEndsOn || null });
      setF(r.settings);
      invalidateApiCache('/store');
      toast('Storefront saved. Refresh the shop to see it.', 'success');
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, null));
    } finally {
      setBusy(false);
    }
  };

  const text = (k: 'announcement' | 'announcementLink' | 'promoEyebrow' | 'promoTitle' | 'promoButton' | 'promoLink' | 'instagramUrl' | 'facebookUrl',
    label: string, props: InputHTMLAttributes<HTMLInputElement> = {}, hint?: string) => (
    <label className="field">
      <span>{label}</span>
      <input className={`input ${fe(k) ? 'input--error' : ''}`} value={f[k]} onChange={(e) => set(k, e.target.value)} {...props} />
      {fe(k) ? <small className="field__error">{fe(k)}</small> : hint && <small className="hint">{hint}</small>}
    </label>
  );

  return (
    <form className="panel settings" onSubmit={save} noValidate>
      <h3>Storefront</h3>
      <p className="hint">What shoppers see at the top of every page and on the home page.</p>
      <div className="form-grid">
        <div className="span-2">{text('announcement', 'Announcement bar', { maxLength: 140, placeholder: 'Free shipping across India on orders over ₹1,999 · Handmade in small batches' }, 'Empty: shows your shipping offer.')}</div>
        <div className="span-2">{text('announcementLink', 'Announcement link (optional)', { maxLength: 300, placeholder: '/collections/lau' }, 'A page on this shop, like /collections/lau, or a full https:// link.')}</div>

        <div className="span-2 settings__group">
          <label className="check">
            <input type="checkbox" checked={f.promoEnabled} onChange={(e) => set('promoEnabled', e.target.checked)} />
            Show the seasonal banner on the home page
          </label>
        </div>
        {text('promoEyebrow', 'Small heading', { maxLength: 40, placeholder: 'Diwali 2026' })}
        {text('promoTitle', 'Banner title', { maxLength: 80, placeholder: 'Light up Diwali, by hand' })}
        <label className="field span-2">
          <span>Banner text</span>
          <textarea className="input" rows={2} maxLength={240} value={f.promoText} onChange={(e) => set('promoText', e.target.value)} />
        </label>
        {text('promoButton', 'Button label', { maxLength: 30, placeholder: 'Shop Diwali gifts' })}
        {text('promoLink', 'Button opens', { maxLength: 300, placeholder: '/collections/lau' })}
        <label className="field">
          <span>Hide the banner after</span>
          <input className="input" type="date" value={f.promoEndsOn} onChange={(e) => set('promoEndsOn', e.target.value)} />
          <small className="hint">Empty: shows until you switch it off.</small>
        </label>
        <span />

        {text('instagramUrl', 'Instagram', { maxLength: 200, placeholder: '@roohandclay' }, 'Your handle or page link. Shown in the footer.')}
        {text('facebookUrl', 'Facebook', { maxLength: 200, placeholder: 'facebook.com/roohandclay' })}
      </div>
      {error && !error.fields.length && <p className="form-error">{error.message}</p>}
      <div className="row-end">
        <button className="btn btn--primary" disabled={busy}>{busy ? 'Saving…' : 'Save storefront'}</button>
      </div>
    </form>
  );
}

const TABS = [
  { id: 'overview', label: 'Overview', Component: Overview },
  { id: 'products', label: 'Products', Component: Products },
  { id: 'orders', label: 'Orders', Component: Orders },
  { id: 'reviews', label: 'Reviews', Component: Reviews },
  { id: 'coupons', label: 'Coupons', Component: Coupons },
  { id: 'settings', label: 'Settings', Component: Settings },
] as const;

type TabId = (typeof TABS)[number]['id'];

export default function Admin() {
  const [params, setParams] = useSearchParams();
  const tab: TabId = TABS.find((t) => t.id === params.get('tab'))?.id ?? 'overview';
  const Active = TABS.find((t) => t.id === tab)?.Component ?? Overview;

  return (
    <div className="container page admin">
      <p className="eyebrow">Rooh &amp; Clay Studio</p>
      <h1>Admin</h1>
      <div className="tabs" role="tablist">
        {TABS.map((t) => (
          <button key={t.id} role="tab" aria-selected={tab === t.id} className={`tab ${tab === t.id ? 'is-active' : ''}`}
            onClick={() => setParams(t.id === 'overview' ? {} : { tab: t.id }, { replace: true })}>
            {t.label}
          </button>
        ))}
      </div>
      <Active />
    </div>
  );
}
