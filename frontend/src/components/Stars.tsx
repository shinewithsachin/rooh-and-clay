import { useId, useState } from 'react';

const STAR = 'M12 2.6l2.85 5.95 6.55.8-4.8 4.5 1.22 6.5L12 17.15l-5.82 3.2 1.22-6.5-4.8-4.5 6.55-.8z';
const WORDS = ['', 'Poor', 'Not great', 'Good', 'Very good', 'Loved it'];

function StarRow() {
  return (
    <>
      {[0, 1, 2, 3, 4].map((i) => (
        <svg key={i} viewBox="0 0 24 24" aria-hidden="true"><path d={STAR} /></svg>
      ))}
    </>
  );
}

/** Read-only stars. Averages fill part of a star (4.5 shows four and a half). */
export function Stars({ value, size = 'md', label }: { value: number; size?: 'sm' | 'md' | 'lg'; label?: string }) {
  const filled = (Math.max(0, Math.min(5, value)) / 5) * 100;
  return (
    <span className={`stars stars--${size}`} role="img" aria-label={label ?? `Rated ${value} out of 5`}>
      <span className="stars__row"><StarRow /></span>
      <span className="stars__row stars__row--filled" style={{ width: `${filled}%` }}><StarRow /></span>
    </span>
  );
}

/** "4.6 · 12 reviews" next to stars, for cards and the product header. */
export function RatingLine({ average, count, size = 'sm' }: { average: number; count: number; size?: 'sm' | 'md' }) {
  return (
    <span className="rating-line">
      <Stars value={average} size={size} label={`Rated ${average} out of 5 from ${count} ${count === 1 ? 'review' : 'reviews'}`} />
      <span aria-hidden="true">{average.toFixed(1)} · {count} {count === 1 ? 'review' : 'reviews'}</span>
    </span>
  );
}

/** Star picker: a radio group, so it works with the keyboard and screen readers. */
export function StarInput({ value, onChange, error }: { value: number; onChange: (stars: number) => void; error?: string }) {
  const name = useId();
  const [hover, setHover] = useState(0);
  const shown = hover || value;
  return (
    <fieldset className="star-input">
      <legend>Your rating</legend>
      <div className="star-input__row" onMouseLeave={() => setHover(0)}>
        {[1, 2, 3, 4, 5].map((n) => (
          <label key={n} className={n <= shown ? 'is-on' : ''} onMouseEnter={() => setHover(n)}>
            <input type="radio" name={name} value={n} checked={value === n} onChange={() => onChange(n)} />
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d={STAR} /></svg>
            <span className="sr-only">{n} {n === 1 ? 'star' : 'stars'}: {WORDS[n]}</span>
          </label>
        ))}
        <span className="star-input__word" aria-hidden="true">{shown ? WORDS[shown] : 'Tap a star'}</span>
      </div>
      {error && <small className="field__error">{error}</small>}
    </fieldset>
  );
}
