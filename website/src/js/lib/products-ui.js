// Product cards and the product sheet (detail dialog with a live 3D vial). Shared
// by the home page teaser and the shop.
import { productById, fromPrice, money, KIT_VIALS, kitSaving, categories, variant, shippingOption } from './catalog.js';
import * as cart from './cart.js';
import { addedToCart, esc, icons } from './ui.js';
import { lockScroll } from './motion.js';
import { snapshot, cachedSnapshot } from '../vial/snapshots.js';
import { inStock, restocking, onStock } from './stock.js';
import { waLink } from './whatsapp.js';

const catName = (id) => categories().find((c) => c.id === id)?.name || '';

export function productCard(p, { tag } = {}) {
  const sizes = p.variants.map((v) => v.strength).join(' · ');
  const first = p.variants[0];
  const cached = cachedSnapshot(first.sku, 'dark');
  const media = cached
    ? `<img src="${cached}" alt="" loading="lazy">`
    : `<span class="ph"></span><img data-snap="${first.sku}" alt="" hidden>`;
  return `<button class="pcard" type="button" data-product="${p.id}" aria-label="${esc(p.name)} — view options">
    <div class="pcard-media">${tag ? `<span class="badge pcard-tag">${esc(tag)}</span>` : ''}<span class="badge pcard-stock" hidden>Restocking</span>${media}</div>
    <div class="pcard-body">
      <span class="pcard-name">${esc(p.name)}</span>
      <span class="pcard-desc">${esc(p.descriptor)}</span>
      <div class="pcard-foot">
        <span class="pcard-price">from <b>${money(fromPrice(p))}</b> / vial<br><span class="pcard-sizes">${esc(sizes)}</span></span>
        <span class="pcard-go" aria-hidden="true">${icons.arrow}</span>
      </div>
    </div>
  </button>`;
}

/** Show "Restocking" on cards with no strength on sale; follows stock as it arrives. */
const stockBound = new WeakSet();
function applyStock(root) {
  root.querySelectorAll('[data-product]').forEach((card) => {
    const p = productById(card.dataset.product);
    const badge = card.querySelector('.pcard-stock');
    if (!p || !badge) return;
    const out = p.variants.every((v) => restocking(v.sku));
    badge.hidden = !out;
    card.classList.toggle('is-restocking', out);
  });
}
export function markStock(root = document) {
  if (stockBound.has(root)) { applyStock(root); return; }
  stockBound.add(root);
  onStock(() => applyStock(root));
}

/** Render vial pictures as cards scroll near the viewport (one WebGL pass each). */
export function hydrateSnapshots(root = document) {
  const imgs = [...root.querySelectorAll('img[data-snap]')];
  if (!imgs.length) return;
  // watch the (visible) media box — a hidden <img> never reports as intersecting
  const io = new IntersectionObserver((entries) => {
    entries.forEach((e) => {
      if (!e.isIntersecting) return;
      io.unobserve(e.target);
      const img = e.target.querySelector('img[data-snap]');
      if (!img) return;
      const sku = img.dataset.snap;
      snapshot(sku, 'dark').then((url) => {
        const ph = img.parentElement?.querySelector('.ph');
        if (url) { img.src = url; }
        else { img.src = variant(sku).label; img.classList.add('is-label'); }
        img.hidden = false;
        img.removeAttribute('data-snap');
        img.style.opacity = '0';
        requestAnimationFrame(() => { img.style.opacity = '1'; ph?.remove(); });
      });
    });
  }, { rootMargin: '300px 0px' });
  imgs.forEach((i) => io.observe(i.parentElement));
}

/** The "we label your vials" strips: three sample brands' labels, fanned out. Drawn
 *  with the studio's own label renderer, only once the strip is near the viewport. */
export function drawLabelFans(root = document) {
  const fans = [...root.querySelectorAll('[data-label-fan]')];
  if (!fans.length) return;
  const io = new IntersectionObserver(async (entries) => {
    const near = entries.filter((e) => e.isIntersecting).map((e) => e.target);
    if (!near.length) return;
    near.forEach((el) => io.unobserve(el));
    const { drawLabel, sampleDesigns, fontsReady } = await import('../vial/label.js');
    await fontsReady();
    const designs = sampleDesigns();
    near.forEach((el) => el.querySelectorAll('canvas').forEach((c, i) => {
      drawLabel(c.getContext('2d'), designs[i % designs.length]);
    }));
  }, { rootMargin: '400px 0px' });
  fans.forEach((el) => io.observe(el));
}

