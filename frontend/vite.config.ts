import react from '@vitejs/plugin-react';
import { defineConfig, loadEnv, type Plugin } from 'vite';

/**
 * Link previews (WhatsApp, Facebook) ignore relative image URLs. When the build knows the shop's
 * address (SITE_URL, set by the deploy workflow), the /brand/ image URLs in index.html become absolute.
 * (When the API serves the storefront itself, it does the same at request time: app/seo.py.)
 */
function absoluteBrandUrls(site: string): Plugin {
  return {
    name: 'absolute-brand-urls',
    transformIndexHtml: (html) => (site ? html.replaceAll('content="/brand/', `content="${site}/brand/`) : html),
  };
}

export default defineConfig(({ mode }) => {
  const site = (loadEnv(mode, '.', 'SITE_').SITE_URL ?? '').replace(/\/+$/, '');
  return {
    plugins: [react(), absoluteBrandUrls(site)],
    server: {
      port: 5173,
      proxy: {
        '/api': { target: 'http://127.0.0.1:8000', changeOrigin: false },
      },
    },
    build: {
      target: 'es2022',
      sourcemap: false,
      rollupOptions: {
        output: {
          manualChunks(id) {
            if (id.includes('node_modules')) return 'vendor';
          },
        },
      },
    },
  };
});
