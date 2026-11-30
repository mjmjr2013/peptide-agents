// Shared chrome: header behaviour, mobile menu, cart drawer, toasts and the
// WhatsApp links. Every page calls initChrome() once.
import * as cart from './cart.js';
import { money, cents, variant, KIT_VIALS, TOP_LABEL_RATE, shippingOption } from './catalog.js';
import { waLink, orderMessage } from './whatsapp.js';
import { lockScroll } from './motion.js';
import { cachedSnapshot } from '../vial/snapshots.js';
import { restocking, onStock } from './stock.js';

/** Lines that can't be bought right now (a SKU without a released lot). */
export function restockingLines(snap) {
  // a label pack is printed for the customer's own vials — nothing from our stock
  return snap.lines.filter((l) => (l.type === 'product' ? restocking(l.sku)
    : l.type === 'label-run' ? l.designs.some((d) => restocking(d.sku)) : false));
}

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];

export const icons = {
  plus: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="M8 3v10M3 8h10"/></svg>',
  minus: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="M3 8h10"/></svg>',
  arrow: '<svg class="arrow" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M4 10h12M11 5l5 5-5 5"/></svg>',
  tag: '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3.5 10.3V4.5a1 1 0 0 1 1-1h5.8l6.2 6.2a1.4 1.4 0 0 1 0 2l-4.4 4.4a1.4 1.4 0 0 1-2 0z"/><circle cx="7.2" cy="7.2" r="1.2"/></svg>',
  check: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M3.5 8.5l3 3 6-7"/></svg>',
  lock: '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="9" width="12" height="8" rx="2"/><path d="M7 9V6.5a3 3 0 0 1 6 0V9"/></svg>',
  wa: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M21 11.5a8.4 8.4 0 0 1-12.4 7.4L3 20.5l1.7-5.4A8.4 8.4 0 1 1 21 11.5z"/></svg>',
};

export function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

// ── toast ────────────────────────────────────────────────────────────────────
let toastTimer;
export function toast(message, action) {
  const el = $('[data-toast]');
  if (!el) return;
  el.innerHTML = `<span>${esc(message)}</span>${action ? `<button class="btn" type="button">${esc(action.label)}</button>` : ''}`;
  if (action) el.querySelector('button').onclick = () => { el.classList.remove('is-on'); action.run(); };
  el.classList.add('is-on');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('is-on'), 3600);
}

// ── header ───────────────────────────────────────────────────────────────────
function initHeader() {
  const header = $('[data-header]');
  if (!header) return;
  const page = document.body.dataset.page;
  $$('[data-nav]').forEach((a) => { if (a.dataset.nav === page) a.setAttribute('aria-current', 'page'); });

  // Light or dark chrome follows whichever [data-theme] section sits under it.
  const themed = $$('[data-theme]');
  const fallback = document.body.dataset.headerTheme || 'dark';
  let lastY = window.scrollY;
  const update = () => {
    const y = window.scrollY;
    header.classList.toggle('is-scrolled', y > 8);
    const probe = (header.offsetHeight || 68) / 2;
    let theme = fallback;
    for (const s of themed) {
      const r = s.getBoundingClientRect();
      if (r.top <= probe && r.bottom > probe) { theme = s.dataset.theme; }
    }
    header.classList.toggle('is-light', theme === 'light');
    const menuOpen = $('[data-menu]')?.classList.contains('is-open');
    header.classList.toggle('is-hidden', !menuOpen && y > 640 && y > lastY + 2 && !document.body.classList.contains('has-drawer'));
    if (y < lastY - 2 || y < 640) header.classList.remove('is-hidden');
    lastY = y;
  };
  update();
  window.addEventListener('scroll', update, { passive: true });
  window.addEventListener('resize', update);
}

// ── mobile menu ──────────────────────────────────────────────────────────────
function initMenu() {
  const menu = $('[data-menu]');
  const openBtn = $('[data-menu-open]');
  if (!menu || !openBtn) return;
  const set = (open) => {
    menu.classList.toggle('is-open', open);
    menu.setAttribute('aria-hidden', String(!open));
    openBtn.setAttribute('aria-expanded', String(open));
    lockScroll(open);
  };
  openBtn.addEventListener('click', () => set(true));
  $('[data-menu-close]')?.addEventListener('click', () => set(false));
  menu.addEventListener('click', (e) => { if (e.target.closest('a')) set(false); });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && menu.classList.contains('is-open')) set(false); });
}

