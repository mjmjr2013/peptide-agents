import { boot } from '../lib/boot.js';
import '../../styles/checkout.css';
import * as cart from '../lib/cart.js';
import { money, cents, variant, KIT_VIALS, SHIPPING_OPTIONS, LABELS_ONLY_SHIPPING } from '../lib/catalog.js';
import { SITE } from '../lib/config.js';
import { cardMode, mountCardFields, submitCardOrder } from '../lib/payments.js';
import { waLink, orderMessage } from '../lib/whatsapp.js';
import { esc, restockingLines } from '../lib/ui.js';
import { stockState, onStock } from '../lib/stock.js';
import { cachedSnapshot, snapshot } from '../vial/snapshots.js';
import { idbGet } from '../lib/idb.js';
import { gateRecord, parseDob, ageOn, isoDate, MIN_AGE } from '../lib/gate.js';
import { signaturePad } from '../lib/signature.js';

boot({ smooth: false });

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const FORM_KEY = 'nl.checkout.form';
const ORDER_KEY = 'nl.lastOrder';

const STATES = [
  ['AL', 'Alabama'], ['AK', 'Alaska'], ['AZ', 'Arizona'], ['AR', 'Arkansas'], ['CA', 'California'], ['CO', 'Colorado'],
  ['CT', 'Connecticut'], ['DE', 'Delaware'], ['DC', 'District of Columbia'], ['FL', 'Florida'], ['GA', 'Georgia'],
  ['HI', 'Hawaii'], ['ID', 'Idaho'], ['IL', 'Illinois'], ['IN', 'Indiana'], ['IA', 'Iowa'], ['KS', 'Kansas'],
  ['KY', 'Kentucky'], ['LA', 'Louisiana'], ['ME', 'Maine'], ['MD', 'Maryland'], ['MA', 'Massachusetts'],
  ['MI', 'Michigan'], ['MN', 'Minnesota'], ['MS', 'Mississippi'], ['MO', 'Missouri'], ['MT', 'Montana'],
  ['NE', 'Nebraska'], ['NV', 'Nevada'], ['NH', 'New Hampshire'], ['NJ', 'New Jersey'], ['NM', 'New Mexico'],
  ['NY', 'New York'], ['NC', 'North Carolina'], ['ND', 'North Dakota'], ['OH', 'Ohio'], ['OK', 'Oklahoma'],
  ['OR', 'Oregon'], ['PA', 'Pennsylvania'], ['RI', 'Rhode Island'], ['SC', 'South Carolina'], ['SD', 'South Dakota'],
  ['TN', 'Tennessee'], ['TX', 'Texas'], ['UT', 'Utah'], ['VT', 'Vermont'], ['VA', 'Virginia'], ['WA', 'Washington'],
  ['WV', 'West Virginia'], ['WI', 'Wisconsin'], ['WY', 'Wyoming'],
];

const BRAND_SVG = {
  visa: '<svg viewBox="0 0 26 14"><text x="13" y="11" text-anchor="middle" font-family="Arial,Helvetica,sans-serif" font-size="10" font-weight="700" font-style="italic" fill="#1a1f71">VISA</text></svg>',
  mastercard: '<svg viewBox="0 0 26 14"><circle cx="10" cy="7" r="5.5" fill="#eb001b"/><circle cx="16" cy="7" r="5.5" fill="#f79e1b" fill-opacity=".9"/></svg>',
  amex: '<svg viewBox="0 0 26 14"><rect x="1" y="1" width="24" height="12" rx="2" fill="#2e77bc"/><text x="13" y="10" text-anchor="middle" font-family="Arial,Helvetica,sans-serif" font-size="6.5" font-weight="700" fill="#fff">AMEX</text></svg>',
  discover: '<svg viewBox="0 0 26 14"><text x="10" y="9.5" text-anchor="middle" font-family="Arial,Helvetica,sans-serif" font-size="5.6" font-weight="700" fill="#222">DISC</text><circle cx="21" cy="7" r="3.6" fill="#f58220"/></svg>',
};
const brandMark = (b) => (BRAND_SVG[b] ? `<span class="brand-mark" title="${b}">${BRAND_SVG[b]}</span>` : '');

