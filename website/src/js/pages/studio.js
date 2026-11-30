import { boot } from '../lib/boot.js';
import '../../styles/controls.css';
import '../../styles/studio.css';
import * as cart from '../lib/cart.js';
import {
  products, variant, priceDesign, money, cents, MIN_KITS_PER_DESIGN, LABELS_PER_KIT, labelRate, nextLabelTier, round2, searchText,
  labelsOnlyRate, LABELS_ONLY_MULTIPLIER, LABEL_VIAL_SIZES, TOP_LABEL_RATE,
} from '../lib/catalog.js';
import { addedToCart, esc, icons, toast, segmented } from '../lib/ui.js';
import { inStock, restocking, anyInStock, stockState, onStock } from '../lib/stock.js';
import { idbGet, idbSet } from '../lib/idb.js';
import {
  drawLabel, labelCanvas, renderLabel, defaultDesign, TEMPLATES, PALETTES, loadLogo, paletteFromLogo, fontsReady,
} from '../vial/label.js';

boot();

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const DRAFT = 'nl.studio.draft';
const params = new URLSearchParams(location.search);
const isMobile = () => window.innerWidth <= 1020;
const MAX_KITS = 500;
const MAX_LABELS = 100000;

const S = {
  design: defaultDesign({ brand: 'Your Clinic' }),
  paletteId: PALETTES[0].id,
  logoPalette: null,
  logoSrc: null,      // the original file, so "remove white background" can be undone
  removeWhite: true,
  designs: [],        // [{ sku, kits }] — one design per product + strength
  // What the labels are for: 'applied' = vials bought from us (labels ship separately,
  // free — we do not apply them yet), 'loose' = labels on their own (double the rate).
  mode: 'applied',
  loose: [],          // [{ id, name, strength, vialMl, qty }] — labels-only designs
  preview: null,      // a SKU (applied) or a loose row id (loose)
  editId: null,
};

// ── elements ─────────────────────────────────────────────────────────────────
const studioEl = $('.studio');
const flat = $('.flat-canvas');
const label = labelCanvas(1408);
const lctx = label.getContext('2d');
flat.width = label.width; flat.height = label.height;
const fctx = flat.getContext('2d');
const pickEl = $('[data-pick]');
const designsEl = $('[data-designs]');
const summaryEl = $('[data-summary]');
const addBtn = $('[data-add]');
const barAdd = $('[data-bar-add]');
const barTotal = $('[data-bar-total]');
const barLabel = $('[data-bar-label]');
const looseEl = $('[data-loose]');

const previewSku = () => (S.preview && S.designs.some((d) => d.sku === S.preview))
  ? S.preview : (S.designs[0]?.sku || (variant(params.get('sku')) ? params.get('sku') : 'BC10'));
const designFor = (sku) => {
  const v = variant(sku);
  return { ...S.design, product: v.product.name, strength: v.strength };
};

// ── labels-only rows ─────────────────────────────────────────────────────────
const newId = () => Math.random().toString(36).slice(2, 8);
const blankRow = () => ({ id: newId(), name: '', strength: '', vialMl: LABEL_VIAL_SIZES[0], qty: 100 });
const clampQty = (n) => Math.max(1, Math.min(MAX_LABELS, Math.round(Number(n)) || 1));
const cleanRow = (r) => ({
  id: String(r?.id || newId()), name: String(r?.name || ''), strength: String(r?.strength || ''),
  vialMl: LABEL_VIAL_SIZES.includes(r?.vialMl) ? r.vialMl : LABEL_VIAL_SIZES[0], qty: clampQty(r?.qty),
});
const rowReady = (r) => !!r.name.trim() && r.qty >= 1;
const rowById = (id) => S.loose.find((r) => r.id === id);
const previewRow = () => rowById(S.preview) || S.loose[0] || null;
const designForRow = (r) => ({ ...S.design, product: r?.name.trim() || 'Product name', strength: r?.strength.trim() || '' });

/** What the stage shows: the label design and the vial it goes on. */
function current() {
  if (S.mode === 'loose') {
    const r = previewRow();
    return { design: designForRow(r), vialMl: r?.vialMl || LABEL_VIAL_SIZES[0], form: 'powder' };
  }
  const sku = previewSku();
  const v = variant(sku);
  return { design: designFor(sku), vialMl: v.vialMl, form: v.form };
}