// ── cart drawer ──────────────────────────────────────────────────────────────
let lastFocus = null;
export function openCart() {
  const drawer = $('[data-cart]');
  if (!drawer) { location.href = '/checkout/'; return; }
  lastFocus = document.activeElement;
  drawer.classList.add('is-open');
  drawer.setAttribute('aria-hidden', 'false');
  $('[data-scrim]').classList.add('is-open');
  document.body.classList.add('has-drawer');
  lockScroll(true);
  setTimeout(() => drawer.focus(), 50);
}
export function closeCart() {
  const drawer = $('[data-cart]');
  if (!drawer) return;
  drawer.classList.remove('is-open');
  drawer.setAttribute('aria-hidden', 'true');
  $('[data-scrim]').classList.remove('is-open');
  document.body.classList.remove('has-drawer');
  lockScroll(false);
  lastFocus?.focus?.();
}

function thumbFor(line) {
  if (line.type === 'label-run' || line.type === 'label-pack') {
    return line.preview
      ? `<div class="line-thumb is-label"><img src="${line.preview}" alt=""></div>`
      : `<div class="line-thumb"></div>`;
  }
  const v = variant(line.sku);
  const snap = cachedSnapshot(line.sku);
  return snap
    ? `<div class="line-thumb"><img src="${snap}" alt=""></div>`
    : `<div class="line-thumb is-label"><img src="${v.label}" alt=""></div>`;
}

