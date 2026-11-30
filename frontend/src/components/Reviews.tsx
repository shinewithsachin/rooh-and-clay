import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api';
import { formatDate } from '../format';
import type { Review, ReviewPage, ReviewSummary } from '../types';
import { useApi } from '../useApi';
import { Photo } from './ProductCard';
import { Stars } from './Stars';

type Sort = 'recent' | 'highest' | 'lowest' | 'photos';

/** Full-screen photo viewer (native dialog: Esc closes it and focus stays inside). */
export function PhotoViewer({ photos, start, onClose }: { photos: string[]; start: number; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [i, setI] = useState(start);
  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);
  const step = (by: number) => setI((n) => (n + by + photos.length) % photos.length);

  return (
    <dialog
      ref={ref}
      className="viewer"
      aria-label="Customer photo"
      onClose={onClose}
      onClick={(e) => { if (e.target === ref.current) ref.current.close(); }}
      onKeyDown={(e) => {
        if (e.key === 'ArrowRight') step(1);
        if (e.key === 'ArrowLeft') step(-1);
      }}
    >
      <img src={photos[i]} alt={`Customer photo ${i + 1} of ${photos.length}`} />
      <div className="viewer__bar">
        {photos.length > 1 && <button type="button" onClick={() => step(-1)} aria-label="Previous photo">←</button>}
        <span>{i + 1} / {photos.length}</span>
        {photos.length > 1 && <button type="button" onClick={() => step(1)} aria-label="Next photo">→</button>}
        <button type="button" className="viewer__close" onClick={() => ref.current?.close()}>Close</button>
      </div>
    </dialog>
  );
}

export function ReviewCard({ review, onPhoto, shopName = 'Rooh & Clay' }: {
  review: Review;
  onPhoto: (photos: string[], start: number) => void;
  shopName?: string;
}) {
  return (
    <article className="review">
      <div className="review__head">
        <Stars value={review.rating} size="sm" />
        {review.title && <h4>{review.title}</h4>}
      </div>
      {review.body && <p className="review__body">{review.body}</p>}
      {review.images.length > 0 && (
        <div className="review__photos">
          {review.images.map((src, i) => (
            <button key={src} type="button" onClick={() => onPhoto(review.images, i)} aria-label={`Open photo ${i + 1} from ${review.author}`}>
              <Photo src={src} alt="" size="thumb" />
            </button>
          ))}
        </div>
      )}
      <p className="review__meta">
        <strong>{review.author}</strong>
        {review.verified && <span className="review__verified">Verified buyer</span>}
        <span>{formatDate(review.createdAt)}{review.editedAt ? ' · edited' : ''}</span>
      </p>
      {review.reply && (
        <div className="review__reply">
          <strong>Reply from {shopName}</strong>
          <p>{review.reply.body}</p>
        </div>
      )}
    </article>
  );
}

function Summary({ summary }: { summary: ReviewSummary }) {
  if (summary.average === null) return null;
  return (
    <div className="review-summary">
      <div className="review-summary__score">
        <strong>{summary.average.toFixed(1)}</strong>
        <Stars value={summary.average} size="md" />
        <small>{summary.count} {summary.count === 1 ? 'review' : 'reviews'} from verified buyers</small>
      </div>
      <ul className="review-summary__bars">
        {(['5', '4', '3', '2', '1'] as const).map((star) => {
          const n = summary.distribution[star];
          return (
            <li key={star}>
              <span>{star} ★</span>
              <span className="bars__track"><span style={{ width: `${(n / summary.count) * 100}%` }} /></span>
              <span>{n}</span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/** Reviews on the product page: rating summary, sort, photos, and "show more". */
export function ProductReviews({ slug, onSummary }: { slug: string; onSummary?: (s: ReviewSummary) => void }) {
  const [sort, setSort] = useState<Sort>('recent');
  const first = useApi<ReviewPage>(`/products/${slug}/reviews?sort=${sort}`);
  const [more, setMore] = useState<{ reviews: Review[]; page: number; hasMore: boolean } | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const [viewer, setViewer] = useState<{ photos: string[]; start: number } | null>(null);

  useEffect(() => {
    setMore(null);
  }, [slug, sort]);
  const summary = first.data?.summary;
  useEffect(() => {
    if (summary) onSummary?.(summary);
  }, [summary, onSummary]);

  const loadMore = async () => {
    setLoadingMore(true);
    try {
      const page = (more?.page ?? 1) + 1;
      const next = await api.get<ReviewPage>(`/products/${slug}/reviews?sort=${sort}&page=${page}`);
      setMore((m) => ({ reviews: [...(m?.reviews ?? []), ...next.reviews], page, hasMore: next.hasMore }));
    } finally {
      setLoadingMore(false);
    }
  };

  const seen = new Set<number>();
  const reviews = [...(first.data?.reviews ?? []), ...(more?.reviews ?? [])].filter((r) => !seen.has(r.id) && seen.add(r.id));
  const hasMore = more ? more.hasMore : first.data?.hasMore;
  const writeLink = (
    <Link to={`/review/${slug}`} state={{ from: `/product/${slug}#reviews` }} className="btn btn--ghost btn--small">Write a review</Link>
  );

  return (
    <section className="section reviews" id="reviews" aria-labelledby="reviews-title">
      <div className="section__head section__head--row">
        <div>
          <p className="eyebrow">From people who bought it</p>
          <h2 id="reviews-title">Reviews</h2>
        </div>
        {summary && summary.count > 0 && writeLink}
      </div>

      {first.error && <p className="form-error">{first.error.message}</p>}
      {summary && summary.count === 0 && (
        <div className="reviews__empty">
          <p>No reviews yet. Bought this piece? Tell others how it feels at home.</p>
          {writeLink}
        </div>
      )}
      {summary && summary.count > 0 && (
        <div className="reviews__grid">
          <Summary summary={summary} />
          <div>
            <div className="reviews__tools">
              <label className="field field--inline">
                <span>Sort</span>
                <select className="input" value={sort} onChange={(e) => setSort(e.target.value as Sort)}>
                  <option value="recent">Most recent</option>
                  <option value="highest">Highest rated</option>
                  <option value="lowest">Lowest rated</option>
                  <option value="photos" disabled={summary.withPhotos === 0}>With photos ({summary.withPhotos})</option>
                </select>
              </label>
            </div>
            <div className="reviews__list">
              {reviews.map((r) => (
                <ReviewCard key={r.id} review={r} onPhoto={(photos, start) => setViewer({ photos, start })} />
              ))}
            </div>
            {hasMore && (
              <button type="button" className="btn btn--ghost btn--block" onClick={loadMore} disabled={loadingMore}>
                {loadingMore ? 'Loading…' : 'Show more reviews'}
              </button>
            )}
          </div>
        </div>
      )}
      {viewer && <PhotoViewer photos={viewer.photos} start={viewer.start} onClose={() => setViewer(null)} />}
    </section>
  );
}