// ── 3D ───────────────────────────────────────────────────────────────────────
let tex = null, vial = null, stage = null;
async function init3d() {
  const canvas = $('.studio-canvas');
  try {
    const { VialStage, VialModel, attachRotate } = await import('../vial/stage.js');
    stage = new VialStage(canvas, { maxDpr: 2 });
    tex = stage.texture(label);
    vial = new VialModel({ tone: 'dark', floor: 'glow', cap: '#13284c', label: tex });
    stage.root.add(vial.group);
    const rot = attachRotate(canvas, vial.spin, { auto: 0.3, start: 0 });
    stage.ticks.add((dt) => rot.tick(dt));
    stage.onResize = () => stage.frame(vial.height, { fill: isMobile() ? 0.5 : 0.56, centerY: vial.height * (isMobile() ? 0.6 : 0.5) });
    stage.resize();
    stage.start();
    paint();
    if (import.meta.env.DEV) window.__studio = { stage, vial };
  } catch {
    studioEl.classList.add('is-flat');
    $('[data-view]').hidden = true;
  }
}

function syncVial(vialMl, form) {
  if (!vial) return;
  const size = vialMl >= 10 ? '10ml' : '3ml';
  const contents = form === 'liquid' ? 'liquid' : 'powder';
  if (vial.opts.size !== size || vial.opts.contents !== contents) {
    vial.set({ size, contents });
    vial.setLabel(tex);
    stage.resize();
  }
  $('[data-vial-note]').textContent = `${vialMl} mL vial · ${studioEl.classList.contains('is-flat') ? 'flat label' : 'drag to turn'}`;
}

// ── painting ─────────────────────────────────────────────────────────────────
let raf = 0;
const schedule = () => { if (!raf) raf = requestAnimationFrame(() => { raf = 0; paint(); }); };

function paint() {
  const cur = current();
  drawLabel(lctx, cur.design);
  fctx.clearRect(0, 0, flat.width, flat.height);
  fctx.drawImage(label, 0, 0);
  if (tex) tex.needsUpdate = true;
  syncVial(cur.vialMl, cur.form);
  drawTemplateThumbs();
  drawDesignThumbs();
  drawLooseThumbs();
  renderPreviewChips();
  persist();
}

function drawTemplateThumbs() {
  const d = current().design;
  $$('[data-tpl] canvas').forEach((c) => drawLabel(c.getContext('2d'), { ...d, template: c.dataset.t }));
}

function drawLooseThumbs() {
  $$('[data-loose-thumb]').forEach((c) => {
    const r = rowById(c.dataset.looseThumb);
    if (r) drawLabel(c.getContext('2d'), designForRow(r));
  });
}

function drawDesignThumbs() {
  $$('[data-thumb]').forEach((c) => drawLabel(c.getContext('2d'), designFor(c.dataset.thumb)));
}

// ── persistence ──────────────────────────────────────────────────────────────
let saveTimer;
function persist() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    const { logo, ...rest } = S.design;
    try {
      localStorage.setItem(DRAFT, JSON.stringify({ ...rest, paletteId: S.paletteId, removeWhite: S.removeWhite, designs: S.designs, mode: S.mode, loose: S.loose, preview: S.preview, hasLogo: !!logo }));
    } catch { /* storage full or blocked */ }
  }, 250);
}

async function canvasFromDataURL(url) {
  const img = new Image();
  img.src = url;
  await img.decode();
  const c = document.createElement('canvas');
  c.width = img.naturalWidth; c.height = img.naturalHeight;
  c.getContext('2d').drawImage(img, 0, 0);
  return c;
}

async function restore() {
  const edit = params.get('edit');
  if (edit) {
    const rec = await idbGet(`nl.design.${edit}`);
    if (rec) {
      Object.assign(S.design, rec.design);
      S.design.logo = rec.logo ? await canvasFromDataURL(rec.logo) : null;
      S.designs = (rec.designs || []).filter((d) => variant(d.sku));
      S.mode = rec.mode === 'loose' ? 'loose' : 'applied';
      S.loose = (rec.loose || []).map(cleanRow);
      S.editId = edit;
      S.paletteId = 'custom';
      if (S.design.logo) S.logoPalette = paletteFromLogo(S.design.logo);
      return;
    }
  }
  let draft = null;
  try { draft = JSON.parse(localStorage.getItem(DRAFT) || 'null'); } catch { /* ignore */ }
  if (draft) {
    const { paletteId, removeWhite, designs, mode, loose, preview, hasLogo, from, ...rest } = draft;
    Object.assign(S.design, rest);
    S.paletteId = paletteId || S.paletteId;
    S.removeWhite = removeWhite !== false;
    S.designs = (designs || []).filter((d) => variant(d.sku));
    S.mode = mode === 'loose' ? 'loose' : 'applied';
    S.loose = (Array.isArray(loose) ? loose : []).map(cleanRow);
    S.preview = preview || null;
    if (hasLogo) {
      S.logoSrc = await idbGet('nl.studio.logoSrc');
      if (S.logoSrc) await applyLogo(false);
      else {
        const processed = await idbGet('nl.studio.logo');
        if (processed) { S.design.logo = await canvasFromDataURL(processed); S.logoPalette = paletteFromLogo(S.design.logo); }
      }
    }
  }
  const sku = params.get('sku');
  if (variant(sku)) {
    S.mode = 'applied';                       // came from a product: label our vials
    if (!S.designs.some((d) => d.sku === sku)) S.designs.push({ sku, kits: MIN_KITS_PER_DESIGN });
    S.preview = sku;
  } else if (params.get('mode') === 'labels') S.mode = 'loose';
  if (S.mode === 'loose' && !S.loose.length) S.loose.push(blankRow());
}

