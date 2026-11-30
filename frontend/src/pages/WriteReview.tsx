import { useRef, useState, type FormEvent } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import { ApiError, api } from '../api';
import ProductArt from '../components/ProductArt';
import { Photo } from '../components/ProductCard';
import { PageLoader } from '../components/RequireAuth';
import { StarInput } from '../components/Stars';
import { useToast } from '../context/ToastContext';
import { shrinkPhoto } from '../photos';
import type { MyReview, ReviewForm } from '../types';
import { invalidateApiCache, useApi } from '../useApi';

const MAX_PHOTOS = 4;
const MAX_MB = 10;

function ProductThumb({ product }: { product: ReviewForm['product'] }) {
  return product.imageUrl
    ? <Photo src={product.imageUrl} alt="" size="thumb" />
    : <ProductArt art={product.art} palette={product.palette} seed={product.slug} />;
}

export default function WriteReview() {
  const { slug = '' } = useParams();
  const { data, error, loading } = useApi<ReviewForm>(`/reviews/mine/${slug}`);

  if (loading && !data) return <PageLoader />;
  if (error || !data) {
    return <div className="container empty empty--page"><p>{error?.message ?? 'Product not found'}</p><Link to="/account">Back to your account</Link></div>;
  }
  if (!data.canReview) {
    return (
      <div className="container page narrow">
        <div className="panel center">
          <div className="review-product review-product--center"><ProductThumb product={data.product} /></div>
          <h1 className="h2">Reviews come from verified buyers</h1>
          <p className="lede">
            You can review {data.product.name} once your order with it has been delivered. That way every review on
            Rooh &amp; Clay comes from someone who has held the piece.
          </p>
          <div className="row-center">
            <Link to="/account" className="btn btn--primary">Your orders</Link>
            <Link to={`/product/${data.product.slug}`} className="btn btn--ghost">Back to the product</Link>
          </div>
        </div>
      </div>
    );
  }
  // Keyed so switching products resets the form.
  return <ReviewEditor key={slug} data={data} />;
}

