// /coa/ — lab results, the QR target printed on every vial label (HANDOFF §50). Rebuilt in the
// new design; until §50 it was a one-file export of the old site.
//
// The list is the shop's own catalog (src/data/catalog.json), so it can never drift from what
// we sell. No report is published yet, so each compound in the list reads "COA pending" and
// offers a "Request the report" email — the state the old page was in.
//
// Never put a purity, mass, endotoxin result or test date here that did not come from a real
// lab report. The old page's template carried placeholder figures for a "published" mode that
// was never switched on; they were deliberately not carried over (tests/test_site_coa.py).
import { boot } from '../lib/boot.js';
import '../../styles/coa.css';
import { products, categories, searchText } from '../lib/catalog.js';
import { esc } from '../lib/ui.js';

boot();

const REPORT_EMAIL = 'jordan@northlinesupplies.com';
// What a published report covers, per compound. All pending until reports go up.
const CHECKS = ['Purity by HPLC', 'Identity by mass spec', 'Sterility · endotoxin', 'Full COA (PDF)'];
const MAIL_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 6h18v12H3z"/><path d="M3 7l9 6 9-6"/></svg>';

const all = products();
const catName = Object.fromEntries(categories().map((c) => [c.id, c.name]));

const listEl = document.querySelector('[data-list]');
const catsEl = document.querySelector('[data-cats]');
const search = document.querySelector('[data-search]');
const countEl = document.querySelector('[data-count]');
const empty = document.querySelector('[data-empty]');
const bar = document.querySelector('[data-bar]');

let cat = 'all';
let q = '';

/** "10 · 20 · 30 mg" when every strength shares a unit, otherwise each strength in full. */
function strengths(p) {
  const parts = p.variants.map((v) => /^([\d.,]+)\s*(\S.*)$/.exec(String(v.strength).trim()));
  if (parts.every(Boolean) && new Set(parts.map((m) => m[2])).size === 1) {
    return `${parts.map((m) => m[1]).join(' · ')} ${parts[0][2]}`;
  }
  return p.variants.map((v) => v.strength).join(' · ');
}

const skus = (p) => p.variants.map((v) => v.sku).join(' · ');
const haystack = new Map(all.map((p) => [p.id, `${searchText(p)} ${skus(p).toLowerCase()}`]));

function item(p, i) {
  const subject = encodeURIComponent(`COA request: ${p.name}`);
  return `<details class="coa-item" id="${esc(p.id)}" style="animation-delay:${Math.min(i, 12) * 35}ms">
  <summary>
    <span class="coa-id">
      <span class="coa-name">${esc(p.name)}</span>
      <span class="coa-meta">${esc(catName[p.category] || '')} · ${esc(strengths(p))}</span>
      <span class="coa-skus mono">${esc(skus(p))}</span>
    </span>
    <span class="coa-tag"><i aria-hidden="true"></i>COA pending</span>
  </summary>
  <div class="coa-panel">
    <div>
      <p class="coa-panel-head">What we publish for this compound</p>
      <ul class="coa-checks">${CHECKS.map((c) => `<li><span>${c}</span><b>Pending</b></li>`).join('')}</ul>
    </div>
    <div class="coa-ask">
      <p>Testing for ${esc(p.name)} is in progress. The report appears here the day it clears the lab.</p>
      <a class="btn btn--white" href="mailto:${REPORT_EMAIL}?subject=${subject}">${MAIL_ICON} Request the report</a>
    </div>
  </div>
</details>`;
}

function renderCats() {
  const counts = Object.fromEntries(categories().map((c) => [c.id, all.filter((p) => p.category === c.id).length]));
  const list = [{ id: 'all', name: 'All' }, ...categories().filter((c) => counts[c.id])];
  catsEl.innerHTML = list.map((c) => `<button class="chip" type="button" data-cat="${c.id}" aria-pressed="${c.id === cat}">
    ${esc(c.name)} <span class="count">${c.id === 'all' ? all.length : counts[c.id]}</span></button>`).join('');
}

function render() {
  const needle = q.trim().toLowerCase();
  const list = all.filter((p) => (cat === 'all' || p.category === cat) && (!needle || haystack.get(p.id).includes(needle)));
  listEl.innerHTML = list.map(item).join('');
  countEl.textContent = list.length === 1 ? '1 result' : `${list.length} results`;
  empty.hidden = list.length > 0;
}

/** /coa/#glp-3-rt opens that compound (the vial QR code itself carries no hash). */
function openFromHash() {
  const id = decodeURIComponent(location.hash.slice(1));
  if (!id) return;
  let el = listEl.querySelector(`details[id="${CSS.escape(id)}"]`);
  if (!el && all.some((p) => p.id === id)) {        // filtered out: show everything again
    cat = 'all'; q = ''; search.value = '';
    renderCats(); render();
    el = listEl.querySelector(`details[id="${CSS.escape(id)}"]`);
  }
  if (!el) return;
  el.open = true;
  requestAnimationFrame(() => el.scrollIntoView({ block: 'start' }));
}

catsEl.addEventListener('click', (e) => {
  const b = e.target.closest('[data-cat]');
  if (!b) return;
  cat = b.dataset.cat;
  renderCats();
  render();
});
search.addEventListener('input', () => { q = search.value; render(); });
document.querySelector('[data-clear]').addEventListener('click', () => { search.value = ''; q = ''; render(); search.focus(); });

const io = new IntersectionObserver(([e]) => bar.classList.toggle('is-stuck', e.intersectionRatio < 1),
  { threshold: [1], rootMargin: '-69px 0px 0px 0px' });
io.observe(bar);

document.querySelector('[data-coa-count]').textContent = String(all.length);
renderCats();
render();
openFromHash();
window.addEventListener('hashchange', openFromHash);
