import { useEffect, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import ProductCard, { CardSkeleton } from '../components/ProductCard';
import type { Category, ProductList } from '../types';
import { useApi } from '../useApi';

const SORTS = [
  ['featured', 'Featured'],
  ['newest', 'Newest'],
  ['price-asc', 'Price: low to high'],
  ['price-desc', 'Price: high to low'],
];

export default function Shop() {
  const { slug } = useParams();
  const [params, setParams] = useSearchParams();
  const q = params.get('q') || '';
  const sort = params.get('sort') || 'featured';
  const page = Number(params.get('page')) || 1;
  const [search, setSearch] = useState(q);

  useEffect(() => {
    setSearch(q);
  }, [q]);

  // Debounce typing so we do not hit the API on every keystroke.
  useEffect(() => {
    if (search === q) return;
    const t = setTimeout(() => {
      const next = new URLSearchParams(params);
      if (search.trim()) next.set('q', search.trim());
      else next.delete('q');
      next.delete('page');
      setParams(next, { replace: true });
    }, 300);
    return () => clearTimeout(t);
  }, [search, q, params, setParams]);

  const qs = new URLSearchParams({ sort, page: String(page), limit: '24' });
  if (slug) qs.set('category', slug);
  if (q) qs.set('q', q);

  const categories = useApi<{ categories: Category[] }>('/categories');
  const products = useApi<ProductList>(`/products?${qs}`);
  const category = categories.data?.categories.find((c) => c.slug === slug);

  const setParam = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    next.set(key, value);
    if (key !== 'page') next.delete('page');
    setParams(next);
  };

  return (
    <div className="container shop">
      <header className={`shop__head ${slug ? `shop__head--${slug}` : ''}`}>
        <p className="eyebrow">{category ? category.subtitle : 'All collections'}</p>
        <h1>{category ? category.name : 'Shop everything'}</h1>
        <p className="lede">
          {category
            ? category.description
            : 'Jesmonite décor, custom candles and earthen cookware, all handcrafted in small batches.'}
        </p>
      </header>

      <div className="toolbar">
        <div className="pills" role="tablist" aria-label="Collections">
          <Link to={{ pathname: '/shop', search: q ? `?q=${encodeURIComponent(q)}` : '' }} className={`pill ${!slug ? 'is-active' : ''}`}>
            All
          </Link>
          {categories.data?.categories.map((c) => (
            <Link key={c.slug} to={`/collections/${c.slug}`} className={`pill ${slug === c.slug ? 'is-active' : ''}`}>
              {c.name}
            </Link>
          ))}
        </div>
        <div className="toolbar__right">
          <input
            className="input input--search"
            type="search"
            placeholder="Search pieces"
            value={search}
            maxLength={60}
            onChange={(e) => setSearch(e.target.value)}
            aria-label="Search products"
          />
          <select className="input" value={sort} onChange={(e) => setParam('sort', e.target.value)} aria-label="Sort by">
            {SORTS.map(([v, label]) => (
              <option key={v} value={v}>{label}</option>
            ))}
          </select>
        </div>
      </div>

      {products.error ? (
        <div className="empty">
          <p>{products.error.message}</p>
          <button className="btn" onClick={products.reload}>Try again</button>
        </div>
      ) : (
        <>
          <div className="grid">
            {products.loading && !products.data
              ? Array.from({ length: 8 }, (_, i) => <CardSkeleton key={i} />)
              : products.data?.products.map((p) => <ProductCard key={p.id} product={p} />)}
          </div>
          {products.data && products.data.products.length === 0 && (
            <div className="empty">
              <p>Nothing matches “{q}” yet. Try another word or browse a collection.</p>
            </div>
          )}
          {products.data && products.data.totalPages > 1 && (
            <nav className="pager" aria-label="Pagination">
              <button className="btn btn--ghost btn--small" disabled={page <= 1} onClick={() => setParam('page', String(page - 1))}>
                ← Previous
              </button>
              <span>Page {page} of {products.data.totalPages}</span>
              <button className="btn btn--ghost btn--small" disabled={page >= products.data.totalPages} onClick={() => setParam('page', String(page + 1))}>
                Next →
              </button>
            </nav>
          )}
        </>
      )}
    </div>
  );
}
