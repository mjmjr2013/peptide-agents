// What is on sale right now. The backend answers with the SKUs the §39 lot gate
// allows at the US warehouse (a released lot with a test report in Airtable) —
// the same rule Lily follows on WhatsApp. Anything else shows as restocking.
// If the answer can't be had, NOTHING is sellable: the gate fails closed here too.
import { SITE } from './config.js';
import { allVariants } from './catalog.js';

const PROD_HOSTS = ['northlinesupplies.com', 'www.northlinesupplies.com'];
const CACHE_KEY = 'nl.stock.v1';
const CACHE_MS = 60_000;
const listeners = new Set();
let state = { status: 'loading', skus: new Set() };   // loading | ok | error
let started = false;

export function stockMode() {
  const m = SITE.stock.mode;
  return m === 'all' && PROD_HOSTS.includes(location.hostname) ? 'api' : m;
}

export const stockState = () => state;
export const inStock = (sku) => state.skus.has(sku);
export const anyInStock = () => state.skus.size > 0;
/** True once we know the answer and the SKU is NOT on sale (not while loading). */
export const restocking = (sku) => state.status !== 'loading' && !state.skus.has(sku);

function set(next) {
  state = next;
  listeners.forEach((fn) => fn(state));
}

export function onStock(fn) {
  listeners.add(fn);
  fn(state);
  return () => listeners.delete(fn);
}

export function loadStock() {
  if (started) return;
  started = true;
  if (stockMode() === 'all') {
    set({ status: 'ok', preview: true, skus: new Set(allVariants().map((v) => v.sku)) });
    return;
  }
  try {
    const hit = JSON.parse(sessionStorage.getItem(CACHE_KEY) || 'null');
    if (hit && Date.now() - hit.at < CACHE_MS && Array.isArray(hit.skus)) {
      set({ status: 'ok', skus: new Set(hit.skus) });
      return;
    }
  } catch { /* storage blocked */ }
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), 9000);
  fetch(`${SITE.apiBase}/api/web/stock`, { signal: ctl.signal, credentials: 'omit' })
    .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
    .then((d) => {
      if (!d || d.ok !== true || !Array.isArray(d.skus)) throw new Error('bad answer');
      const known = new Set(allVariants().map((v) => v.sku));
      const skus = d.skus.filter((s) => known.has(s));
      try { sessionStorage.setItem(CACHE_KEY, JSON.stringify({ at: Date.now(), skus })); } catch { /* ignore */ }
      set({ status: 'ok', skus: new Set(skus) });
    })
    .catch(() => set({ status: 'error', skus: new Set() }))
    .finally(() => clearTimeout(timer));
}