function ReviewEditor({ data }: { data: ReviewForm }) {
  const { product, review } = data;
  const navigate = useNavigate();
  const location = useLocation();
  const toast = useToast();
  const fileInput = useRef<HTMLInputElement>(null);
  const [rating, setRating] = useState(review?.rating ?? 0);
  const [title, setTitle] = useState(review?.title ?? '');
  const [body, setBody] = useState(review?.body ?? '');
  const [images, setImages] = useState<string[]>(review?.images ?? []);
  const [uploading, setUploading] = useState(0);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const back = (location.state as { from?: string } | null)?.from ?? `/product/${product.slug}#reviews`;
  const room = MAX_PHOTOS - images.length - uploading;

  const addPhotos = async (files: File[]) => {
    if (files.length > room) toast(`You can add up to ${MAX_PHOTOS} photos`, 'error');
    for (const original of files.slice(0, Math.max(0, room))) {
      if (!original.type.startsWith('image/')) {
        toast(`${original.name} is not a photo`, 'error');
        continue;
      }
      setUploading((n) => n + 1);
      try {
        const file = await shrinkPhoto(original);
        if (file.size > MAX_MB * 1024 * 1024) throw new Error(`Photos can be up to ${MAX_MB} MB`);
        const { url } = await api.upload<{ url: string }>('/reviews/photos', file);
        setImages((prev) => [...prev, url]);
      } catch (err) {
        toast(err instanceof Error ? err.message : 'Upload failed', 'error');
      } finally {
        setUploading((n) => n - 1);
      }
    }
  };

  const done = (message: string) => {
    invalidateApiCache(`/products/${product.slug}`);
    invalidateApiCache('/products?');
    invalidateApiCache('/reviews');
    toast(message, 'success');
    navigate(back);
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!rating) {
      setError(new ApiError(400, { error: { message: 'Choose a star rating', fields: [{ path: 'rating', message: 'Choose a star rating' }] } }));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.put<{ review: MyReview }>(`/reviews/mine/${product.slug}`, { rating, title, body, images });
      done(review ? 'Your review is updated' : 'Thank you! Your review is live');
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, null));
      setBusy(false);
    }
  };

  const remove = async () => {
    if (!window.confirm('Delete your review? This cannot be undone.')) return;
    setBusy(true);
    try {
      await api.del(`/reviews/mine/${product.slug}`);
      done('Your review is deleted');
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Could not delete the review', 'error');
      setBusy(false);
    }
  };

  return (
    <div className="container page">
      <Link to={back} className="link-arrow">← Back</Link>
      <form className="two-col review-form" onSubmit={submit} noValidate>
        <div className="panel">
          <p className="eyebrow">{review ? 'Edit your review' : 'Write a review'}</p>
          <div className="review-product">
            <ProductThumb product={product} />
            <h1 className="h2">{product.name}</h1>
          </div>
          {review?.status === 'hidden' && (
            <p className="notice">This review isn't shown on the shop right now. Rooh &amp; Clay may have hidden it for not following the review guidelines.</p>
          )}

          <StarInput value={rating} onChange={setRating} error={rating ? undefined : error?.fieldError('rating')} />

          <label className="field">
            <span>Headline <em className="optional">(optional)</em></span>
            <input className={`input ${error?.fieldError('title') ? 'input--error' : ''}`} value={title} maxLength={80}
              placeholder="e.g. Even prettier in person" onChange={(e) => setTitle(e.target.value)} />
          </label>
          <label className="field">
            <span>Your review <em className="optional">(optional)</em></span>
            <textarea className={`input ${error?.fieldError('body') ? 'input--error' : ''}`} rows={6} value={body} maxLength={2000}
              placeholder="How does it look and feel at home? How was the size, the fragrance, the finish?"
              onChange={(e) => setBody(e.target.value)} />
            <small className="hint row-between"><span>{error?.fieldError('body') ?? ''}</span><span>{body.length}/2000</span></small>
          </label>

          <div className="field">
            <span>Photos <em className="optional">(optional, up to {MAX_PHOTOS})</em></span>
            <ul className="photos__grid review-form__photos">
              {images.map((src, i) => (
                <li key={src} className="photos__item">
                  <Photo src={src} alt={`Your photo ${i + 1}`} size="thumb" />
                  <div className="photos__tools">
                    <button type="button" onClick={() => setImages((prev) => prev.filter((x) => x !== src))} aria-label={`Remove photo ${i + 1}`}>✕</button>
                  </div>
                </li>
              ))}
              {Array.from({ length: uploading }, (_, i) => (
                <li key={`up-${i}`} className="photos__item photos__item--loading"><span className="spinner" /></li>
              ))}
              {room > 0 && (
                <li>
                  <button type="button" className="photos__drop" onClick={() => fileInput.current?.click()}>
                    <strong>+ Add photos</strong>
                    <small>From your device</small>
                  </button>
                </li>
              )}
            </ul>
            <input ref={fileInput} type="file" accept="image/*" multiple hidden
              onChange={(e) => {
                void addPhotos(Array.from(e.target.files ?? []));
                e.target.value = '';
              }} />
            {error?.fieldError('images') && <small className="field__error">{error.fieldError('images')}</small>}
            <small className="hint">Location and camera details are removed from photos automatically.</small>
          </div>

          {error && !error.fields.length && <p className="form-error" role="alert">{error.message}</p>}
          <div className="row-between review-form__actions">
            {review ? <button type="button" className="btn btn--ghost" onClick={remove} disabled={busy}>Delete review</button> : <span />}
            <button className="btn btn--primary" disabled={busy || uploading > 0}>
              {busy ? 'Saving…' : uploading > 0 ? 'Uploading photos…' : review ? 'Save changes' : 'Post review'}
            </button>
          </div>
        </div>

        <aside className="panel review-guide">
          <h3>What helps other shoppers</h3>
          <ul>
            <li>How the piece looks in your home, and how it compares with the photos</li>
            <li>Size, weight and finish; for candles, the fragrance and how it burns</li>
            <li>For clay cookware, how it cooks and how you cared for it</li>
            <li>A photo of it in your space</li>
          </ul>
          <h3>Please don't include</h3>
          <ul>
            <li>Phone numbers, addresses or other personal details</li>
            <li>Order problems: send those to us on WhatsApp so we can fix them</li>
          </ul>
          <p className="hint">
            Your review appears with your first name and the initial of your surname, marked as a verified buyer.
            See our <Link to="/privacy-policy">privacy policy</Link>.
          </p>
        </aside>
      </form>
    </div>
  );
}