// ── logo ─────────────────────────────────────────────────────────────────────
const dropTitle = $('[data-drop-title]');
const logoRow = $('[data-logo-row]');

async function applyLogo(adoptPalette) {
  const blob = await (await fetch(S.logoSrc)).blob();
  const { canvas } = await loadLogo(blob, { removeWhite: S.removeWhite });
  S.design.logo = canvas;
  S.logoPalette = paletteFromLogo(canvas);
  if (adoptPalette) { S.paletteId = 'logo'; Object.assign(S.design, S.logoPalette); }
  idbSet('nl.studio.logo', canvas.toDataURL('image/png'));
}

function renderLogo() {
  const has = !!S.design.logo;
  logoRow.hidden = !has;
  $('[data-drop]').classList.toggle('has-file', has);
  dropTitle.textContent = has ? 'Replace logo' : 'Upload your logo';
  $('[data-white-wrap]').hidden = !S.logoSrc;
  $('[data-white]').checked = S.removeWhite;
  const scale = $('[data-scale]');
  scale.value = S.design.logoScale;
  scale.style.setProperty('--fill', `${((S.design.logoScale - 0.5) / 0.95) * 100}%`);
  if (has) {
    const c = $('[data-logo-thumb]');
    const x = c.getContext('2d');
    x.clearRect(0, 0, c.width, c.height);
    const img = S.design.logo;
    const s = Math.min(c.width / img.width, c.height / img.height) * 0.9;
    x.drawImage(img, (c.width - img.width * s) / 2, (c.height - img.height * s) / 2, img.width * s, img.height * s);
  }
}

async function useFile(file) {
  if (!file || !file.type.startsWith('image/')) { toast('Please choose a PNG, SVG or JPG image'); return; }
  if (file.size > 12 * 1024 * 1024) { toast('That image is over 12 MB — please use a smaller file'); return; }
  dropTitle.textContent = 'Reading your logo…';
  try {
    S.logoSrc = await new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = rej; r.readAsDataURL(file); });
    await idbSet('nl.studio.logoSrc', S.logoSrc);
    await applyLogo(true);
    renderLogo(); renderSwatches(); schedule();
    toast('Logo added — colours matched to it');
  } catch {
    dropTitle.textContent = 'Upload your logo';
    toast('That file could not be read as an image');
  }
}

function initLogo() {
  const drop = $('[data-drop]');
  const input = $('[data-file]');
  input.addEventListener('change', () => useFile(input.files[0]));
  ['dragenter', 'dragover'].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add('is-over'); }));
  ['dragleave', 'drop'].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove('is-over'); }));
  drop.addEventListener('drop', (e) => useFile(e.dataTransfer.files[0]));
  $('[data-scale]').addEventListener('input', (e) => { S.design.logoScale = Number(e.target.value); renderLogo(); schedule(); });
  $('[data-white]').addEventListener('change', async (e) => {
    S.removeWhite = e.target.checked;
    if (S.logoSrc) { await applyLogo(S.paletteId === 'logo'); renderLogo(); renderSwatches(); schedule(); }
  });
  $('[data-logo-remove]').addEventListener('click', () => {
    S.design.logo = null; S.logoSrc = null; S.logoPalette = null;
    if (S.paletteId === 'logo') { S.paletteId = PALETTES[0].id; Object.assign(S.design, PALETTES[0]); }
    idbSet('nl.studio.logoSrc', null); idbSet('nl.studio.logo', null);
    input.value = '';
    renderLogo(); renderSwatches(); schedule();
  });
}

// ── text fields + selects ────────────────────────────────────────────────────
function initFields() {
  $$('[data-f]').forEach((el) => {
    el.value = S.design[el.dataset.f] ?? '';
    el.addEventListener(el.tagName === 'SELECT' ? 'change' : 'input', () => {
      S.design[el.dataset.f] = el.value.trim() === '' && el.dataset.f === 'brand' ? '' : el.value;
      $('[data-qr-field]').hidden = S.design.left !== 'qr';
      schedule(); renderSummary();
    });
  });
  $('[data-qr-field]').hidden = S.design.left !== 'qr';
}

