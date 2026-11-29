import { boot } from '../lib/boot.js';
import '../../styles/product.css';
import '../../styles/shop.css';
import { products, categories, searchText } from '../lib/catalog.js';
import { productCard, hydrateSnapshots, bindProductClicks, openFromHash, markStock, drawLabelFans } from '../lib/products-ui.js';
import { stockState, anyInStock, onStock } from '../lib/stock.js';
import { esc } from '../lib/ui.js';

boot();

const grid = document.querySelector('[data-grid]');
const catsEl = document.querySelector('[data-cats]');
const search = document.querySelector('[data-search]');
const empty = document.querySelector('[data-empty]');
const bar = document.querySelector('[data-bar]');

const all = products();
const params = new URLSearchParams(location.search);
let cat = params.get('c') || 'all';
let q = '';

function renderCats() {
  const counts = Object.fromEntries(categories().map((c) => [c.id, all.filter((p) => p.category === c.id).length]));
  const list = [{ id: 'all', name: 'All' }, ...categories()];
  catsEl.innerHTML = list.map((c) => `<button class="chip" type="button" data-cat="${c.id}" aria-pressed="${c.id === cat}">
    ${esc(c.name)} <span class="count">${c.id === 'all' ? all.length : counts[c.id]}</span></button>`).join('');
}

function render() {
  const needle = q.trim().toLowerCase();
  const list = all.filter((p) => (cat === 'all' || p.category === cat) && (!needle || searchText(p).includes(needle)));
  grid.innerHTML = list.map((p) => productCard(p)).join('');
  [...grid.children].forEach((el, i) => { el.style.animationDelay = `${Math.min(i, 12) * 40}ms`; });
  empty.hidden = list.length > 0;
  hydrateSnapshots(grid);
  if (stockState().status !== 'loading') markStock(grid);
}

catsEl.addEventListener('click', (e) => {
  const b = e.target.closest('[data-cat]');
  if (!b) return;
  cat = b.dataset.cat;
  renderCats();
  render();
  const url = new URL(location.href);
  if (cat === 'all') url.searchParams.delete('c'); else url.searchParams.set('c', cat);
  history.replaceState(null, '', url);
});
search.addEventListener('input', () => { q = search.value; render(); });
document.querySelector('[data-clear]').addEventListener('click', () => { search.value = ''; q = ''; render(); search.focus(); });

const io = new IntersectionObserver(([e]) => bar.classList.toggle('is-stuck', e.intersectionRatio < 1), { threshold: [1], rootMargin: '-69px 0px 0px 0px' });
io.observe(bar);

renderCats();
render();
markStock(grid);
const stockBanner = document.querySelector('[data-stock-banner]');
onStock((st) => {
  const none = st.status === 'error' || (st.status === 'ok' && !anyInStock());
  stockBanner.hidden = !none;
  stockBanner.innerHTML = st.status === 'error'
    ? "<strong>We couldn't check stock just now.</strong> Please try again in a minute, or ask on WhatsApp."
    : "<strong>We're restocking.</strong> Products go back on sale here as new stock is released. Prices below are what you'll pay.";
});
bindProductClicks(grid);
drawLabelFans();
openFromHash();
window.addEventListener('hashchange', openFromHash);