// ── address blocks ───────────────────────────────────────────────────────────
function addressFields(p, section) {
  const ac = (t) => `${section} ${t}`;
  return `
    <div class="grid2">
      <div class="field"><label for="${p}first">First name</label><input class="input" id="${p}first" name="${p}first" autocomplete="${ac('given-name')}" required><span class="error">Enter a first name.</span></div>
      <div class="field"><label for="${p}last">Last name</label><input class="input" id="${p}last" name="${p}last" autocomplete="${ac('family-name')}" required><span class="error">Enter a last name.</span></div>
    </div>
    <div class="field"><label for="${p}address1">Street address</label><input class="input" id="${p}address1" name="${p}address1" autocomplete="${ac('address-line1')}" required><span class="error">Enter a street address.</span></div>
    <div class="field"><label for="${p}address2">Apartment, suite, unit <span class="opt">optional</span></label><input class="input" id="${p}address2" name="${p}address2" autocomplete="${ac('address-line2')}"></div>
    <div class="grid3">
      <div class="field"><label for="${p}city">City</label><input class="input" id="${p}city" name="${p}city" autocomplete="${ac('address-level2')}" required><span class="error">Enter a city.</span></div>
      <div class="field"><label for="${p}state">State</label><select class="select" id="${p}state" name="${p}state" autocomplete="${ac('address-level1')}" required>
        <option value="">Select</option>${STATES.map(([c, n]) => `<option value="${c}">${n}</option>`).join('')}
      </select><span class="error">Choose a state.</span></div>
      <div class="field"><label for="${p}zip">ZIP code</label><input class="input" id="${p}zip" name="${p}zip" autocomplete="${ac('postal-code')}" inputmode="numeric" maxlength="10" required><span class="error">Enter a 5-digit ZIP.</span></div>
    </div>`;
}

const form = $('[data-form]');
$('[data-address="ship"]').innerHTML = addressFields('ship_', 'shipping');
$('[data-address="bill"]').innerHTML = addressFields('bill_', 'billing');