// ── style ────────────────────────────────────────────────────────────────────
function renderTemplates() {
  $('[data-templates]').innerHTML = TEMPLATES.map((t) => `
    <button class="tpl" type="button" data-tpl="${t.id}" aria-pressed="${S.design.template === t.id}">
      <canvas width="352" height="200" data-t="${t.id}"></canvas>
      <strong>${esc(t.name)}</strong><small>${esc(t.note)}</small>
    </button>`).join('');
}

function renderSwatches() {
  const list = [...(S.logoPalette ? [{ id: 'logo', name: 'Match my logo', ...S.logoPalette }] : []), ...PALETTES];
  $('[data-swatches]').innerHTML = list.map((p) => `<button class="swatch" type="button" data-pal="${p.id}" ${p.id === 'logo' ? 'data-logo' : ''}
    style="background:${p.primary}" aria-label="${esc(p.name)}" title="${esc(p.name)}" aria-pressed="${p.id === S.paletteId}"></button>`).join('');
  $('[data-color="primary"]').value = S.design.primary;
  $('[data-color="accent"]').value = S.design.accent;
}

function initStyle() {
  renderTemplates();
  renderSwatches();
  $('[data-templates]').addEventListener('click', (e) => {
    const b = e.target.closest('[data-tpl]');
    if (!b) return;
    S.design.template = b.dataset.tpl;
    $$('[data-tpl]').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
    schedule();
  });
  $('[data-swatches]').addEventListener('click', (e) => {
    const b = e.target.closest('[data-pal]');
    if (!b) return;
    S.paletteId = b.dataset.pal;
    const p = S.paletteId === 'logo' ? S.logoPalette : PALETTES.find((x) => x.id === S.paletteId);
    Object.assign(S.design, { primary: p.primary, accent: p.accent, bg: p.bg, ink: p.ink });
    renderSwatches(); schedule();
  });
  $$('[data-color]').forEach((inp) => inp.addEventListener('input', () => {
    S.design[inp.dataset.color] = inp.value;
    S.paletteId = 'custom';
    $$('[data-pal]').forEach((x) => x.setAttribute('aria-pressed', 'false'));
    schedule();
  }));
  const font = segmented($('[data-font]'), (b) => { S.design.font = b.dataset.fontId; schedule(); });
  font.set((b) => b.dataset.fontId === S.design.font);
}

// ── products ─────────────────────────────────────────────────────────────────
let needle = '';
function renderPick() {
  const list = products().filter((p) => !needle || searchText(p).includes(needle));
  pickEl.innerHTML = list.map((p) => `
    <div class="pick-row">
      <div><div class="pick-name">${esc(p.name)}</div><div class="pick-desc">${esc(p.descriptor)}</div></div>
      <div class="pick-sizes">${p.variants.map((v) => {
        const out = restocking(v.sku) && !S.designs.some((d) => d.sku === v.sku);
        return `<button type="button" data-toggle="${v.sku}" aria-pressed="${S.designs.some((d) => d.sku === v.sku)}" ${out ? 'disabled title="Restocking — goes on sale when its tested lot is released"' : ''}>${esc(v.strength)}</button>`;
      }).join('')}</div>
    </div>`).join('') || '<p class="pick-empty">No product matches that search.</p>';
}

/** Labels already in the cart from OTHER designs (both kinds) — the tier covers the whole order. */
function otherCartLabels() {
  return cart.snapshot().lines
    .filter((l) => (l.type === 'label-run' || l.type === 'label-pack') && l.designId !== S.editId)
    .reduce((s, l) => s + cart.lineLabels(l), 0);
}

/** Labels on their own: the customer's rows, at the labels-only rate for the order's tier. */
function loosePricing() {
  const rows = S.loose.filter(rowReady);
  const labels = rows.reduce((s, r) => s + r.qty, 0);
  const other = otherCartLabels();
  const rate = labelsOnlyRate(Math.max(1, labels + other));
  return { rows, labels, other, rate, total: round2(labels * rate) };
}

function runPricing() {
  const parts = S.designs.map((d) => priceDesign(d.sku, d.kits)).filter(Boolean);
  const labels = parts.reduce((s, p) => s + p.labels, 0);
  const other = otherCartLabels();
  const rate = labels ? labelRate(labels + other) : 0;
  const product = round2(parts.reduce((s, p) => s + p.product, 0));
  const labelFee = round2(labels * rate);
  return { parts, labels, other, rate, product, labelFee, total: round2(product + labelFee) };
}

