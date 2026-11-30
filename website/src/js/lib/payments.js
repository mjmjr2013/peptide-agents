// Card payments + order submission.
//
// SeamlessChex runs card payments on an NMI-platform gateway. The browser side is
// Collect.js "inline" mode: the gateway injects its own iframes into our three
// field boxes, so the card number, expiry and CVV are typed into the GATEWAY's
// page, never ours (PCI scope stays SAQ A). On submit Collect.js hands back a
// single-use payment_token (valid 24 h), which we send to our server. The server
// re-prices the order from core/price_sheets.py and charges it with
//   POST https://<gateway host>/api/transact.php
//   type=sale  security_key=<PRIVATE key>  payment_token=…  amount=…  orderid=…
//   first_name/last_name/address1/city/state/zip/country/email/phone (for AVS)
// and answers the page with the order number. That server endpoint is NOT part
// of this site — see website/README.md ("Card payments") for the contract.
//
// Modes (src/js/lib/config.js): off · demo · live.

import { SITE } from './config.js';

const PROD_HOSTS = ['northlinesupplies.com', 'www.northlinesupplies.com'];

/** Card mode actually in force. A demo build can never take "payments" on the real domain. */
export function cardMode() {
  const m = SITE.payments.card.mode;
  if (m === 'demo' && PROD_HOSTS.includes(location.hostname)) return 'off';
  if (m === 'live' && (!SITE.payments.card.tokenizationKey || !SITE.apiBase)) return 'off';
  return m;
}

// ── card brand + validation helpers (demo fields only) ───────────────────────
export function cardBrand(num) {
  const n = num.replace(/\D/g, '');
  if (/^4/.test(n)) return 'visa';
  if (/^(5[1-5]|2(2[2-9]|[3-6]\d|7[01]|720))/.test(n)) return 'mastercard';
  if (/^3[47]/.test(n)) return 'amex';
  if (/^(6011|65|64[4-9]|622)/.test(n)) return 'discover';
  return '';
}

export function luhn(num) {
  const d = num.replace(/\D/g, '');
  if (d.length < 12) return false;
  let sum = 0, alt = false;
  for (let i = d.length - 1; i >= 0; i--) {
    let x = Number(d[i]);
    if (alt) { x *= 2; if (x > 9) x -= 9; }
    sum += x; alt = !alt;
  }
  return sum % 10 === 0;
}

function formatNumber(v) {
  const d = v.replace(/\D/g, '').slice(0, 19);
  if (cardBrand(d) === 'amex') return [d.slice(0, 4), d.slice(4, 10), d.slice(10, 15)].filter(Boolean).join(' ');
  return d.replace(/(.{4})/g, '$1 ').trim();
}

function formatExpiry(v, deleting) {
  const d = v.replace(/\D/g, '').slice(0, 4);
  if (d.length >= 3) return `${d.slice(0, 2)} / ${d.slice(2)}`;
  if (d.length === 2 && !deleting) return `${d} / `;
  return d;
}

function expiryValid(v) {
  const m = v.match(/^(\d{2}) \/ (\d{2})$/);
  if (!m) return false;
  const mm = Number(m[1]), yy = Number(m[2]) + 2000;
  if (mm < 1 || mm > 12) return false;
  const now = new Date();
  return yy > now.getFullYear() || (yy === now.getFullYear() && mm >= now.getMonth() + 1);
}

// ── demo adapter: look-alike fields, nothing leaves the browser ──────────────
function demoAdapter({ number, expiry, cvv, onChange }) {
  const make = (box, attrs) => {
    const i = document.createElement('input');
    Object.assign(i, attrs);
    i.className = 'cf-input';
    box.replaceChildren(i);
    return i;
  };
  const num = make(number, { inputMode: 'numeric', autocomplete: 'off', placeholder: '1234 1234 1234 1234', ariaLabel: 'Card number' });
  const exp = make(expiry, { inputMode: 'numeric', autocomplete: 'off', placeholder: 'MM / YY', ariaLabel: 'Expiry date' });
  const cvc = make(cvv, { inputMode: 'numeric', autocomplete: 'off', placeholder: 'CVC', ariaLabel: 'Security code' });
  const state = { number: false, expiry: false, cvv: false, brand: '' };
  const emit = () => onChange?.({ ...state });
  num.addEventListener('input', () => {
    num.value = formatNumber(num.value);
    state.brand = cardBrand(num.value);
    const len = num.value.replace(/\D/g, '').length;
    state.number = luhn(num.value) && (state.brand === 'amex' ? len === 15 : len >= 13);
    if (state.number) exp.focus();
    emit();
  });
  exp.addEventListener('input', (e) => {
    exp.value = formatExpiry(exp.value, e.inputType === 'deleteContentBackward');
    state.expiry = expiryValid(exp.value);
    if (state.expiry) cvc.focus();
    emit();
  });
  cvc.addEventListener('input', () => {
    cvc.value = cvc.value.replace(/\D/g, '').slice(0, 4);
    state.cvv = cvc.value.length >= (state.brand === 'amex' ? 4 : 3);
    emit();
  });
  [num, exp, cvc].forEach((i) => {
    i.addEventListener('focus', () => i.parentElement.classList.add('is-focus'));
    i.addEventListener('blur', () => i.parentElement.classList.remove('is-focus'));
  });
  return {
    ready: Promise.resolve(),
    state: () => ({ ...state }),
    async tokenize() {
      if (!state.number) throw Object.assign(new Error('Check your card number.'), { field: 'number' });
      if (!state.expiry) throw Object.assign(new Error('Check the expiry date.'), { field: 'expiry' });
      if (!state.cvv) throw Object.assign(new Error('Check the security code.'), { field: 'cvv' });
      await new Promise((r) => setTimeout(r, 700));
      const digits = num.value.replace(/\D/g, '');
      return { token: `demo_${Date.now().toString(36)}`, card: { type: state.brand || 'card', number: `${digits.slice(0, 6)}******${digits.slice(-4)}` } };
    },
    destroy() { [number, expiry, cvv].forEach((b) => b.replaceChildren()); },
  };
}

