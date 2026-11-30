// Read-only view of src/data/catalog.json (generated from core/price_sheets.py by
// tools/build_site_catalog.py). Every price the site shows is computed here from
// that file — carts store SKUs and quantities, never prices. The server re-prices
// every order regardless; these numbers are for display.
import data from '../../data/catalog.json';

export const CATALOG = data;
export const KIT_VIALS = data.kitVials;
// US shipping: two speeds (standard / overnight), the same for card checkout and
// for orders handed to WhatsApp, where Lily charges exactly these (core/shipping.py).
export const SHIPPING_OPTIONS = data.shipping.options;
export const DEFAULT_SHIPPING = data.shipping.default;
/** A shipping option by id ('standard' | 'overnight'); unknown ids get the default. */
export const shippingOption = (id) => SHIPPING_OPTIONS.find((o) => o.id === id)
  || SHIPPING_OPTIONS.find((o) => o.id === DEFAULT_SHIPPING);
/** Totals-row label: "Standard shipping · 2–5 business days" / "Overnight shipping". */
export const shippingLabel = (o) => (o.id === 'standard' ? `${o.name} shipping · ${o.detail}` : `${o.name} shipping`);
export const LABEL_RATES = data.labelRates;
// Custom labels are printed to order: any order with them takes about LABEL_ORDER_DAYS
// days. Labels on their own ship separately for LABELS_ONLY_SHIPPING, no overnight.
export const LABEL_ORDER_DAYS = data.shipping.labelOrderDays;
export const LABELS_ONLY_SHIPPING = data.shipping.labelsOnlyUsd;

const bySku = new Map();
const byId = new Map();
for (const p of data.products) {
  byId.set(p.id, p);
  for (const v of p.variants) bySku.set(v.sku, { ...v, product: p });
}

export const products = () => data.products;
export const categories = () => data.categories;
export const productById = (id) => byId.get(id) || null;
export const variant = (sku) => bySku.get(sku) || null;
export const allVariants = () => [...bySku.values()];

/** The most a kit of ten saves per vial against single vials, in whole percent. */
export function maxKitSavingPct() {
  let best = 0;
  for (const v of bySku.values()) best = Math.max(best, 1 - v.kitPrice / (v.vialPrice * KIT_VIALS));
  return Math.floor(best * 100 + 1e-9);
}

export function fromPrice(product) {
  return Math.min(...product.variants.map((v) => v.vialPrice));
}

/** Price per purchasable unit: a single vial, or a kit of 10. */
export function unitPrice(sku, unit) {
  const v = variant(sku);
  if (!v) return null;
  return unit === 'kit' ? v.kitPrice : v.vialPrice;
}

/** How much a kit saves against ten single vials. */
export function kitSaving(sku) {
  const v = variant(sku);
  if (!v) return 0;
  return v.vialPrice * KIT_VIALS - v.kitPrice;
}

export function displayName(sku) {
  const v = variant(sku);
  return v ? `${v.product.name} ${v.strength}` : sku;
}

// ── custom labels (rate card, core/white_label.TIERS — the one Lily quotes too) ─
// Labels for vials bought from us: one per vial, ten per kit; for now they ship
// SEPARATELY from the peptides, free. Labels on their own cost LABELS_ONLY_MULTIPLIER x
// the rate and ship for LABELS_ONLY_SHIPPING. Nothing is applied by us (yet).
// ONE tier covers every label on the order — both kinds — chosen by the order's total
// label count; no minimum; design, product and strength don't matter.
export const LABELS_PER_KIT = LABEL_RATES.labelsPerKit;
export const TOP_LABEL_RATE = LABEL_RATES.tiers[0].rate;
export const LOW_LABEL_RATE = LABEL_RATES.tiers[LABEL_RATES.tiers.length - 1].rate;
export const MIN_KITS_PER_DESIGN = 1;
export const LABELS_ONLY_MULTIPLIER = LABEL_RATES.labelsOnlyMultiplier;
/** Vial sizes a labels-only design can be printed for — the two the factory prints. */
export const LABEL_VIAL_SIZES = [3, 10];

const tierOf = (n) => LABEL_RATES.tiers.findIndex((t) => n >= t.min && (t.max == null || n <= t.max));

/** Per-label rate for an order carrying `totalLabels` labels in all (null for none). */
export function labelRate(totalLabels) {
  const i = tierOf(totalLabels);
  return i < 0 ? null : LABEL_RATES.tiers[i].rate;
}

export function labelTierIndex(totalLabels) { return tierOf(totalLabels); }

/** Per-label rate for labels bought WITHOUT the peptides they go on (null for none). */
export function labelsOnlyRate(totalLabels) {
  const r = labelRate(totalLabels);
  return r == null ? null : round2(r * LABELS_ONLY_MULTIPLIER);
}

/** The next cheaper tier above `totalLabels`, or null at the bottom rate. */
export function nextLabelTier(totalLabels) {
  const i = tierOf(totalLabels);
  return i >= 0 && i < LABEL_RATES.tiers.length - 1 ? LABEL_RATES.tiers[i + 1] : null;
}

/** The vials for one design of a label run. Label fees are priced per ORDER (cart.js). */
export function priceDesign(sku, kits) {
  const v = variant(sku);
  if (!v) return null;
  return { sku, kits, labels: kits * LABELS_PER_KIT, product: round2(v.kitPrice * kits) };
}

export const round2 = (n) => Math.round(n * 100) / 100;

const usd0 = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 });
const usd2 = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** $250 for whole dollars, $2,540.40 otherwise. */
export function money(n) {
  if (n == null || Number.isNaN(n)) return '—';
  return Number.isInteger(round2(n)) ? usd0.format(n) : usd2.format(n);
}

/** 50¢ under a dollar, $1.00 from a dollar up. */
export function cents(rate) {
  return rate >= 1 ? usd2.format(rate) : `${Math.round(rate * 100)}¢`;
}

export function searchText(p) {
  return [p.name, p.descriptor, ...(p.aka || []), ...p.variants.map((v) => v.strength)].join(' ').toLowerCase();
}
