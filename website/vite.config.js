import { defineConfig } from 'vite';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { resolve, dirname } from 'node:path';

const root = dirname(fileURLToPath(import.meta.url));

// Pages. Each one is a real HTML file so it works without JavaScript for search
// engines and link previews, and keeps its URL (/terms.html, /coa/ …) unchanged.
const pages = {
  home: 'index.html',
  studio: 'studio/index.html',
  shop: 'shop/index.html',
  wholesale: 'wholesale/index.html',
  coa: 'coa/index.html',          // lab results — the QR target on every vial; never move it
  checkout: 'checkout/index.html',
  order: 'order/index.html',
  terms: 'terms.html',
  privacy: 'privacy.html',
  shipping: 'shipping.html',
  refunds: 'refunds.html',
  notFound: '404.html',
};

// <!-- @include header --> pulls src/partials/header.html into a page at build
// time, so the header, cart drawer and footer exist once and render without JS.
function partials() {
  const re = /<!--\s*@include\s+([\w-]+)\s*-->/g;
  const expand = (html, depth = 0) =>
    depth > 4 ? html : html.replace(re, (_, name) =>
      expand(readFileSync(resolve(root, 'src/partials', `${name}.html`), 'utf8'), depth + 1));
  return {
    name: 'northline-partials',
    transformIndexHtml: { order: 'pre', handler: (html) => expand(html) },
    handleHotUpdate({ file, server }) {
      if (file.includes('/src/partials/')) server.ws.send({ type: 'full-reload' });
    },
  };
}

export default defineConfig({
  root,
  // static/ is copied verbatim (labels, images, _redirects, _headers).
  publicDir: 'static',
  plugins: [partials()],
  build: {
    // public/ is the folder Cloudflare Pages serves (deploy_restart.sh and the
    // wrangler command publish it), so the production build lands there.
    outDir: 'public',
    emptyOutDir: true,
    assetsDir: 'assets',
    target: 'es2020',
    // three.js is ~560 kB minified (140 kB gzipped); it is already split out and
    // only loaded on pages that draw a vial, so the default 500 kB warning is noise.
    chunkSizeWarningLimit: 600,
    rollupOptions: {
      input: Object.fromEntries(Object.entries(pages).map(([k, p]) => [k, resolve(root, p)])),
    },
  },
  server: { port: 5174, strictPort: true },
});