// ── product sheet ────────────────────────────────────────────────────────────
let sheet, scrim, viewer, state;

async function ensureViewer(canvas) {
  if (viewer) return viewer;
  try {
    const { VialStage, VialModel, attachRotate } = await import('../vial/stage.js');
    const stage = new VialStage(canvas, { maxDpr: 2 });
    const model = new VialModel({ tone: 'light', floor: 'shadow', cap: '#1a2a4c' });
    stage.root.add(model.group);
    const rot = attachRotate(canvas, model.spin, { auto: 0.35, start: -0.2 });
    stage.ticks.add((dt) => rot.tick(dt));
    const textures = new Map();
    viewer = {
      stage, model, rot,
      async show(sku) {
        const v = variant(sku);
        model.set({ size: v.vialMl >= 10 ? '10ml' : '3ml', contents: v.form === 'liquid' ? 'liquid' : 'powder' });
        if (!textures.has(sku)) textures.set(sku, await stage.loadTexture(v.label));
        model.setLabel(textures.get(sku));
        stage.resize();
        stage.frame(model.height, { fill: 0.64 });
      },
    };
    stage.onResize = () => stage.frame(model.height, { fill: 0.64 });
    stage.start();
    return viewer;
  } catch {
    canvas.replaceWith(Object.assign(document.createElement('div'), { className: 'sheet-fallback' }));
    return null;
  }
}

function buildSheet() {
  onStock(() => { if (sheet?.classList.contains('is-open') && state) renderBody(); });
  scrim = document.createElement('div');
  scrim.className = 'scrim';
  sheet = document.createElement('div');
  sheet.className = 'sheet';
  sheet.setAttribute('data-lenis-prevent', '');   // scrolls inside the locked page (Lenis)
  sheet.setAttribute('role', 'dialog');
  sheet.setAttribute('aria-modal', 'true');
  sheet.setAttribute('aria-labelledby', 'sheet-title');
  sheet.innerHTML = `
    <button class="icon-btn close" type="button" data-close aria-label="Close">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>
    </button>
    <div class="sheet-media"><canvas role="img" aria-label="3D vial preview"></canvas><span class="try-hint small">Drag to turn</span></div>
    <div class="sheet-body" data-body></div>`;
  document.body.append(scrim, sheet);
  scrim.addEventListener('click', closeProductSheet);
  sheet.querySelector('[data-close]').addEventListener('click', closeProductSheet);
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && sheet.classList.contains('is-open')) closeProductSheet(); });
  sheet.addEventListener('click', onSheetClick);
}