// ── validation ───────────────────────────────────────────────────────────────
const RULES = {
  email: (v) => /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v),
  phone: (v) => v.replace(/\D/g, '').length >= 10,
  zip: (v) => /^\d{5}(-?\d{4})?$/.test(v.trim()),
};
// The signature name must be the shipping name, first and last (Jordan, 2026-11-29:
// "very strong and buttoned up"). Case, spacing and punctuation do not matter.
const normName = (v) => v.toLowerCase().replace(/[^a-z\s'-]/g, ' ').replace(/\s+/g, ' ').trim();
const shippingName = () => normName(`${form.elements.ship_first?.value || ''} ${form.elements.ship_last?.value || ''}`);
function ruleFor(name) {
  if (name === 'email') return RULES.email;
  if (name === 'phone') return RULES.phone;
  if (name.endsWith('zip')) return RULES.zip;
  if (name === 'dob_m') return (v) => /^\d{1,2}$/.test(v) && +v >= 1 && +v <= 12;
  if (name === 'dob_d') return (v) => /^\d{1,2}$/.test(v) && +v >= 1 && +v <= 31;
  if (name === 'dob_y') return (v) => /^\d{4}$/.test(v);
  if (name === 'sig_name') return (v) => normName(v).split(' ').length >= 2 && normName(v) === shippingName();
  return (v) => v.trim().length > 0;
}

// ── research use agreement: date of birth (21+) and signature ────────────────
const dobField = $('[data-dob-field]');
const dobInputs = ['dob_m', 'dob_d', 'dob_y'].map((n) => form.elements[n]);
function dobValue() {
  const [m, d, y] = dobInputs.map((el) => el.value.trim());
  return y.length === 4 ? parseDob(m, d, y) : null;
}
function checkDob(show = true) {
  const dt = dobValue();
  const ok = !!dt && ageOn(dt) >= MIN_AGE;
  if (show) {
    dobField.classList.toggle('has-error', !ok);
    $('[data-dob-error]').textContent = dt && !ok
      ? `You must be ${MIN_AGE} or older to buy from Northline.`
      : `Enter your date of birth. You must be ${MIN_AGE} or older.`;
  }
  return ok;
}
dobInputs.forEach((el, i) => el.addEventListener('input', () => {
  el.value = el.value.replace(/\D/g, '');
  if (el.value.length === el.maxLength && dobInputs[i + 1]) dobInputs[i + 1].focus();
  if (dobField.classList.contains('has-error')) checkDob();
}));

const sigField = $('[data-sig-field]');
const sigPadEl = $('.sig-pad');
const sig = signaturePad($('[data-sig-pad]'), {
  onChange: () => {
    sigPadEl.classList.toggle('is-signed', !sig.isEmpty());
    if (sigField.classList.contains('has-error')) checkSig();
  },
});
function checkSig(show = true) {
  const ok = !sig.isEmpty();
  if (show) sigField.classList.toggle('has-error', !ok);
  return ok;
}
$('[data-sig-clear]').addEventListener('click', () => sig.clear());
$('[data-sig-date]').textContent = new Date().toLocaleDateString('en-US', { year: 'numeric', month: 'long', day: 'numeric' });

function checkField(el, show = true) {
  if (/^dob_/.test(el.name)) return true;          // the three parts are checked together: checkDob()
  const field = el.closest('.field');
  if (!field || el.closest('[hidden]')) return true;
  let ok = true;
  if (el.type === 'checkbox') ok = !el.required || el.checked;
  else if (el.required || el.value) ok = el.required ? ruleFor(el.name)(el.value) : true;
  if (show) field.classList.toggle('has-error', !ok);
  return ok;
}

form.addEventListener('focusout', (e) => {
  if (!e.target.matches('input, select')) return;
  // the date of birth is judged once the visitor leaves the whole group with it filled in
  if (/^dob_/.test(e.target.name)) {
    if (!dobInputs.includes(e.relatedTarget) && dobInputs.every((x) => x.value)) checkDob();
    return;
  }
  checkField(e.target);
});
form.addEventListener('input', (e) => {
  const f = e.target.closest('.field');
  if (f?.classList.contains('has-error')) checkField(e.target);
  // the signature has to match the shipping name, so re-check it when either changes
  const sigName = form.elements.sig_name;
  if (/^ship_(first|last)$/.test(e.target.name) && sigName.closest('.field').classList.contains('has-error')) checkField(sigName);
  saveForm();
});
form.addEventListener('change', (e) => { if (e.target.matches('select, [type=checkbox]')) { checkField(e.target); saveForm(); } });

// ── remember what was typed (not card data — that never touches these fields) ─
function saveForm() {
  const data = {};
  $$('input, select', form).forEach((el) => {
    // statements and the signature are given fresh for every order, never remembered
    if (!el.name || el.closest('.card-fields') || /^(att_|sig_)/.test(el.name)) return;
    data[el.name] = el.type === 'checkbox' ? el.checked : el.value;
  });
  try { sessionStorage.setItem(FORM_KEY, JSON.stringify(data)); } catch { /* ignore */ }
}
function restoreForm() {
  // the date of birth given at the research-use gate, if there is one
  const gate = gateRecord();
  if (gate?.dobDate) {
    const d = gate.dobDate;
    [d.getMonth() + 1, d.getDate(), d.getFullYear()].forEach((v, i) => { dobInputs[i].value = String(v).padStart(i < 2 ? 2 : 4, '0'); });
  }
  let data = null;
  try { data = JSON.parse(sessionStorage.getItem(FORM_KEY) || 'null'); } catch { /* ignore */ }
  if (!data) return;
  Object.entries(data).forEach(([k, v]) => {
    const el = form.elements[k];
    if (!el || el instanceof RadioNodeList) return;
    if (el.type === 'checkbox') el.checked = !!v; else el.value = v;
  });
}

// ── summary ──────────────────────────────────────────────────────────────────
function lineThumb(l) {
  const qty = l.type === 'product' && l.qty > 1 ? `<span class="qty-badge">${l.qty}</span>` : '';
  if (l.type !== 'product') return `<div class="line-thumb is-label">${l.preview ? `<img src="${l.preview}" alt="">` : ''}</div>`;
  const snap = cachedSnapshot(l.sku, 'dark');
  const v = variant(l.sku);
  return `<div class="line-thumb ${snap ? '' : 'is-label'}"><img src="${snap || v.label}" alt="" data-sku="${l.sku}">${qty}</div>`;
}

function summaryHTML(snap) {
  const lines = snap.lines.map((l) => `
    <div class="line">
      ${lineThumb(l)}
      <div>
        <div class="line-title">${esc(l.info.title)}</div>
        <div class="line-meta">${l.type === 'product'
          ? `${esc(l.info.meta)}${l.qty > 1 ? ` · ${money(l.price.each)} each` : ''}`
          : `${l.info.items.map(esc).join('<br>')}<br>Labels ${money(l.price.labelFee)} · ${l.price.labels.toLocaleString()} × ${cents(l.price.rate)}, ${l.type === 'label-pack' ? 'shipped to you' : 'shipped separately'}`}</div>
      </div>
      <div class="line-price">${money(l.price.total)}</div>
    </div>`).join('');
  return `
    <h2>Order summary</h2>
    <div class="co-lines">${lines}</div>
    <div class="totals">
      <div class="row"><span>Subtotal</span><span>${money(snap.subtotal)}</span></div>
      ${snap.shippingLines.map((x) => `<div class="row muted"><span>${esc(x.label)}</span><span>${x.usd ? money(x.usd) : 'Free'}</span></div>`).join('')}
      <div class="row total"><span>Total</span><span>${money(snap.total)}</span></div>
    </div>
    ${labelNote(snap)}`;
}

function labelNote(snap) {
  if (!snap.hasLabelRun && !snap.hasLabelPack) return '';
  return `<p class="co-note">Custom labels are printed to order and ship separately, in about ${snap.labelDays} days. We email you a print proof of every label first — nothing is printed until you approve it.${snap.hasStockItems ? ' Your peptides ship right away at the speed you chose.' : ''}</p>`;
}

function upgradeThumbs(root) {
  $$('img[data-sku]', root).forEach((img) => {
    if (cachedSnapshot(img.dataset.sku, 'dark')) return;
    snapshot(img.dataset.sku, 'dark').then((url) => { if (url) { img.src = url; img.parentElement.classList.remove('is-label'); } });
  });
}

// ── shipping speed ───────────────────────────────────────────────────────────
// Standard or overnight, at the same price whichever way the order is paid.
function renderShipping() {
  const current = cart.shippingSpeed();
  $('[data-ship-opts]').innerHTML = SHIPPING_OPTIONS.map((o) => `
    <label class="pay-opt">
      <input type="radio" name="shipSpeed" value="${o.id}" ${o.id === current ? 'checked' : ''}>
      <strong>${esc(o.name)}</strong>
      <small>${esc(o.detail)}</small>
      <span class="opt-price">${money(o.usd)}</span>
    </label>`).join('');
}

$('[data-ship-opts]').addEventListener('change', (e) => {
  if (e.target.name === 'shipSpeed') cart.setShipping(e.target.value);
});

// ── payment methods ──────────────────────────────────────────────────────────
const mode = cardMode();
let method = mode === 'off' ? 'crypto' : 'card';
let card = null;

function renderMethods() {
  const brands = SITE.payments.card.brands.map(brandMark).join('');
  $('[data-methods]').innerHTML = `
    <label class="pay-opt ${mode === 'off' ? 'is-disabled' : ''}">
      <input type="radio" name="method" value="card" ${method === 'card' ? 'checked' : ''} ${mode === 'off' ? 'disabled' : ''}>
      <strong>Card</strong>
      <span class="brands">${brands}</span>
      ${mode === 'off' ? '<span class="soon">Coming soon</span>' : ''}
    </label>
    <label class="pay-opt">
      <input type="radio" name="method" value="crypto" ${method === 'crypto' ? 'checked' : ''}>
      <strong>Crypto</strong>
      <small>Pay through our rep on WhatsApp</small>
    </label>`;
}

function showPanel() {
  $('[data-panel="card"]').hidden = method !== 'card';
  $('[data-panel="crypto"]').hidden = method !== 'crypto';
  updateSubmit();
  if (method === 'card' && !card) {
    card = mountCardFields({
      number: $('#cc-number'), expiry: $('#cc-exp'), cvv: $('#cc-cvv'),
      onChange: (st) => {
        $('[data-brand]').innerHTML = brandMark(st.brand);
        ['number', 'expiry', 'cvv'].forEach((f) => { if (st[f]) $(`[data-cf="${f}"]`).classList.remove('has-error'); });
      },
    });
    card?.ready.catch(() => {
      showError('The card form could not load. Please refresh, or pay in crypto through WhatsApp.');
    });
  }
}

$('[data-methods]').addEventListener('change', (e) => {
  if (e.target.name !== 'method') return;
  method = e.target.value;
  showPanel();
  render();
});

$('[data-billing-same]').addEventListener('change', (e) => { $('[data-address="bill"]').hidden = e.target.checked; });

function updateSubmit() {
  const snap = cart.snapshot(method);
  const btn = $('[data-submit]');
  const loading = stockState().status === 'loading';
  btn.disabled = loading || restockingLines(snap).length > 0;
  if (loading) { btn.textContent = 'Checking stock…'; return; }
  if (method === 'card') {
    btn.textContent = mode === 'demo' ? `Pay ${money(snap.total)} (preview)` : `Pay ${money(snap.total)}`;
    $('[data-fine]').textContent = 'You will be charged once, in USD. Your bank may show "Northline Group".';
  } else {
    btn.textContent = 'Place order — continue in WhatsApp';
    $('[data-fine]').textContent = 'Nothing is charged here. Your order is sent to our rep, who confirms payment details in the chat.';
  }
}

// ── submit ───────────────────────────────────────────────────────────────────
function showError(msg) {
  const el = $('[data-form-error]');
  el.textContent = msg;
  el.hidden = !msg;
}

function collect() {
  const v = (n) => (form.elements[n]?.value || '').trim();
  const addr = (p) => ({
    firstName: v(`${p}first`), lastName: v(`${p}last`), address1: v(`${p}address1`), address2: v(`${p}address2`),
    city: v(`${p}city`), state: v(`${p}state`), zip: v(`${p}zip`), country: 'US',
  });
  const shipping = addr('ship_');
  const billingSame = form.elements.billingSame.checked;
  const dob = dobValue();
  const gate = gateRecord();
  return {
    contact: { email: v('email'), phone: v('phone'), company: v('company') },
    shipping,
    billing: billingSame ? shipping : addr('bill_'),
    // The research-use agreement, as given and signed (Jordan, 2026-11-29).
    attestation: {
      dob: dob ? isoDate(dob) : null,
      age21: form.elements.att_age21.checked,
      researchUseOnly: form.elements.att_ruo.checked,
      notDrugNotForHumanUse: form.elements.att_not_drug.checked,
      qualifiedAndResponsible: form.elements.att_responsible.checked,
      terms: form.elements.att_terms.checked,
      signatureName: v('sig_name').replace(/\s+/g, ' '),
      signedAt: new Date().toISOString(),
      gateConfirmedAt: gate?.at || null,
    },
  };
}

function validateAll() {
  const els = $$('input[required], select[required], input[name=email], input[name=phone]', form)
    .filter((el) => !el.closest('[hidden]') && !el.closest('.card-fields'));
  let first = null;
  els.forEach((el) => { if (!checkField(el) && !first) first = el; });
  if (!checkDob() && !first) first = dobInputs[0];
  if (!checkSig() && !first) first = $('[data-sig-pad]');
  return first;
}

async function savedDesign(designId) {
  const rec = await idbGet(`nl.design.${designId}`);
  if (!rec) return null;
  const { renderLabel } = await import('../vial/label.js');
  let logo = null;
  if (rec.logo) {
    const img = new Image();
    img.src = rec.logo;
    await img.decode();
    logo = img;
  }
  const render = (product, strength) => renderLabel({ ...rec.design, logo, product, strength }, { width: 2112 });
  return { rec, render };
}

async function labelArtwork(line) {
  // print-ready files for the factory: the brand's logo + one finished label per product
  const saved = await savedDesign(line.designId);
  if (!saved) return null;
  const labels = {};
  for (const d of line.designs) {
    const v = variant(d.sku);
    labels[d.sku] = saved.render(v.product.name, v.strength);
  }
  return { design: saved.rec.design, logo: saved.rec.logo, labels };
}

async function packArtwork(line) {
  // labels on their own: one finished label per line, with the customer's own product text
  const saved = await savedDesign(line.designId);
  if (!saved) return null;
  return { design: saved.rec.design, logo: saved.rec.logo, labels: line.labels.map((d) => saved.render(d.name, d.strength)) };
}

async function buildPayload(token, info) {
  const snap = cart.snapshot('card');
  const runs = [];
  for (const l of snap.lines.filter((x) => x.type === 'label-run')) {
    runs.push({
      designId: l.designId,
      brand: l.brand,
      designs: l.designs,
      artwork: mode === 'live' ? await labelArtwork(l) : null,
    });
  }
  const packs = [];
  for (const l of snap.lines.filter((x) => x.type === 'label-pack')) {
    packs.push({
      designId: l.designId,
      brand: l.brand,
      labels: l.labels,
      artwork: mode === 'live' ? await packArtwork(l) : null,
    });
  }
  return {
    items: snap.lines.filter((l) => l.type === 'product').map((l) => ({ sku: l.sku, unit: l.unit, qty: l.qty })),
    labelRuns: runs,
    labelPacks: packs,
    shippingSpeed: snap.hasStockItems ? snap.ship.id : null,
    ...info,
    payment: { method: 'card', token: token.token, card: { type: token.card?.type, last4: (token.card?.number || '').slice(-4) } },
    acknowledged: { ...info.attestation, signatureImage: sig.toDataURL() },
    client: { subtotal: snap.subtotal, shipping: snap.shipping, total: snap.total, currency: 'USD' },
  };
}

function rememberOrder(extra) {
  const snap = cart.snapshot(extra.method);
  const order = {
    ...extra,
    createdAt: new Date().toISOString(),
    subtotal: snap.subtotal, shipping: snap.shipping, total: snap.total,
    shipSpeed: snap.ship.id, shipName: snap.ship.name, shipDetail: snap.ship.detail,
    shippingLines: snap.shippingLines, labelDays: snap.labelDays,
    hasLabelRun: snap.hasLabelRun,
    hasLabelPack: snap.hasLabelPack,
    hasProducts: snap.hasProducts || snap.hasLabelRun,
    lines: snap.lines.map((l) => ({
      title: l.info.title,
      meta: l.type === 'product' ? l.info.meta : l.info.items.join(' · '),
      total: l.price.total,
      image: l.type === 'product' ? (cachedSnapshot(l.sku, 'dark') || variant(l.sku).label) : l.preview,
      qty: l.type === 'product' ? l.qty : 1,
    })),
  };
  try { sessionStorage.setItem(ORDER_KEY, JSON.stringify(order)); } catch { /* ignore */ }
  try { sessionStorage.removeItem(FORM_KEY); } catch { /* ignore */ }
}

form.addEventListener('submit', async (e) => {
  e.preventDefault();
  showError('');
  const snap = cart.snapshot(method);
  if (!snap.lines.length) return;
  if (stockState().status === 'loading' || restockingLines(snap).length) { render(); return; }
  const bad = validateAll();
  if (bad) { bad.focus({ preventScroll: false }); bad.scrollIntoView({ behavior: 'smooth', block: 'center' }); return; }
  const info = collect();
  const btn = $('[data-submit]');

  if (method === 'crypto') {
    const name = `${info.shipping.firstName} ${info.shipping.lastName}`.trim();
    const s = info.shipping;
    const a = info.attestation;
    const signed = new Date(a.signedAt).toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' });
    const message = `${orderMessage(snap, { name, email: info.contact.email })}\n\nShip to: ${name}, ${s.address1}${s.address2 ? `, ${s.address2}` : ''}, ${s.city}, ${s.state} ${s.zip}\nPhone: ${info.contact.phone}`
      + `\n\nResearch use agreement: I am ${MIN_AGE}+ (date of birth given at checkout), I am buying for in-vitro laboratory research only — not for human or animal use — and I agree to the Terms of Service. E-signed by ${a.signatureName}, ${signed}.`;
    const url = waLink(message);
    window.open(url, '_blank', 'noopener');
    rememberOrder({ method: 'crypto', whatsappUrl: url, email: info.contact.email, name: info.shipping.firstName });
    cart.clear();
    location.href = '/order/';
    return;
  }

  if (!card) { showError('Card payments are not available yet — choose crypto, or message us on WhatsApp.'); return; }
  btn.classList.add('is-loading');
  try {
    const token = await card.tokenize();
    const payload = await buildPayload(token, info);
    const result = await submitCardOrder(payload);
    rememberOrder({ method: 'card', orderId: result.orderId, demo: !!result.demo, email: info.contact.email, name: info.shipping.firstName, card: payload.payment.card });
    cart.clear();
    location.href = '/order/';
  } catch (err) {
    btn.classList.remove('is-loading');
    if (err.field) $(`[data-cf="${err.field}"]`)?.classList.add('has-error');
    showError(err.message || 'Something went wrong. You have not been charged.');
  }
});

// ── render ───────────────────────────────────────────────────────────────────
function render() {
  const snap = cart.snapshot(method);
  const empty = !snap.lines.length;
  $('[data-empty]').hidden = !empty;
  form.hidden = empty;
  $('.co-aside').hidden = empty;
  $('[data-summary-toggle]').hidden = empty;
  if (empty) return;
  const blocked = restockingLines(snap);
  const box = $('[data-restock]');
  box.hidden = !blocked.length && stockState().status !== 'error';
  box.innerHTML = stockState().status === 'error'
    ? '<strong>We couldn\'t check stock just now.</strong><p>Please try again in a minute, or order on WhatsApp.</p>'
    : `<strong>${blocked.length === 1 ? 'An item in your cart is' : 'Some items in your cart are'} restocking</strong>
      <p>Remove these to check out — they'll be back on the shop as new stock is released.</p>
      <ul>${blocked.map((l) => `<li><span>${esc(l.info.title)}</span><button class="link-btn" type="button" data-drop="${l.id}">Remove</button></li>`).join('')}</ul>`;
  // the speed can change in another tab's cart; keep the radios in step
  $$('input[name=shipSpeed]').forEach((r) => { r.checked = r.value === snap.ship.id; });
  // Speed applies to vials from US stock. Labels on their own ship for a flat rate, no overnight.
  $('[data-ship-opts]').hidden = !snap.hasStockItems;
  const shipNote = $('[data-ship-note]');
  const notes = [];
  if (snap.hasLabelRun || snap.hasLabelPack) notes.push(`${snap.hasStockItems ? 'Your peptides ship right away at the speed you choose. ' : ''}Custom labels are printed to order and ship separately, in about ${snap.labelDays} days${snap.hasLabelPack ? '' : ', free'}.`);
  if (snap.hasLabelPack) notes.push(`Labels on their own ship for a flat ${money(LABELS_ONLY_SHIPPING)}, with no overnight option.`);
  shipNote.hidden = !notes.length;
  shipNote.textContent = notes.join(' ');
  const html = summaryHTML(snap);
  $('[data-summary]').innerHTML = html;
  $('[data-summary-mobile]').innerHTML = html.replace('<h2>Order summary</h2>', '');
  $('[data-mini-total]').textContent = money(snap.total);
  upgradeThumbs(document);
  updateSubmit();
}

$('[data-demo-banner]').hidden = mode !== 'demo';
renderMethods();
renderShipping();
restoreForm();
$('[data-address="bill"]').hidden = form.elements.billingSame.checked;
cart.subscribe(() => render());
onStock(() => render());
document.addEventListener('click', (e) => { const b = e.target.closest('[data-drop]'); if (b) cart.remove(b.dataset.drop); });
showPanel();
