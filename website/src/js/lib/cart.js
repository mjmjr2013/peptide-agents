// The cart. Lines hold WHAT was chosen (SKU, unit, quantity, design) and never a
// price — totals are recomputed from the catalog on every read, so an old cart in
// someone's browser can never carry a stale price into checkout.
import { variant, unitPrice, priceDesign, labelRate, shippingOption, shippingLabel, DEFAULT_SHIPPING, round2, KIT_VIALS, LABELS_PER_KIT, LABELS_ONLY_MULTIPLIER, LABEL_VIAL_SIZES, LABEL_ORDER_DAYS, LABELS_ONLY_SHIPPING, displayName } from './catalog.js';
import { cardMode } from './payments.js';

const KEY = 'northline.cart.v1';
const SHIP_KEY = 'northline.ship.v1';   // the shipping speed the buyer picked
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
  if (line.type === 'label-pack') return Array.isArray(line.labels) && line.labels.length > 0
    && line.labels.every((d) => d && typeof d.name === 'string' && d.name.trim() && d.qty > 0 && LABEL_VIAL_SIZES.includes(d.vialMl));
  return false;
}

let lines = load();
let speed = loadSpeed();

function loadSpeed() {
  let id = null;
  try { id = localStorage.getItem(SHIP_KEY); } catch { /* ignore */ }
  return shippingOption(id || DEFAULT_SHIPPING).id;
}

function save() {
  try { localStorage.setItem(KEY, JSON.stringify(lines)); } catch { /* private mode / full — cart lives for this page only */ }
  listeners.forEach((fn) => fn(snapshot()));
}

window.addEventListener('storage', (e) => {
  if (e.key === KEY) lines = load();
  else if (e.key === SHIP_KEY) speed = loadSpeed();
  else return;
  listeners.forEach((fn) => fn(snapshot()));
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

/** Peptides + custom labels: one brand design for several products. The vials ship from
 *  US stock at the chosen speed; their labels are printed to order and ship separately. */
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

/** Labels on their own: printed with the customer's own product text and shipped to
 *  them to apply — nothing from our stock. Priced at the labels-only rate. */
export function addLabelPack(pack) {
  const id = `k:${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
  lines.push({
    id,
    type: 'label-pack',
    brand: pack.brand || 'Custom label',
    template: pack.template,
    preview: pack.preview || null,
    designId: pack.designId,
    labels: pack.labels.map((d) => ({ name: d.name.trim(), strength: (d.strength || '').trim(), vialMl: d.vialMl, qty: Math.round(d.qty) })),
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

/** Labels a line carries: a label run has one per vial (ten per kit); a label pack
 *  has the quantities the customer chose. */
export const lineLabels = (line) => {
  if (line.type === 'label-run') return line.designs.reduce((s, d) => s + d.kits * LABELS_PER_KIT, 0);
  if (line.type === 'label-pack') return line.labels.reduce((s, d) => s + d.qty, 0);
  return 0;
};

/** Price a line. Label lines need the ORDER's label rate (one tier for every label);
 *  a label pack pays LABELS_ONLY_MULTIPLIER times it. */
export function priceLine(line, rate = 0) {
  if (line.type === 'product') {
    const each = unitPrice(line.sku, line.unit);
    return { each, total: round2(each * line.qty) };
  }
  if (line.type === 'label-pack') {
    const labels = lineLabels(line);
    const each = round2(rate * LABELS_ONLY_MULTIPLIER);
    const labelFee = round2(labels * each);
    return { parts: [], product: 0, labels, rate: each, labelFee, total: labelFee };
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
  if (line.type === 'label-pack') {
    const n = lineLabels(line);
    return {
      title: `Labels only — ${line.brand}`,
      meta: `${line.labels.length} design${line.labels.length > 1 ? 's' : ''} · ${n.toLocaleString()} labels, shipped to you`,
      items: line.labels.map((d) => `${[d.name, d.strength].filter(Boolean).join(' ')} × ${d.qty.toLocaleString()} (${d.vialMl} mL vial)`),
    };
  }
  const vials = line.designs.reduce((s, d) => s + d.kits * KIT_VIALS, 0);
  return {
    title: `Peptides + custom labels — ${line.brand}`,
    meta: `${line.designs.length} design${line.designs.length > 1 ? 's' : ''} · ${vials.toLocaleString()} vials, a label for each`,
    items: line.designs.map((d) => `${displayName(d.sku)} × ${d.kits} kit${d.kits > 1 ? 's' : ''}`),
  };
}

/** How the order will most likely be paid: card when card checkout is on, else crypto. */
export const defaultMethod = () => (cardMode() === 'off' ? 'crypto' : 'card');

/** The shipping speed the buyer picked ('standard' | 'overnight'). */
export const shippingSpeed = () => speed;

export function setShipping(id) {
  const next = shippingOption(id).id;
  if (next === speed) return;
  speed = next;
  try { localStorage.setItem(SHIP_KEY, speed); } catch { /* ignore */ }
  listeners.forEach((fn) => fn(snapshot()));
}

/** What a shipping speed costs. The same whichever way the order is paid — Lily
 *  charges these on WhatsApp too. */
export function shippingFor(id = speed) {
  return shippingOption(id).usd;
}

export function snapshot(method = defaultMethod()) {
  const totalLabels = lines.reduce((s, l) => s + lineLabels(l), 0);
  const rate = totalLabels ? labelRate(totalLabels) : 0;
  const priced = lines.map((l) => ({ ...l, price: priceLine(l, rate), info: describe(l) }));
  const subtotal = round2(priced.reduce((s, l) => s + l.price.total, 0));
  const ship = shippingOption(speed);
  // Vials from US stock ship at the chosen speed; labels on their own ship separately for
  // a flat LABELS_ONLY_SHIPPING (no overnight). A cart with both pays both.
  const hasStockItems = priced.some((l) => l.type === 'product' || l.type === 'label-run');
  const hasLabelPack = priced.some((l) => l.type === 'label-pack');
  const hasLabelRun = priced.some((l) => l.type === 'label-run');
  // The labels always travel on their own (printed to order, about LABEL_ORDER_DAYS days):
  // free when they come with peptides from us, LABELS_ONLY_SHIPPING when any are on their own.
  const shippingLines = [
    ...(hasStockItems ? [{ id: ship.id, label: shippingLabel(ship), usd: ship.usd }] : []),
    ...(hasLabelPack ? [{ id: 'labels', label: `Label shipping · about ${LABEL_ORDER_DAYS} days`, usd: LABELS_ONLY_SHIPPING }]
      : hasLabelRun ? [{ id: 'labels', label: `Labels ship separately · about ${LABEL_ORDER_DAYS} days`, usd: 0 }] : []),
  ];
  const shipping = round2(shippingLines.reduce((s, x) => s + x.usd, 0));
  return {
    lines: priced,
    count: count(),
    subtotal,
    shipping,
    ship,
    shippingLines,
    hasStockItems,
    total: round2(subtotal + shipping),
    method,
    labels: totalLabels,
    labelRate: rate,
    labelsOnlyRate: round2(rate * LABELS_ONLY_MULTIPLIER),
    hasLabelRun,
    hasLabelPack,
    labelDays: LABEL_ORDER_DAYS,
    hasProducts: priced.some((l) => l.type === 'product'),
  };
}
