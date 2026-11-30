import { useEffect } from 'react';

const SITE_TITLE = 'Rooh & Clay · Handcrafted for the soul';

/** Sets the browser tab title and search description for a page, and restores them on leaving. */
export function usePageMeta(title: string | null, description?: string): void {
  useEffect(() => {
    if (!title) return;
    document.title = `${title} · Rooh & Clay`;
    const meta = document.querySelector<HTMLMetaElement>('meta[name="description"]');
    const before = meta?.content;
    if (meta && description) meta.content = description.slice(0, 160);
    return () => {
      document.title = SITE_TITLE;
      if (meta && before !== undefined) meta.content = before;
    };
  }, [title, description]);
}

/** Structured data for search engines (for example a product's price, stock and rating). */
export function useJsonLd(data: Record<string, unknown> | null): void {
  const json = data ? JSON.stringify(data) : null;
  useEffect(() => {
    if (!json) return;
    const script = document.createElement('script');
    script.type = 'application/ld+json';
    script.textContent = json;
    document.head.append(script);
    return () => script.remove();
  }, [json]);
}
