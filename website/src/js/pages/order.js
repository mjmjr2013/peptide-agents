import { boot } from '../lib/boot.js';
import '../../styles/order.css';
import { money } from '../lib/catalog.js';
import { esc } from '../lib/ui.js';

boot();

const root = document.querySelector('[data-order]');
let order = null;
try { order = JSON.parse(sessionStorage.getItem('nl.lastOrder') || 'null'); } catch { /* ignore */ }

const check = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';
const wa = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M21 11.5a8.4 8.4 0 0 1-12.4 7.4L3 20.5l1.7-5.4A8.4 8.4 0 1 1 21 11.5z"/></svg>';

function lines(o) {
  return `<div class="ord-lines">${o.lines.map((l) => `
    <div class="line">
      <div class="line-thumb ${l.image && l.image.startsWith('data:image/jpeg') ? 'is-label' : ''}">${l.image ? `<img src="${l.image}" alt="">` : ''}</div>
      <div><div class="line-title">${esc(l.title)}${l.qty > 1 ? ` × ${l.qty}` : ''}</div><div class="line-meta">${esc(l.meta)}</div></div>
      <div class="line-price">${money(l.total)}</div>
    </div>`).join('')}</div>
    <div class="totals" style="margin-top:10px;padding-top:12px;border-top:1px solid var(--hair)">
      <div class="row"><span>Subtotal</span><span>${money(o.subtotal)}</span></div>
      ${(o.shippingLines || [{ label: `${o.shipName || 'Standard'} shipping`, usd: o.shipping }]).map((x) => `<div class="row muted"><span>${esc(x.label)}</span><span>${money(x.usd)}</span></div>`).join('')}
      <div class="row total"><span>Total</span><span>${money(o.total)}</span></div>
    </div>`;
}

function steps(o) {
  const s = [];
  if (o.method === 'crypto') s.push(['Send the message', 'WhatsApp opened with your order written out. If it didn\'t, use the button above.']);
  if (o.method === 'crypto') s.push(['Pay in the chat', 'Our rep replies with payment details. Your order is confirmed once payment arrives.']);
  if (o.method === 'card') s.push(['Confirmation email', `A receipt is on its way to ${esc(o.email || 'your inbox')}.`]);
  if (o.hasLabelRun || o.hasLabelPack) s.push(['Approve your proof', 'We email a print proof of every label. Nothing is printed until you approve it.']);
  const how = o.shipSpeed === 'overnight' ? 'overnight' : `by standard shipping (${o.shipDetail || '2–5 business days'})`;
  const days = o.labelDays || 16;
  // Orders saved before 2026-11-29 have no hasPlain flag: treat them as plain vials.
  const plain = o.hasPlain ?? (o.hasProducts !== false && !o.hasLabelRun);
  const track = [];
  if (plain) track.push(`Vials${o.hasLabelRun || o.hasLabelPack ? ' without custom labels' : ''} ship from our US warehouse ${how}, with tracking within 1–3 days of payment.`);
  if (o.hasLabelRun) track.push(`Labelled vials ship ${how} once the labels are printed and applied — about ${days} days in all.`);
  if (o.hasLabelPack) track.push(`Labels ordered on their own ship once they're printed — about ${days} days in all.`);
  s.push(['Tracking', track.join(' ')]);
  return `<ol class="ord-steps">${s.map(([t, d], i) => `<li><span class="n">${i + 1}</span><span><b>${t}</b>${d}</span></li>`).join('')}</ol>`;
}

if (!order) {
  root.innerHTML = `<div class="ord-head">
    <h1 class="display-m">No recent order here.</h1>
    <p class="lede">Orders show on this page right after checkout. Looking for something?</p>
    <div class="ord-ctas"><a class="btn btn--navy btn--lg" href="/shop/">Shop US stock</a><a class="btn btn--outline btn--lg" href="/studio/">Design a label</a></div>
  </div>`;
} else if (order.method === 'crypto') {
  root.innerHTML = `<div class="ord-head">
      <div class="ord-mark is-wa">${wa}</div>
      <h1 class="display-m">Finish in WhatsApp${order.name ? `, ${esc(order.name)}` : ''}.</h1>
      <p class="lede">Your order is written out in the chat — just press send. Our rep replies with payment details, instantly, 24/7.</p>
      <div class="ord-ctas"><a class="btn btn--navy btn--lg" href="${esc(order.whatsappUrl)}" target="_blank" rel="noopener">${wa} Open WhatsApp</a></div>
    </div>
    <div class="ord-grid"><div class="ord-card"><h2>What happens next</h2>${steps(order)}</div><div class="ord-card"><h2>Your order</h2>${lines(order)}</div></div>`;
} else {
  root.innerHTML = `<div class="ord-head">
      <div class="ord-mark">${check}</div>
      <h1 class="display-m">Thank you${order.name ? `, ${esc(order.name)}` : ''}.</h1>
      <p class="lede">${order.demo
        ? `Your preview order went through. With live payments, your card${order.card?.last4 ? ` ending ${esc(order.card.last4)}` : ''} would be charged at this point.`
        : `Your order is in${order.card?.last4 ? ` and your card ending ${esc(order.card.last4)} has been charged` : ''}.`}</p>
      <div class="ord-id">Order <b>${esc(order.orderId)}</b></div>
      ${order.demo ? '<p class="ord-banner"><strong>Preview order.</strong> This was a simulated payment — nothing was charged and no order was sent.</p>' : ''}
      <div class="ord-ctas"><a class="btn btn--outline" href="/shop/">Keep shopping</a></div>
    </div>
    <div class="ord-grid"><div class="ord-card"><h2>What happens next</h2>${steps(order)}</div><div class="ord-card"><h2>Your order</h2>${lines(order)}</div></div>`;
}