function renderCart(snap) {
  const body = $('[data-cart-lines]');
  const foot = $('[data-cart-foot]');
  $$('[data-cart-count]').forEach((el) => {
    const before = el.textContent;
    el.textContent = snap.count;
    el.classList.toggle('is-on', snap.count > 0);
    if (before !== String(snap.count) && snap.count > 0) { el.classList.remove('bump'); void el.offsetWidth; el.classList.add('bump'); }
  });
  if (!body || !foot) return;
  if (!snap.lines.length) {
    body.innerHTML = `<div class="drawer-empty"><p>Your cart is empty.</p>
      <a class="btn btn--navy btn--sm" href="/shop/">Shop US stock</a>
      <p class="small" style="margin-top:14px"><a class="link-btn" href="/studio/">or design a custom label</a></p></div>`;
    foot.innerHTML = '';
    return;
  }
  const blocked = new Set(restockingLines(snap).map((l) => l.id));
  body.innerHTML = snap.lines.map((l) => {
    const meta = l.type === 'product'
      ? `${esc(l.info.meta)} · ${money(l.price.each)} each`
      : `${esc(l.info.meta)}<br>${l.info.items.map(esc).join('<br>')}<br>Labels ${money(l.price.labelFee)} · ${l.price.labels.toLocaleString()} × ${cents(l.price.rate)}, ${l.type === 'label-pack' ? 'shipped to you' : 'shipped separately'}`;
    const actions = l.type === 'product'
      ? `<div class="stepper" role="group" aria-label="Quantity">
           <button type="button" data-dec="${l.id}" aria-label="Decrease">${icons.minus}</button>
           <output>${l.qty}</output>
           <button type="button" data-inc="${l.id}" aria-label="Increase">${icons.plus}</button>
         </div>`
      : `<a class="link-btn" href="/studio/?edit=${encodeURIComponent(l.designId || '')}">Edit design</a>`;
    return `<div class="line">
      ${thumbFor(l)}
      <div>
        <div class="line-title">${esc(l.info.title)}</div>
        <div class="line-meta">${meta}</div>
        ${blocked.has(l.id) ? '<div class="line-warn">Restocking — remove to check out</div>' : ''}
        <div class="line-actions">${actions}<button class="link-btn" type="button" data-remove="${l.id}">Remove</button></div>
      </div>
      <div class="line-price">${money(l.price.total)}</div>
    </div>`;
  }).join('') + labelNudge(snap);
  foot.innerHTML = `
    <div class="totals">
      <div class="row"><span>Subtotal</span><span>${money(snap.subtotal)}</span></div>
      ${snap.shippingLines.map((x) => `<div class="row muted"><span>${esc(x.label)}</span><span>${x.usd ? money(x.usd) : 'Free'}</span></div>`).join('')}
      <div class="row total"><span>Total</span><span>${money(snap.total)}</span></div>
    </div>
    ${snap.hasStockItems && snap.ship.id === 'standard' ? `<p class="tiny muted" style="margin:10px 0 0">Need it faster? Choose overnight (${money(shippingOption('overnight').usd)}) at checkout.</p>` : ''}
    ${snap.hasLabelRun || snap.hasLabelPack ? `<p class="tiny muted" style="margin:12px 0 0">Custom labels are printed to order and ship separately, in about ${snap.labelDays} days — your peptides don't wait for them. We email you a print proof first; nothing prints until you approve it.</p>` : ''}
    ${blocked.size ? '<p class="line-warn" style="margin:12px 0 0">Some items are restocking. Remove them to check out.</p>' : ''}
    <a class="btn btn--navy btn--block btn--lg ${blocked.size ? 'is-disabled' : ''}" style="margin-top:16px" href="/checkout/" ${blocked.size ? 'aria-disabled="true" tabindex="-1"' : ''}>Checkout ${icons.arrow}</a>
    <a class="btn btn--ghost btn--block" style="margin-top:12px;height:auto" target="_blank" rel="noopener" href="${waLink(orderMessage(cart.snapshot('crypto')))}">Prefer crypto? Order on WhatsApp</a>`;
}

/** Peptides in the cart but no labels on them: say plainly that we label them. */
function labelNudge(snap) {
  const first = snap.lines.find((l) => l.type === 'product');
  if (!first || snap.hasLabelRun) return '';
  return `<a class="drawer-nudge" href="/studio/?sku=${encodeURIComponent(first.sku)}">
    <span class="drawer-nudge-icon" aria-hidden="true">${icons.tag}</span>
    <span><strong>Put your brand on these vials</strong><small>${cents(TOP_LABEL_RATE)} a label, no minimums — the labels ship free</small></span>
    ${icons.arrow}
  </a>`;
}

function initCart() {
  cart.subscribe(renderCart);
  onStock(() => renderCart(cart.snapshot()));
  document.addEventListener('click', (e) => {
    const t = e.target.closest('[data-cart-open],[data-cart-close],[data-scrim],[data-inc],[data-dec],[data-remove]');
    if (!t) return;
    if (t.hasAttribute('data-cart-open')) { e.preventDefault(); openCart(); }
    else if (t.hasAttribute('data-cart-close') || t.hasAttribute('data-scrim')) closeCart();
    else if (t.dataset.inc) { const l = cart.snapshot().lines.find((x) => x.id === t.dataset.inc); if (l) cart.setQty(l.id, l.qty + 1); }
    else if (t.dataset.dec) { const l = cart.snapshot().lines.find((x) => x.id === t.dataset.dec); if (l) (l.qty <= 1 ? cart.remove(l.id) : cart.setQty(l.id, l.qty - 1)); }
    else if (t.dataset.remove) cart.remove(t.dataset.remove);
  });
  document.addEventListener('keydown', (e) => {
    const drawer = $('[data-cart]');
    if (!drawer?.classList.contains('is-open')) return;
    if (e.key === 'Escape') closeCart();
    if (e.key === 'Tab') {               // keep focus inside the open drawer
      const f = $$('a[href],button:not([disabled]),input,select,[tabindex]:not([tabindex="-1"])', drawer);
      if (!f.length) return;
      const first = f[0], last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  });
}

export function addedToCart(label) {
  openCart();
  toast(`${label} added to cart`);
}

export function initChrome() {
  document.querySelectorAll('[data-wa]').forEach((a) => { a.href = waLink(); a.target = '_blank'; a.rel = 'noopener'; });
  document.querySelectorAll('[data-year]').forEach((el) => { el.textContent = new Date().getFullYear(); });
  initHeader();
  initMenu();
  initCart();
}

export { $, $$, KIT_VIALS };

/** Pill segmented control with a sliding thumb. */
export function segmented(el, onPick) {
  const thumb = el.querySelector('.thumb');
  const btns = [...el.querySelectorAll('button')];
  const place = () => {
    const b = btns.find((x) => x.getAttribute('aria-pressed') === 'true');
    if (!b || !thumb) return;
    thumb.style.width = `${b.offsetWidth}px`;
    thumb.style.transform = `translateX(${b.offsetLeft - 4}px)`;
  };
  el.addEventListener('click', (e) => {
    const b = e.target.closest('button');
    if (!b || !btns.includes(b)) return;
    btns.forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
    place();
    onPick?.(b);
  });
  new ResizeObserver(place).observe(el);
  document.fonts?.ready.then(place);
  place();
  return {
    set(pred) { btns.forEach((x) => x.setAttribute('aria-pressed', String(!!pred(x)))); place(); },
    place,
  };
}