function renderDesigns() {
  if (!S.designs.length) { designsEl.innerHTML = ''; return; }
  const current = previewSku();
  const { rate } = runPricing();
  designsEl.innerHTML = `<div class="designs-title">Your designs · ${S.designs.length}</div>` + S.designs.map((d) => {
    const v = variant(d.sku);
    const pr = priceDesign(d.sku, d.kits);
    return `<div class="design-row ${d.sku === current ? 'is-preview' : ''}" data-preview="${d.sku}" title="Preview on the vial">
      <canvas width="296" height="168" data-thumb="${d.sku}" aria-hidden="true"></canvas>
      <div>
        <div class="design-name">${esc(v.product.name)} ${esc(v.strength)}</div>
        <div class="design-meta">${d.kits} kit${d.kits > 1 ? 's' : ''} · <b>${pr.labels.toLocaleString()}</b> labels at ${cents(rate)}</div>
      </div>
      <div class="design-side">
        <span class="design-price">${money(pr.product + pr.labels * rate)}</span>
        <div class="stepper" role="group" aria-label="Kits of ${LABELS_PER_KIT} for ${esc(v.product.name)} ${esc(v.strength)}">
          <button type="button" data-kits="-1" data-sku="${d.sku}" aria-label="One kit fewer">${icons.minus}</button>
          <output>${d.kits}</output>
          <button type="button" data-kits="1" data-sku="${d.sku}" aria-label="One kit more">${icons.plus}</button>
        </div>
      </div>
    </div>`;
  }).join('');
  drawDesignThumbs();
}

function renderPreviewChips() {
  const el = $('[data-preview-chips]');
  if (S.mode === 'loose') {
    const cur = previewRow()?.id;
    el.innerHTML = S.loose.length > 1 ? S.loose.map((r, i) => `<button type="button" data-preview="${r.id}" aria-pressed="${r.id === cur}">${esc(r.name.trim() || `Label ${i + 1}`)}</button>`).join('') : '';
    return;
  }
  const current = previewSku();
  el.innerHTML = S.designs.length > 1 ? S.designs.map((d) => {
    const v = variant(d.sku);
    return `<button type="button" data-preview="${d.sku}" aria-pressed="${d.sku === current}">${esc(v.product.name)} ${esc(v.strength)}</button>`;
  }).join('') : '';
}

function renderStockNote() {
  const el = $('[data-stock-note]');
  const st = stockState();
  el.hidden = st.status === 'loading' || (st.status === 'ok' && anyInStock());
  el.textContent = st.status === 'error'
    ? "We couldn't check stock just now. You can keep designing — try again in a minute to add your run."
    : "We're restocking. Products go back on sale here as new stock is released. Design your label now — it's saved on this device.";
}

function renderLooseSummary() {
  const { rows, labels, other, rate, total } = loosePricing();
  const all = labels + other;
  const next = labels ? nextLabelTier(all) : null;
  const toNext = next ? next.min - all : 0;
  const ready = rows.length > 0 && (!!S.design.brand?.trim() || !!S.design.logo);
  summaryEl.innerHTML = rows.length ? `
    <div class="sum-lines">${rows.map((r) => `<div><span>${esc([r.name.trim(), r.strength.trim()].filter(Boolean).join(' '))} · ${r.vialMl} mL · ${r.qty.toLocaleString()} labels</span><span>${money(r.qty * rate)}</span></div>`).join('')}</div>
    <div class="totals">
      <div class="row"><span>Labels · ${labels.toLocaleString()} × ${cents(rate)} · shipped to you</span><span>${money(total)}</span></div>
      <div class="row total"><span>Total</span><span>${money(total)}</span></div>
    </div>
    ${other ? `<p class="sum-note">Your rate counts the ${other.toLocaleString()} labels already in your cart.</p>` : ''}
    ${next ? `<p class="sum-note sum-next">Add ${toNext.toLocaleString()} more label${toNext > 1 ? 's' : ''} and every label drops to ${cents(round2(next.rate * LABELS_ONLY_MULTIPLIER))}.</p>` : ''}
    <p class="sum-note sum-upsell">Buying the peptides from us too? With them, these labels would be ${cents(round2(rate / LABELS_ONLY_MULTIPLIER))} each at this volume — and ship free. <button class="link-btn" type="button" data-switch="applied">Order them with peptides</button></p>`
    : '<p class="sum-empty">Give at least one label a product name in step 3 to see your price.</p>';
  addBtn.disabled = barAdd.disabled = !ready;
  addBtn.textContent = S.editId ? `Update cart — ${money(total)}` : (rows.length ? `Add labels to cart — ${money(total)}` : 'Add labels to cart');
  barTotal.textContent = money(total);
}

