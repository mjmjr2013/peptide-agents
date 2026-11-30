import{Z as e,r as t,t as n}from"./boot-CF-WDDcI.js";n();var r=document.querySelector(`[data-order]`),i=null;try{i=JSON.parse(sessionStorage.getItem(`nl.lastOrder`)||`null`)}catch{}var a=`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>`,o=`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M21 11.5a8.4 8.4 0 0 1-12.4 7.4L3 20.5l1.7-5.4A8.4 8.4 0 1 1 21 11.5z"/></svg>`;function s(n){return`<div class="ord-lines">${n.lines.map(n=>`
    <div class="line">
      <div class="line-thumb ${n.image&&n.image.startsWith(`data:image/jpeg`)?`is-label`:``}">${n.image?`<img src="${n.image}" alt="">`:``}</div>
      <div><div class="line-title">${t(n.title)}${n.qty>1?` × ${n.qty}`:``}</div><div class="line-meta">${t(n.meta)}</div></div>
      <div class="line-price">${e(n.total)}</div>
    </div>`).join(``)}</div>
    <div class="totals" style="margin-top:10px;padding-top:12px;border-top:1px solid var(--hair)">
      <div class="row"><span>Subtotal</span><span>${e(n.subtotal)}</span></div>
      ${(n.shippingLines||[{label:`${n.shipName||`Standard`} shipping`,usd:n.shipping}]).map(n=>`<div class="row muted"><span>${t(n.label)}</span><span>${e(n.usd)}</span></div>`).join(``)}
      <div class="row total"><span>Total</span><span>${e(n.total)}</span></div>
    </div>`}function c(e){let n=[];e.method===`crypto`&&n.push([`Send the message`,`WhatsApp opened with your order written out. If it didn't, use the button above.`]),e.method===`crypto`&&n.push([`Pay in the chat`,`Our rep replies with payment details. Your order is confirmed once payment arrives.`]),e.method===`card`&&n.push([`Confirmation email`,`A receipt is on its way to ${t(e.email||`your inbox`)}.`]),(e.hasLabelRun||e.hasLabelPack)&&n.push([`Approve your proof`,`We email a print proof of every label. Nothing is printed until you approve it.`]);let r=e.shipSpeed===`overnight`?`overnight`:`by standard shipping (${e.shipDetail||`2–5 business days`})`,i=e.labelDays||16,a=e.hasPlain??(e.hasProducts!==!1&&!e.hasLabelRun),o=[];return a&&o.push(`Vials${e.hasLabelRun||e.hasLabelPack?` without custom labels`:``} ship from our US warehouse ${r}, with tracking within 1–3 days of payment.`),e.hasLabelRun&&o.push(`Labelled vials ship ${r} once the labels are printed and applied — about ${i} days in all.`),e.hasLabelPack&&o.push(`Labels ordered on their own ship once they're printed — about ${i} days in all.`),n.push([`Tracking`,o.join(` `)]),`<ol class="ord-steps">${n.map(([e,t],n)=>`<li><span class="n">${n+1}</span><span><b>${e}</b>${t}</span></li>`).join(``)}</ol>`}r.innerHTML=i?i.method===`crypto`?`<div class="ord-head">
      <div class="ord-mark is-wa">${o}</div>
      <h1 class="display-m">Finish in WhatsApp${i.name?`, ${t(i.name)}`:``}.</h1>
      <p class="lede">Your order is written out in the chat — just press send. Our rep replies with payment details, instantly, 24/7.</p>
      <div class="ord-ctas"><a class="btn btn--navy btn--lg" href="${t(i.whatsappUrl)}" target="_blank" rel="noopener">${o} Open WhatsApp</a></div>
    </div>
    <div class="ord-grid"><div class="ord-card"><h2>What happens next</h2>${c(i)}</div><div class="ord-card"><h2>Your order</h2>${s(i)}</div></div>`:`<div class="ord-head">
      <div class="ord-mark">${a}</div>
      <h1 class="display-m">Thank you${i.name?`, ${t(i.name)}`:``}.</h1>
      <p class="lede">${i.demo?`Your preview order went through. With live payments, your card${i.card?.last4?` ending ${t(i.card.last4)}`:``} would be charged at this point.`:`Your order is in${i.card?.last4?` and your card ending ${t(i.card.last4)} has been charged`:``}.`}</p>
      <div class="ord-id">Order <b>${t(i.orderId)}</b></div>
      ${i.demo?`<p class="ord-banner"><strong>Preview order.</strong> This was a simulated payment — nothing was charged and no order was sent.</p>`:``}
      <div class="ord-ctas"><a class="btn btn--outline" href="/shop/">Keep shopping</a></div>
    </div>
    <div class="ord-grid"><div class="ord-card"><h2>What happens next</h2>${c(i)}</div><div class="ord-card"><h2>Your order</h2>${s(i)}</div></div>`:`<div class="ord-head">
    <h1 class="display-m">No recent order here.</h1>
    <p class="lede">Orders show on this page right after checkout. Looking for something?</p>
    <div class="ord-ctas"><a class="btn btn--navy btn--lg" href="/shop/">Shop US stock</a><a class="btn btn--outline btn--lg" href="/studio/">Design a label</a></div>
  </div>`;