// Research-use gate (Jordan, 2026-11-29: "when someone first lands on the page, there needs
// to be an attestation that they need to check saying that's for research use only, and
// they also need to enter their date of birth and confirm they're over 21").
//
// Every page shows it until the visitor enters a date of birth that makes them 21 or older,
// confirms they are 21+, confirms research use only and agrees to the terms. Remembered on
// this device for 30 days. The policy pages stay readable, so the terms can be read before
// they are agreed to. Checkout asks again and records the answers with the order.
import { lockScroll } from './motion.js';

const KEY = 'nl.gate.v1';
const REMEMBER_DAYS = 30;
export const MIN_AGE = 21;
// terms, privacy, shipping, refunds — and /coa/, the lab results a vial's QR code opens,
// which has never been gated (HANDOFF §44, §50).
const OPEN_PAGES = new Set(['legal', 'coa']);

/** Full years between `dob` and `today`. */
export function ageOn(dob, today = new Date()) {
  let age = today.getFullYear() - dob.getFullYear();
  const m = today.getMonth() - dob.getMonth();
  if (m < 0 || (m === 0 && today.getDate() < dob.getDate())) age -= 1;
  return age;
}

/** A real calendar date from month / day / year fields (not in the future), or null. */
export function parseDob(m, d, y) {
  const mm = Number(m), dd = Number(d), yy = Number(y);
  if (![mm, dd, yy].every(Number.isInteger)) return null;
  if (yy < 1900 || mm < 1 || mm > 12 || dd < 1 || dd > 31) return null;
  const dt = new Date(yy, mm - 1, dd);
  if (dt.getFullYear() !== yy || dt.getMonth() !== mm - 1 || dt.getDate() !== dd) return null;
  return dt > new Date() ? null : dt;
}

/** Month / day / year boxes that behave like one field: digits past a box's length spill
 *  into the next (paste, autofill, fast typing), "04/17/1995" splits on its separators,
 *  and Backspace in an empty box steps back. Box lengths come from data-max. */
export function wireDateParts(inputs, onChange) {
  const max = inputs.map((el) => Number(el.dataset.max) || 2);
  const fill = (from, parts) => {
    let j = from;
    for (const part of parts) {
      if (j >= inputs.length) break;
      inputs[j].value = part.slice(0, max[j]);
      j += 1;
    }
    return Math.max(from, Math.min(j - 1, inputs.length - 1));
  };
  inputs.forEach((el, i) => {
    el.addEventListener('input', () => {
      const groups = el.value.split(/\D+/).filter(Boolean);
      let last = i;
      if (groups.length > 1) {
        last = fill(i, groups.map((g, k) => (i + k < 2 && g.length === 1 ? `0${g}` : g)));
      } else {
        let digits = el.value.replace(/\D/g, '');
        const parts = [];
        for (let j = i; j < inputs.length && digits; j++) {
          parts.push(digits.slice(0, max[j]));
          digits = digits.slice(max[j]);
        }
        if (parts.length) last = fill(i, parts);
        else el.value = '';
      }
      const cur = inputs[last];
      const next = cur.value.length >= max[last] ? inputs[last + 1] : null;
      (next || cur).focus();
      onChange?.();
    });
    el.addEventListener('keydown', (e) => {
      if (e.key === 'Backspace' && !el.value && inputs[i - 1]) { e.preventDefault(); inputs[i - 1].focus(); }
    });
  });
}

export const isoDate = (dt) => `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, '0')}-${String(dt.getDate()).padStart(2, '0')}`;

function storeGet() {
  for (const s of [localStorage, sessionStorage]) {
    try { const v = s.getItem(KEY); if (v) return v; } catch { /* blocked */ }
  }
  return null;
}

/** This visitor's confirmation, if it exists, is under 30 days old and still says 21+. */
export function gateRecord() {
  try {
    const r = JSON.parse(storeGet() || 'null');
    if (!r?.dob || !r?.at || Date.now() - Date.parse(r.at) > REMEMBER_DAYS * 864e5) return null;
    const [y, m, d] = String(r.dob).split('-');
    const dob = parseDob(m, d, y);
    return dob && ageOn(dob) >= MIN_AGE ? { ...r, dobDate: dob } : null;
  } catch { return null; }
}

function remember(dob) {
  const rec = JSON.stringify({ v: 1, dob: isoDate(dob), age21: true, researchUseOnly: true, terms: true, at: new Date().toISOString() });
  try { localStorage.setItem(KEY, rec); return; } catch { /* private mode */ }
  try { sessionStorage.setItem(KEY, rec); } catch { /* asked again next page */ }
}

const tick = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M3.5 8.5l3 3 6-7"/></svg>';
const check = (key, title, body) => `<label class="check"><input type="checkbox" data-gate-check="${key}"><span class="box">${tick}</span><span><strong>${title}</strong><small>${body}</small></span></label>`;