function renderSummary() {
  if (S.mode === 'loose') { renderLooseSummary(); return; }
  const { parts, labels: vials, other, rate, product, labelFee: labels, total } = runPricing();
  const next = vials ? nextLabelTier(vials + other) : null;
  const toNext = next ? next.min - (vials + other) : 0;
  const out = S.designs.filter((d) => !inStock(d.sku));
  const ready = parts.length > 0 && !out.length && (!!S.design.brand?.trim() || !!S.design.logo);
  summaryEl.innerHTML = parts.length ? `
    <div class="sum-lines">${parts.map((p) => {
      const v = variant(p.sku);
      return `<div><span>${esc(v.product.name)} ${esc(v.strength)} · ${p.kits} kit${p.kits > 1 ? 's' : ''}</span><span>${money(p.product)}</span></div>`;
    }).join('')}</div>
    <div class="totals">
      <div class="row"><span>Vials · ${vials.toLocaleString()}</span><span>${money(product)}</span></div>
      <div class="row"><span>Labels · ${vials.toLocaleString()} × ${cents(rate)} · ship separately, free</span><span>${money(labels)}</span></div>
      <div class="row total"><span>Total</span><span>${money(total)}</span></div>
    </div>
    ${other ? `<p class="sum-note">Your rate counts the ${other.toLocaleString()} labels already in your cart.</p>` : ''}
    ${out.length ? `<p class="sum-note sum-warn">${out.map((d) => esc(variant(d.sku).product.name + ' ' + variant(d.sku).strength)).join(', ')} ${out.length > 1 ? 'are' : 'is'} restocking — remove ${out.length > 1 ? 'them' : 'it'} to add this run to your cart.</p>` : ''}
    ${next ? `<p class="sum-note sum-next">Add ${toNext.toLocaleString()} more label${toNext > 1 ? 's' : ''} (${Math.ceil(toNext / LABELS_PER_KIT)} kit${Math.ceil(toNext / LABELS_PER_KIT) > 1 ? 's' : ''}) and every label on your order drops to ${cents(next.rate)}.</p>` : ''}` : '<p class="sum-empty">Choose at least one product in step 3 to see your price.</p>';
  addBtn.disabled = barAdd.disabled = !ready;
  addBtn.textContent = S.editId ? `Update cart — ${money(total)}` : (parts.length ? `Add peptides + labels to cart — ${money(total)}` : 'Add peptides + labels to cart');
  barTotal.textContent = money(total);
}