function renderBody() {
  const { p, sku, unit, qty } = state;
  const v = variant(sku);
  const save = kitSaving(sku);
  const each = unit === 'kit' ? v.kitPrice : v.vialPrice;
  const body = sheet.querySelector('[data-body]');
  body.innerHTML = `
    <span class="badge">${esc(catName(p.category))}</span>
    <h2 id="sheet-title">${esc(p.name)}</h2>
    <p class="sheet-desc">${esc(p.descriptor)}</p>
    ${p.variants.length > 1 ? `<div class="opt-group"><span class="label">Strength</span><div class="sizes">
      ${p.variants.map((x) => `<button class="size-btn" type="button" data-sku="${x.sku}" aria-pressed="${x.sku === sku}">${esc(x.strength)}</button>`).join('')}
    </div></div>` : `<div class="opt-group"><span class="label">Strength</span><div class="sizes"><span class="size-btn" aria-pressed="true">${esc(v.strength)}</span></div></div>`}
    <div class="opt-group"><span class="label">Buy</span><div class="units">
      <button class="unit-opt" type="button" data-unit="vial" aria-pressed="${unit === 'vial'}">
        <span><strong>Single vial</strong><small>${v.vialMl} mL vial</small></span>
        <span class="p">${money(v.vialPrice)}</span>
      </button>
      <button class="unit-opt" type="button" data-unit="kit" aria-pressed="${unit === 'kit'}">
        <span><strong>Kit · ${KIT_VIALS} vials</strong><small>${money(v.kitPrice / KIT_VIALS)} per vial</small></span>
        <span class="p">${money(v.kitPrice)}${save > 0 ? `<span class="save">Save ${money(save)}</span>` : ''}</span>
      </button>
    </div></div>
    ${inStock(sku) ? `<div class="buy-row">
      <div class="stepper stepper--lg" role="group" aria-label="Quantity">
        <button type="button" data-q="-1" aria-label="Decrease">${icons.minus}</button>
        <output>${qty}</output>
        <button type="button" data-q="1" aria-label="Increase">${icons.plus}</button>
      </div>
      <button class="btn btn--navy btn--lg" type="button" data-add>Add to cart — ${money(each * qty)}</button>
    </div>` : `<div class="restock-box">
      <strong>${restocking(sku) ? 'Restocking' : 'Checking stock…'}</strong>
      <p>This one goes back on sale here as soon as new stock is released.</p>
      <a class="btn btn--outline btn--sm" target="_blank" rel="noopener" href="${waLink(`Hi — when will ${p.name} ${v.strength} be back in stock?`)}">Ask about timing on WhatsApp</a>
    </div>`}
    <div class="sheet-meta">
      <div><span>Form</span><b>${v.form === 'liquid' ? 'Liquid' : 'Lyophilized powder'} · ${v.vialMl} mL vial</b></div>
      <div><span>Ships</span><b>From US stock · ${money(shippingOption('standard').usd)} standard (${esc(shippingOption('standard').detail)}) or ${money(shippingOption('overnight').usd)} overnight</b></div>
      <div><span>Testing</span><b>Third-party, on a rolling basis · <a href="/coa/" style="text-decoration:underline;text-underline-offset:3px">lab results</a></b></div>
    </div>
    <a class="wl-link" href="/studio/?sku=${encodeURIComponent(sku)}">
      <span><strong>Put your brand on this vial</strong><small>50¢ a label, no minimums — shipped free with your order</small></span>
      ${icons.arrow}
    </a>
    <p class="tiny muted" style="margin:18px 0 0">For laboratory research use only. Not for human or veterinary use.</p>`;
}

function onSheetClick(e) {
  const t = e.target.closest('[data-sku],[data-unit],[data-q],[data-add]');
  if (!t) return;
  if (t.dataset.sku) { state.sku = t.dataset.sku; renderBody(); viewer?.show(state.sku); }
  else if (t.dataset.unit) { state.unit = t.dataset.unit; renderBody(); }
  else if (t.dataset.q) { state.qty = Math.max(1, Math.min(99, state.qty + Number(t.dataset.q))); renderBody(); }
  else if (t.hasAttribute('data-add')) {
    if (!inStock(state.sku)) { renderBody(); return; }
    const v = variant(state.sku);
    cart.addProduct(state.sku, state.unit, state.qty);
    closeProductSheet(true);
    addedToCart(`${v.product.name} ${v.strength}`);
  }
}

export async function openProductSheet(id, sku) {
  const p = productById(id);
  if (!p) return;
  if (!sheet) buildSheet();
  state = { p, sku: sku && p.variants.some((v) => v.sku === sku) ? sku : p.variants[0].sku, unit: 'vial', qty: 1 };
  renderBody();
  scrim.classList.add('is-open');
  sheet.classList.add('is-open');
  lockScroll(true);
  history.replaceState(null, '', `#p=${p.id}`);
  const canvas = sheet.querySelector('.sheet-media canvas');
  const vw = canvas ? await ensureViewer(canvas) : viewer;
  vw?.show(state.sku);
  setTimeout(() => sheet.querySelector('[data-add]')?.focus({ preventScroll: true }), 120);
}

export function closeProductSheet(keepLock) {
  if (!sheet) return;
  scrim.classList.remove('is-open');
  sheet.classList.remove('is-open');
  if (keepLock !== true) lockScroll(false);
  else lockScroll(false);
  if (location.hash.startsWith('#p=')) history.replaceState(null, '', location.pathname + location.search);
}

/** Open the sheet from a #p=<id> link (e.g. /shop/#p=glp-3-rt). */
export function openFromHash() {
  const m = location.hash.match(/^#p=([\w-]+)/);
  if (m && productById(m[1])) openProductSheet(m[1]);
}

export function bindProductClicks(root = document) {
  root.addEventListener('click', (e) => {
    const card = e.target.closest('[data-product]');
    if (card) openProductSheet(card.dataset.product);
  });
}
