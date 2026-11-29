// The cart. Lines hold WHAT was chosen (SKU, unit, quantity, design) and never a
// price — totals are recomputed from the catalog on every read, so an old cart in
// someone's browser can never carry a stale price into checkout.
import { variant, unitPrice, priceDesign, labelRate, SHIPPING_FLAT, SHIPPING_WHATSAPP, round2, KIT_VIALS, LABELS_PER_KIT, displayName } from './catalog.js';
import { cardMode } from './payments.js';

const KEY = 'northline.cart.v1';
const listeners = new Set();

function load() {
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) || '[]');
    return Array.isArray(raw) ? raw.filter(valid) : [];
  } catch { return []; }
}

function valid(line) {
  if (!line || typeof line !== 'object') return false;
  if (line.type === 'product') return !!variant(line.sku) && ['vial', 'kit'].includes(line.unit) && line.qty > 0;
  if (line.type === 'label-run') return Array.isArray(line.designs) && line.designs.length > 0 && line.designs.every((d) => variant(d.sku));
  return false;
}

let lines = load();

function save() {
  try { localStorage.setItem(KEY, JSON.stringify(lines)); } catch { /* private mode / full — cart lives for this page only */ }
  listeners.forEach((fn) => fn(snapshot()));
}

window.addEventListener('storage', (e) => {
  if (e.key === KEY) { lines = load(); listeners.forEach((fn) => fn(snapshot())); }
});

export function subscribe(fn) {
  listeners.add(fn);
  fn(snapshot());
  return () => listeners.delete(fn);
}

export function addProduct(sku, unit = 'vial', qty = 1) {
  const id = `p:${sku}:${unit}`;
  const existing = lines.find((l) => l.id === id);
  if (existing) existing.qty = Math.min(999, existing.qty + qty);
  else lines.push({ id, type: 'product', sku, unit, qty });
  save();
  return id;
}

/** A custom-label run: one brand design applied to several products. */
export function addLabelRun(run) {
  const id = `l:${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
  lines.push({
    id,
    type: 'label-run',
    brand: run.brand || 'Custom label',
    template: run.template,
    preview: run.preview || null,       // small JPEG data URL of one label, for the cart
    designId: run.designId,             // key of the full design + artwork in IndexedDB
    designs: run.designs.map((d) => ({ sku: d.sku, kits: d.kits })),
  });
  save();
  return id;
}

export function setQty(id, qty) {
  const line = lines.find((l) => l.id === id);
  if (!line || line.type !== 'product') return;
  line.qty = Math.max(1, Math.min(999, Math.round(qty) || 1));
  save();
}

export function remove(id) {
  lines = lines.filter((l) => l.id !== id);
  save();
}

export function clear() {
  lines = [];
  save();
}

export function count() {
  return lines.reduce((n, l) => n + (l.type === 'product' ? l.qty : 1), 0);
}

/** Labels a label-run line carries: one per vial, ten per kit. */
export const lineLabels = (line) => (line.type === 'label-run'
  ? line.designs.reduce((s, d) => s + d.kits * LABELS_PER_KIT, 0) : 0);

/** Price a line. Label runs need the ORDER's label rate (one rate for every label). */
export function priceLine(line, rate = 0) {
  if (line.type === 'product') {
    const each = unitPrice(line.sku, line.unit);
    return { each, total: round2(each * line.qty) };
  }
  const parts = line.designs.map((d) => priceDesign(d.sku, d.kits)).filter(Boolean);
  const product = round2(parts.reduce((s, p) => s + p.product, 0));
  const labels = parts.reduce((s, p) => s + p.labels, 0);
  const labelFee = round2(labels * rate);
  return { parts, product, labels, rate, labelFee, total: round2(product + labelFee) };
}

export function describe(line) {
  if (line.type === 'product') {
    const v = variant(line.sku);
    return {
      title: `${v.product.name} ${v.strength}`,
      meta: line.unit === 'kit' ? `Kit · ${KIT_VIALS} vials` : 'Single vial',
    };
  }
  const vials = line.designs.reduce((s, d) => s + d.kits * KIT_VIALS, 0);
  return {
    title: `Custom label run — ${line.brand}`,
    meta: `${line.designs.length} design${line.designs.length > 1 ? 's' : ''} · ${vials.toLocaleString()} labelled vials`,
    items: line.designs.map((d) => `${displayName(d.sku)} × ${d.kits} kit${d.kits > 1 ? 's' : ''}`),
  };
}

/** How the order will most likely be paid: card when card checkout is on, else crypto. */
export const defaultMethod = () => (cardMode() === 'off' ? 'crypto' : 'card');

/** Shipping for a payment method: the site's card rate, or Lily's rate for WhatsApp orders. */
export function shippingFor(method = defaultMethod()) {
  return method === 'crypto' ? SHIPPING_WHATSAPP : SHIPPING_FLAT;
}

export function snapshot(method = defaultMethod()) {
  const totalLabels = lines.reduce((s, l) => s + lineLabels(l), 0);
  const rate = totalLabels ? labelRate(totalLabels) : 0;
  const priced = lines.map((l) => ({ ...l, price: priceLine(l, rate), info: describe(l) }));
  const subtotal = round2(priced.reduce((s, l) => s + l.price.total, 0));
  const shipping = priced.length ? shippingFor(method) : 0;
  return {
    lines: priced,
    count: count(),
    subtotal,
    shipping,
    total: round2(subtotal + shipping),
    method,
    labels: totalLabels,
    labelRate: rate,
    hasLabelRun: priced.some((l) => l.type === 'label-run'),
  };
}