// ── live adapter: SeamlessChex / NMI Collect.js inline fields ────────────────
let collectLoad = null;
function loadCollect(url, key) {
  if (collectLoad) return collectLoad;
  collectLoad = new Promise((resolve, reject) => {
    const s = document.createElement('script');
    s.src = url;
    s.dataset.tokenizationKey = key;
    s.dataset.variant = 'inline';
    s.onload = () => (window.CollectJS ? resolve(window.CollectJS) : reject(new Error('Card form failed to load')));
    s.onerror = () => reject(new Error('Card form failed to load'));
    document.head.appendChild(s);
  });
  return collectLoad;
}

function collectAdapter({ number, expiry, cvv, onChange }) {
  const { collectJsUrl, tokenizationKey } = SITE.payments.card;
  const state = { number: false, expiry: false, cvv: false, brand: '' };
  let pending = null;
  let readyResolve, readyReject;
  const ready = new Promise((res, rej) => { readyResolve = res; readyReject = rej; });
  const field = { ccnumber: 'number', ccexp: 'expiry', cvv: 'cvv' };
  const font = '-apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", sans-serif';
  loadCollect(collectJsUrl, tokenizationKey).then((CollectJS) => {
    CollectJS.configure({
      variant: 'inline',
      styleSniffer: false,
      // the checkout is dark (2026-11-29): light text inside the gateway's card fields
      customCss: { 'font-family': font, 'font-size': '16px', color: '#f3f6fb', 'background-color': 'transparent', border: 'none', height: '48px', padding: '0' },
      placeholderCss: { color: 'rgba(229, 237, 248, 0.5)' },
      focusCss: { color: '#f3f6fb' },
      invalidCss: { color: '#ff9b92' },
      validCss: { color: '#f3f6fb' },
      fields: {
        ccnumber: { selector: `#${number.id}`, title: 'Card number', placeholder: '1234 1234 1234 1234' },
        ccexp: { selector: `#${expiry.id}`, title: 'Expiry date', placeholder: 'MM / YY' },
        cvv: { display: 'show', selector: `#${cvv.id}`, title: 'Security code', placeholder: 'CVC' },
      },
      timeoutDuration: 20000,
      fieldsAvailableCallback: () => readyResolve(),
      validationCallback: (f, valid) => { if (field[f]) { state[field[f]] = !!valid; onChange?.({ ...state }); } },
      timeoutCallback: () => { pending?.reject(new Error('The card check timed out. Please try again.')); pending = null; },
      callback: (r) => {
        if (!pending) return;
        if (r?.token) pending.resolve({ token: r.token, card: r.card || {} });
        else pending.reject(new Error('Your card could not be read. Please check the details.'));
        pending = null;
      },
    });
  }).catch(readyReject);
  return {
    ready,
    state: () => ({ ...state }),
    tokenize() {
      return new Promise((resolve, reject) => {
        if (!window.CollectJS) { reject(new Error('The card form is still loading.')); return; }
        pending = { resolve, reject };
        window.CollectJS.startPaymentRequest();
      });
    },
    destroy() {},
  };
}

export function mountCardFields(els) {
  const mode = cardMode();
  if (mode === 'live') return collectAdapter(els);
  if (mode === 'demo') return demoAdapter(els);
  return null;
}

// ── order submission ─────────────────────────────────────────────────────────
/**
 * POST the order to the server, which re-prices it, charges the token and records
 * it with the rest of Northline's orders. Resolves to { orderId, total, status }.
 */
export async function submitCardOrder(payload) {
  if (cardMode() === 'demo') {
    await new Promise((r) => setTimeout(r, 900));
    const d = new Date();
    const ymd = `${d.getFullYear()}${String(d.getMonth() + 1).padStart(2, '0')}${String(d.getDate()).padStart(2, '0')}`;
    const tail = Math.random().toString(16).slice(2, 6).toUpperCase();
    return { orderId: `NL-${ymd}-${tail}`, total: payload.client.total, status: 'paid', demo: true };
  }
  const res = await fetch(`${SITE.apiBase}/api/web/orders`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  let body = {};
  try { body = await res.json(); } catch { /* non-JSON error page */ }
  if (!res.ok || !body.ok) {
    throw new Error(body.error || 'Your payment could not be completed. You have not been charged.');
  }
  return { orderId: body.orderId, total: body.total, status: body.status || 'paid' };
}