function initProducts() {
  renderPick();
  $('[data-pick-search]').addEventListener('input', (e) => { needle = e.target.value.trim().toLowerCase(); renderPick(); });
  pickEl.addEventListener('click', (e) => {
    const b = e.target.closest('[data-toggle]');
    if (!b) return;
    const sku = b.dataset.toggle;
    const i = S.designs.findIndex((d) => d.sku === sku);
    if (i >= 0) S.designs.splice(i, 1);
    else { S.designs.push({ sku, kits: MIN_KITS_PER_DESIGN }); S.preview = sku; }
    b.setAttribute('aria-pressed', String(i < 0));
    renderDesigns(); renderSummary(); schedule();
  });
  const onPreview = (e) => {
    const step = e.target.closest('[data-kits]');
    if (step) {
      const d = S.designs.find((x) => x.sku === step.dataset.sku);
      const before = d.kits;
      d.kits = Math.max(MIN_KITS_PER_DESIGN, Math.min(MAX_KITS, d.kits + Number(step.dataset.kits)));
      if (d.kits === before && d.kits === MIN_KITS_PER_DESIGN) toast('To drop this product, tap its strength in the list above');
      renderDesigns(); renderSummary(); persist();
      return;
    }
    const row = e.target.closest('[data-preview]');
    if (row && S.mode === 'loose') { previewLooseRow(row.dataset.preview); renderPreviewChips(); return; }
    if (row) {
      S.preview = row.dataset.preview;
      $$('.design-row').forEach((r) => r.classList.toggle('is-preview', r.dataset.preview === S.preview));
      schedule();
      if (isMobile()) window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  };
  designsEl.addEventListener('click', onPreview);
  $('[data-preview-chips]').addEventListener('click', onPreview);
}

// ── modes: label our vials, or labels on their own ───────────────────────────
function renderMode() {
  $$('[data-mode]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.mode === S.mode)));
  $$('[data-panel]').forEach((el) => { el.hidden = el.dataset.panel !== S.mode; });
  barLabel.textContent = S.mode === 'loose' ? 'Labels' : 'Peptides + labels';
}

function setMode(mode) {
  if (mode === S.mode) return;
  S.mode = mode;
  S.preview = null;
  if (mode === 'loose' && !S.loose.length) S.loose.push(blankRow());
  renderMode(); renderLoose(); renderDesigns(); renderSummary(); schedule();
}

function initModes() {
  $('[data-rate="applied"]').textContent = cents(TOP_LABEL_RATE);
  $('[data-rate="loose"]').textContent = cents(round2(TOP_LABEL_RATE * LABELS_ONLY_MULTIPLIER));
  $('[data-modes]').addEventListener('click', (e) => {
    const b = e.target.closest('[data-mode]');
    if (b) setMode(b.dataset.mode);
  });
  document.addEventListener('click', (e) => {
    const b = e.target.closest('[data-switch]');
    if (!b) return;
    setMode(b.dataset.switch);
    $('#s-products').scrollIntoView({ behavior: 'smooth', block: 'start' });
  });
}

function renderLoose() {
  const cur = previewRow()?.id;
  looseEl.innerHTML = S.loose.map((r) => `
    <div class="loose-row ${r.id === cur ? 'is-preview' : ''}" data-row="${r.id}">
      <canvas width="296" height="168" data-loose-thumb="${r.id}" aria-hidden="true"></canvas>
      <div class="loose-fields">
        <div class="grid2">
          <div class="field"><label for="ln-${r.id}">Product name</label><input class="input" id="ln-${r.id}" data-lf="name" value="${esc(r.name)}" maxlength="28" placeholder="e.g. BPC-157" autocomplete="off"></div>
          <div class="field"><label for="ls-${r.id}">Strength <span class="opt">optional</span></label><input class="input" id="ls-${r.id}" data-lf="strength" value="${esc(r.strength)}" maxlength="16" placeholder="e.g. 10 mg" autocomplete="off"></div>
        </div>
        <div class="loose-foot">
          <div class="vial-opts" role="group" aria-label="Vial size">${LABEL_VIAL_SIZES.map((ml) => `<button type="button" data-vial="${ml}" aria-pressed="${r.vialMl === ml}">${ml} mL vial</button>`).join('')}</div>
          <div class="stepper loose-qty" role="group" aria-label="Number of labels">
            <button type="button" data-step="-10" aria-label="10 fewer labels">${icons.minus}</button>
            <input type="number" inputmode="numeric" min="1" max="${MAX_LABELS}" step="1" value="${r.qty}" data-lf="qty" aria-label="Number of labels">
            <button type="button" data-step="10" aria-label="10 more labels">${icons.plus}</button>
          </div>
          <span class="loose-price" data-row-price></span>
          ${S.loose.length > 1 ? '<button class="link-btn" type="button" data-row-remove>Remove</button>' : ''}
        </div>
      </div>
    </div>`).join('');
  updateLoosePrices();
  drawLooseThumbs();
}

/** Row prices follow the order's tier, which every row's quantity moves. */
function updateLoosePrices() {
  const { rate } = loosePricing();
  $$('[data-row]', looseEl).forEach((el) => {
    const r = rowById(el.dataset.row);
    el.querySelector('[data-row-price]').textContent = r && rowReady(r) ? money(r.qty * rate) : '';
  });
}

function previewLooseRow(id) {
  if (S.preview === id) return;
  S.preview = id;
  $$('[data-row]', looseEl).forEach((el) => el.classList.toggle('is-preview', el.dataset.row === id));
  schedule();
}

function initLoose() {
  looseEl.addEventListener('input', (e) => {
    const el = e.target.closest('[data-lf]');
    const r = el && rowById(el.closest('[data-row]').dataset.row);
    if (!r) return;
    if (el.dataset.lf === 'qty') { if (el.value !== '') r.qty = clampQty(el.value); }
    else r[el.dataset.lf] = el.value;
    previewLooseRow(r.id);
    updateLoosePrices(); renderSummary(); schedule();
  });
  looseEl.addEventListener('change', (e) => {          // tidy the number once they leave it
    const el = e.target.closest('[data-lf="qty"]');
    const r = el && rowById(el.closest('[data-row]').dataset.row);
    if (r) el.value = r.qty;
  });
  looseEl.addEventListener('focusin', (e) => {
    const row = e.target.closest('[data-row]');
    if (row) previewLooseRow(row.dataset.row);
  });
  looseEl.addEventListener('click', (e) => {
    const rowEl = e.target.closest('[data-row]');
    const r = rowEl && rowById(rowEl.dataset.row);
    if (!r) return;
    const step = e.target.closest('[data-step]');
    const vialBtn = e.target.closest('[data-vial]');
    if (step) {
      r.qty = clampQty(r.qty + Number(step.dataset.step));
      rowEl.querySelector('[data-lf="qty"]').value = r.qty;
      updateLoosePrices(); renderSummary(); persist();
    } else if (vialBtn) {
      r.vialMl = Number(vialBtn.dataset.vial);
      $$('[data-vial]', rowEl).forEach((b) => b.setAttribute('aria-pressed', String(b === vialBtn)));
      schedule();
    } else if (e.target.closest('[data-row-remove]')) {
      S.loose = S.loose.filter((x) => x.id !== r.id);
      if (S.preview === r.id) S.preview = null;
      renderLoose(); renderSummary(); schedule();
      return;
    }
    previewLooseRow(r.id);
  });
  $('[data-loose-add]').addEventListener('click', () => {
    const r = blankRow();
    S.loose.push(r);
    S.preview = r.id;
    renderLoose(); renderSummary(); schedule();
    $(`#ln-${r.id}`)?.focus();
  });
}

// ── add to cart ──────────────────────────────────────────────────────────────
async function addLabelsToCart() {
  const rows = S.loose.filter(rowReady);
  if (!rows.length) { document.querySelector('#s-products').scrollIntoView({ behavior: 'smooth' }); return; }
  const id = S.editId || `d${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
  const { logo, ...rest } = S.design;
  await idbSet(`nl.design.${id}`, {
    design: rest,
    logo: logo ? logo.toDataURL('image/png') : null,
    mode: 'loose',
    loose: rows.map((r) => ({ ...r })),
    savedAt: Date.now(),
  });
  const preview = renderLabel(designForRow(rows[0]), { width: 360, type: 'image/jpeg', quality: 0.86 });
  if (S.editId) cart.snapshot().lines.filter((l) => l.designId === S.editId).forEach((l) => cart.remove(l.id));
  cart.addLabelPack({ brand: S.design.brand?.trim() || 'Custom label', template: S.design.template, preview, designId: id, labels: rows });
  addedToCart(S.editId ? 'Updated labels' : 'Labels');
  if (S.editId) { S.editId = null; history.replaceState(null, '', location.pathname); }
  renderSummary();
}

async function addToCart() {
  if (S.mode === 'loose') { await addLabelsToCart(); return; }
  if (!S.designs.length) { document.querySelector('#s-products').scrollIntoView({ behavior: 'smooth' }); return; }
  if (S.designs.some((d) => !inStock(d.sku))) { renderSummary(); return; }
  const id = S.editId || `d${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
  const { logo, ...rest } = S.design;
  await idbSet(`nl.design.${id}`, {
    design: rest,
    logo: logo ? logo.toDataURL('image/png') : null,
    designs: S.designs.map((d) => ({ ...d })),
    savedAt: Date.now(),
  });
  const preview = renderLabel(designFor(S.designs[0].sku), { width: 360, type: 'image/jpeg', quality: 0.86 });
  if (S.editId) cart.snapshot().lines.filter((l) => l.designId === S.editId).forEach((l) => cart.remove(l.id));
  cart.addLabelRun({ brand: S.design.brand?.trim() || 'Custom label', template: S.design.template, preview, designId: id, designs: S.designs });
  addedToCart(S.editId ? 'Updated peptides + labels' : 'Peptides + labels');
  if (S.editId) { S.editId = null; history.replaceState(null, '', location.pathname); }
  renderSummary();
}

// ── view + download ──────────────────────────────────────────────────────────
function initStageControls() {
  segmented($('[data-view]'), (b) => {
    studioEl.classList.toggle('is-flat', b.dataset.v === 'flat');
    const cur = current();
    syncVial(cur.vialMl, cur.form);
  });
  $('[data-download]').addEventListener('click', () => {
    const d = current().design;
    const slug = (s) => String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
    const a = document.createElement('a');
    a.href = renderLabel(d, { width: 2112 });
    a.download = `${slug(d.brand) || 'label'}-${slug(d.product)}-${slug(d.strength)}.png`;
    document.body.appendChild(a);
    a.click();
    a.remove();
  });
}

// ── go ───────────────────────────────────────────────────────────────────────
(async () => {
  await restore();
  initLogo();
  initFields();
  initStyle();
  initProducts();
  initModes();
  initLoose();
  initStageControls();
  renderLogo();
  renderMode();
  renderLoose();
  renderDesigns();
  renderSummary();
  onStock(() => { renderStockNote(); renderPick(); renderDesigns(); renderSummary(); });
  addBtn.addEventListener('click', addToCart);
  barAdd.addEventListener('click', addToCart);
  await fontsReady();
  paint();
  init3d();
})();
