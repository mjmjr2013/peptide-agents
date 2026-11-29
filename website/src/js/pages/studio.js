import { boot } from '../lib/boot.js';
import '../../styles/controls.css';
import '../../styles/studio.css';
import * as cart from '../lib/cart.js';
import {
  products, variant, priceDesign, money, cents, MIN_KITS_PER_DESIGN, LABELS_PER_KIT, labelRate, nextLabelTier, round2, searchText,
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

const S = {
  design: defaultDesign({ brand: 'Your Clinic' }),
  paletteId: PALETTES[0].id,
  logoPalette: null,
  logoSrc: null,      // the original file, so "remove white background" can be undone
  removeWhite: true,
  designs: [],        // [{ sku, kits }] — one design per product + strength
  preview: null,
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

const previewSku = () => (S.preview && S.designs.some((d) => d.sku === S.preview))
  ? S.preview : (S.designs[0]?.sku || (variant(params.get('sku')) ? params.get('sku') : 'BC10'));
const designFor = (sku) => {
  const v = variant(sku);
  return { ...S.design, product: v.product.name, strength: v.strength };
};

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

function syncVial(sku) {
  const v = variant(sku);
  if (!vial || !v) return;
  const size = v.vialMl >= 10 ? '10ml' : '3ml';
  const contents = v.form === 'liquid' ? 'liquid' : 'powder';
  if (vial.opts.size !== size || vial.opts.contents !== contents) {
    vial.set({ size, contents });
    vial.setLabel(tex);
    stage.resize();
  }
  $('[data-vial-note]').textContent = `${v.vialMl} mL vial · ${studioEl.classList.contains('is-flat') ? 'flat label' : 'drag to turn'}`;
}

// ── painting ─────────────────────────────────────────────────────────────────
let raf = 0;
const schedule = () => { if (!raf) raf = requestAnimationFrame(() => { raf = 0; paint(); }); };

function paint() {
  const sku = previewSku();
  drawLabel(lctx, designFor(sku));
  fctx.clearRect(0, 0, flat.width, flat.height);
  fctx.drawImage(label, 0, 0);
  if (tex) tex.needsUpdate = true;
  syncVial(sku);
  drawTemplateThumbs();
  drawDesignThumbs();
  renderPreviewChips();
  persist();
}

function drawTemplateThumbs() {
  const sku = previewSku();
  $$('[data-tpl] canvas').forEach((c) => drawLabel(c.getContext('2d'), { ...designFor(sku), template: c.dataset.t }));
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
      localStorage.setItem(DRAFT, JSON.stringify({ ...rest, paletteId: S.paletteId, removeWhite: S.removeWhite, designs: S.designs, preview: S.preview, hasLogo: !!logo }));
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
      S.editId = edit;
      S.paletteId = 'custom';
      if (S.design.logo) S.logoPalette = paletteFromLogo(S.design.logo);
      return;
    }
  }
  let draft = null;
  try { draft = JSON.parse(localStorage.getItem(DRAFT) || 'null'); } catch { /* ignore */ }
  if (draft) {
    const { paletteId, removeWhite, designs, preview, hasLogo, from, ...rest } = draft;
    Object.assign(S.design, rest);
    S.paletteId = paletteId || S.paletteId;
    S.removeWhite = removeWhite !== false;
    S.designs = (designs || []).filter((d) => variant(d.sku));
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
  if (variant(sku) && !S.designs.some((d) => d.sku === sku)) {
    S.designs.push({ sku, kits: MIN_KITS_PER_DESIGN });
    S.preview = sku;
  }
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

/** Labels already in the cart from OTHER label runs — the rate covers the whole order. */
function otherCartLabels() {
  return cart.snapshot().lines
    .filter((l) => l.type === 'label-run' && l.designId !== S.editId)
    .reduce((s, l) => s + cart.lineLabels(l), 0);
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
    : "We're restocking. Every lot is third-party tested, and products go on sale here as each lot is released. Design your label now — it's saved on this device.";
}

function renderSummary() {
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
      <div class="row"><span>Labels · ${vials.toLocaleString()} × ${cents(rate)} · applied free</span><span>${money(labels)}</span></div>
      <div class="row total"><span>Total</span><span>${money(total)}</span></div>
    </div>
    ${other ? `<p class="sum-note">Your rate counts the ${other.toLocaleString()} labels already in your cart.</p>` : ''}
    ${out.length ? `<p class="sum-note sum-warn">${out.map((d) => esc(variant(d.sku).product.name + ' ' + variant(d.sku).strength)).join(', ')} ${out.length > 1 ? 'are' : 'is'} restocking — remove ${out.length > 1 ? 'them' : 'it'} to add this run to your cart.</p>` : ''}
    ${next ? `<p class="sum-note sum-next">Add ${toNext.toLocaleString()} more label${toNext > 1 ? 's' : ''} (${Math.ceil(toNext / LABELS_PER_KIT)} kit${Math.ceil(toNext / LABELS_PER_KIT) > 1 ? 's' : ''}) and every label on your order drops to ${cents(next.rate)}.</p>` : ''}` : '<p class="sum-empty">Choose at least one product in step 3 to see your price.</p>';
  addBtn.disabled = barAdd.disabled = !ready;
  addBtn.textContent = S.editId ? `Update cart — ${money(total)}` : (parts.length ? `Add label run to cart — ${money(total)}` : 'Add label run to cart');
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

// ── add to cart ──────────────────────────────────────────────────────────────
async function addToCart() {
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
  addedToCart(S.editId ? 'Updated label run' : 'Label run');
  if (S.editId) { S.editId = null; history.replaceState(null, '', location.pathname); }
  renderSummary();
}

// ── view + download ──────────────────────────────────────────────────────────
function initStageControls() {
  segmented($('[data-view]'), (b) => {
    studioEl.classList.toggle('is-flat', b.dataset.v === 'flat');
    syncVial(previewSku());
  });
  $('[data-download]').addEventListener('click', () => {
    const sku = previewSku();
    const d = designFor(sku);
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
  initStageControls();
  renderLogo();
  renderDesigns();
  renderSummary();
  onStock(() => { renderStockNote(); renderPick(); renderDesigns(); renderSummary(); });
  addBtn.addEventListener('click', addToCart);
  barAdd.addEventListener('click', addToCart);
  await fontsReady();
  paint();
  init3d();
})();
