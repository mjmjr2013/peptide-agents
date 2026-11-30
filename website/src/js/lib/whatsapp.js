// WhatsApp hand-off — the existing crypto ordering flow with Lily. The website
// pre-fills the message with the cart so the buyer does not have to type it.
import { SITE } from './config.js';
import { money, cents, displayName, KIT_VIALS } from './catalog.js';

export function waLink(text = "Hi — I'd like to ask about a compound.") {
  return `https://wa.me/${SITE.whatsapp}?text=${encodeURIComponent(text)}`;
}

/** "standard, 2–5 business days" / "overnight" — Lily reads the speed from this. */
const shipLabel = (o) => (o.id === 'standard' ? `standard, ${o.detail}` : o.name.toLowerCase());

/** "$15 (standard, 2–5 business days) + $50 (labels on their own, about 16 days)". */
function shippingText(snap) {
  return snap.shippingLines.map((x) => {
    if (x.id !== 'labels') return `${money(x.usd)} (${shipLabel(snap.ship)})`;
    return x.usd ? `${money(x.usd)} (labels, shipped separately, no overnight, about ${snap.labelDays} days)`
      : `labels shipped separately (free, about ${snap.labelDays} days)`;
  }).join(' + ');
}

export function orderMessage(snap, contact = {}) {
  const rows = [];
  for (const l of snap.lines) {
    if (l.type === 'product') {
      const unit = l.unit === 'kit' ? `kit of ${KIT_VIALS}` : 'single vial';
      rows.push(`• ${displayName(l.sku)} — ${unit} × ${l.qty} — ${money(l.price.total)}`);
    } else if (l.type === 'label-pack') {
      rows.push(`• Labels only "${l.brand}" — ${money(l.price.total)} (${l.price.labels} labels at ${cents(l.price.rate)} each, printed and shipped to me — not applied)`);
      for (const d of l.labels) rows.push(`    – ${[d.name, d.strength].filter(Boolean).join(' ')} × ${d.qty} labels (${d.vialMl} mL vial)`);
    } else {
      rows.push(`• Peptides + custom labels "${l.brand}" — ${money(l.price.total)} (${l.price.labels} labels at ${cents(snap.labelRate)} each = ${money(l.price.labelFee)}, labels shipped separately)`);
      for (const d of l.designs) rows.push(`    – ${displayName(d.sku)} × ${d.kits} kit${d.kits > 1 ? 's' : ''} (${d.kits * KIT_VIALS} vials + ${d.kits * KIT_VIALS} labels)`);
    }
  }
  const fromStock = snap.hasProducts || snap.hasLabelRun;
  const lines = [
    fromStock ? "Hi! I'd like to order from the US warehouse and pay with crypto:"
      : "Hi! I'd like to order custom labels on their own and pay with crypto:",
    '',
    ...rows,
    '',
    `Subtotal ${money(snap.subtotal)} · Shipping ${shippingText(snap)} · Total ${money(snap.total)}`,
  ];
  if (snap.hasLabelRun || snap.hasLabelPack) lines.push('', "I designed my label on the website — I'll send my logo here.");
  const who = [contact.name, contact.email].filter(Boolean).join(' · ');
  if (who) lines.push('', who);
  return lines.join('\n');
}
