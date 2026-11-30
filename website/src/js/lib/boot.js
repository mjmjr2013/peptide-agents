// Shared entry: fonts, base styles, chrome and motion. Every page imports this first.
import '@fontsource-variable/inter';
import '@fontsource-variable/inter-tight';
import '@fontsource/instrument-serif/400.css';
import '@fontsource/instrument-serif/400-italic.css';
import '@fontsource-variable/jetbrains-mono';
import '../../styles/base.css';
import '../../styles/components.css';
import '../../styles/gate.css';
import '../../styles/chat.css';
import { initChrome } from './ui.js';
import { initGate } from './gate.js';
import { initChat } from './chat.js';
import { initMotion, reveals, splitHeadings } from './motion.js';
import { SITE } from './config.js';
import { loadStock } from './stock.js';
import { money, shippingOption, products, maxKitSavingPct, LABEL_ORDER_DAYS, LABELS_ONLY_SHIPPING } from './catalog.js';

export function boot({ smooth = true } = {}) {
  loadStock();
  initMotion({ smooth });
  initChrome();
  initGate();                       // research use only, 21+ (lib/gate.js)
  initChat();                       // Lily, once the gate is passed (lib/chat.js)
  // Until the card gateway is live, copy that promises card checkout says so.
  if (SITE.payments.card.mode === 'off') {
    const swap = {
      title: 'Order online',
      body: 'Card checkout is launching soon. Until then, checkout hands your order to our rep on WhatsApp to pay in crypto.',
      faq: 'Card checkout is launching soon. For now, check out as normal and your order goes to our rep on WhatsApp to pay in crypto.',
    };
    document.querySelectorAll('[data-card-copy]').forEach((el) => { if (swap[el.dataset.cardCopy]) el.textContent = swap[el.dataset.cardCopy]; });
  }
  // Shipping amounts in page copy come from the catalog (core/shipping.py):
  // <span data-ship> is standard, <span data-ship="overnight"> the faster speed.
  // <span data-ship="labels"> is the flat shipping on labels bought on their own.
  document.querySelectorAll('[data-ship]').forEach((el) => {
    el.textContent = money(el.dataset.ship === 'labels' ? LABELS_ONLY_SHIPPING : shippingOption(el.dataset.ship || 'standard').usd);
  });
  document.querySelectorAll('[data-ship-days]').forEach((el) => { el.textContent = shippingOption('standard').detail; });
  document.querySelectorAll('[data-label-days]').forEach((el) => { el.textContent = String(LABEL_ORDER_DAYS); });
  // counts and savings that move with the catalog, so the copy cannot go stale
  document.querySelectorAll('[data-count="products"]').forEach((el) => { el.textContent = String(products().length); });
  document.querySelectorAll('[data-kit-save]').forEach((el) => { el.textContent = `${maxKitSavingPct()}%`; });
  requestAnimationFrame(() => { reveals(); splitHeadings(); });
}
