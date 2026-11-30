/**
 * The SupportOps Copilot chat bubble (answers product, order and refund questions). It loads only
 * when the build sets both VITE_SUPPORTOPS_URL and VITE_SUPPORTOPS_WIDGET_KEY, so local development
 * and builds without them are unchanged. The site's Content-Security-Policy (vercel.json) must allow
 * that origin in script-src and frame-src.
 */
export function loadSupportChat(): void {
  const origin = import.meta.env.VITE_SUPPORTOPS_URL?.replace(/\/+$/, '');
  const widgetKey = import.meta.env.VITE_SUPPORTOPS_WIDGET_KEY;
  if (!origin || !widgetKey) return;

  const script = document.createElement('script');
  script.src = `${origin}/embed.js`;
  script.async = true;
  script.dataset.widgetKey = widgetKey;
  script.dataset.color = '#B5532F'; // clay, the brand accent
  document.body.appendChild(script);
  // The bubble sits bottom-right, where the WhatsApp button is; styles.css moves that one up.
  document.documentElement.classList.add('has-support-chat');
}