export function initGate() {
  if (OPEN_PAGES.has(document.body.dataset.page) || gateRecord()) return;
  const gate = document.createElement('div');
  gate.className = 'gate';
  gate.setAttribute('role', 'dialog');
  gate.setAttribute('aria-modal', 'true');
  gate.setAttribute('aria-labelledby', 'gate-title');
  // Lenis cancels wheel scrolling while the page is locked unless the element under the
  // pointer opts out — without this a gate taller than the window could not be scrolled
  // to its Enter button (2026-11-29: Jordan could not get past it on a laptop).
  gate.setAttribute('data-lenis-prevent', '');
  gate.innerHTML = `
    <div class="gate-panel" data-gate-main>
      <div class="gate-body">
      <img class="gate-logo" src="/img/logo-white.png" alt="Northline Group" width="122" height="74">
      <p class="eyebrow">Research use only · 21+</p>
      <h2 class="gate-title" id="gate-title">Laboratory access</h2>
      <p class="gate-lede">Northline supplies research compounds and custom labels to qualified adults for in-vitro laboratory research. Confirm the following to continue.</p>
      <fieldset class="gate-dob">
        <legend>Date of birth</legend>
        <div class="gate-dob-row">
          <input class="input" data-dob="m" data-max="2" inputmode="numeric" placeholder="MM" autocomplete="bday-month" aria-label="Month of birth">
          <input class="input" data-dob="d" data-max="2" inputmode="numeric" placeholder="DD" autocomplete="bday-day" aria-label="Day of birth">
          <input class="input" data-dob="y" data-max="4" inputmode="numeric" placeholder="YYYY" autocomplete="bday-year" aria-label="Year of birth">
        </div>
        <p class="gate-msg" data-dob-msg aria-live="polite"></p>
      </fieldset>
      <div class="gate-checks">
        ${check('age21', 'I am 21 years of age or older', 'You must be an adult to view or buy from this site.')}
        ${check('ruo', 'Research use only', 'I am buying for in-vitro laboratory research. These products are not for human or animal use, consumption or self-administration.')}
        ${check('terms', 'Terms and privacy', 'I agree to the <a href="/terms.html" target="_blank" rel="noopener">Terms of Service</a> and <a href="/privacy.html" target="_blank" rel="noopener">Privacy Policy</a>.')}
      </div>
      </div>
      <div class="gate-actions">
        <p class="gate-count" data-gate-count aria-live="polite">0 of 4 confirmed</p>
        <button class="btn btn--white btn--lg btn--block" type="button" data-gate-enter disabled>Enter Northline</button>
        <button class="link-btn gate-decline" type="button" data-gate-decline>I don't meet these</button>
        <p class="gate-fine">Remembered on this device for 30 days. You'll confirm again, and sign, at checkout.</p>
      </div>
    </div>
    <div class="gate-panel gate-denied" data-gate-denied hidden>
      <p class="eyebrow">Access restricted</p>
      <h2 class="gate-title">Adults 21+ buying for research only.</h2>
      <p class="gate-lede">Northline sells only to adults 21 and over, for in-vitro laboratory research. If that isn't you, please leave this site.</p>
      <a class="btn btn--white btn--lg btn--block" href="https://www.google.com" rel="noopener noreferrer">Leave this site</a>
      <button class="link-btn gate-decline" type="button" data-gate-back>Go back</button>
    </div>`;
  document.body.appendChild(gate);
  document.documentElement.classList.add('has-gate');
  lockScroll(true);

  const $ = (s) => gate.querySelector(s);
  const dob = { m: $('[data-dob="m"]'), d: $('[data-dob="d"]'), y: $('[data-dob="y"]') };
  const checks = [...gate.querySelectorAll('[data-gate-check]')];
  const msg = $('[data-dob-msg]');
  const enter = $('[data-gate-enter]');
  let dobOk = null;

  const update = () => {
    const filled = dob.m.value && dob.d.value && dob.y.value.length === 4;
    const dt = filled ? parseDob(dob.m.value, dob.d.value, dob.y.value) : null;
    dobOk = dt && ageOn(dt) >= MIN_AGE ? dt : null;
    msg.classList.toggle('is-ok', !!dobOk);
    msg.textContent = !filled ? '' : !dt ? 'Enter a real date of birth.'
      : !dobOk ? `You must be ${MIN_AGE} or older to use this site.` : `Confirmed: ${MIN_AGE} or older.`;
    const n = checks.filter((c) => c.checked).length + (dobOk ? 1 : 0);
    $('[data-gate-count]').textContent = `${n} of ${checks.length + 1} confirmed`;
    enter.disabled = n < checks.length + 1;
  };

  wireDateParts([dob.m, dob.d, dob.y], update);
  checks.forEach((c) => c.addEventListener('change', update));

  // Enter anywhere in the gate goes in once everything is confirmed (links still follow)
  gate.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !enter.disabled && !e.target.closest('a, button')) { e.preventDefault(); enter.click(); }
  });
  enter.addEventListener('click', () => {
    if (!dobOk || checks.some((c) => !c.checked)) return;
    remember(dobOk);
    gate.classList.add('is-leaving');
    setTimeout(() => {
      gate.remove();
      document.documentElement.classList.remove('has-gate');
      lockScroll(false);
      document.dispatchEvent(new CustomEvent('nl:gate', { detail: gateRecord() }));
    }, 350);
  });
  const show = (denied) => {
    $('[data-gate-main]').hidden = denied;
    $('[data-gate-denied]').hidden = !denied;
    (denied ? $('[data-gate-denied] a') : dob.m).focus();
  };
  $('[data-gate-decline]').addEventListener('click', () => show(true));
  $('[data-gate-back]').addEventListener('click', () => show(false));

  // keep keyboard focus inside the gate
  gate.addEventListener('keydown', (e) => {
    if (e.key !== 'Tab') return;
    const panel = gate.querySelector('.gate-panel:not([hidden])');
    const f = [...panel.querySelectorAll('a[href],button:not([disabled]),input')];
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  });
  setTimeout(() => dob.m.focus({ preventScroll: true }), 60);
}
