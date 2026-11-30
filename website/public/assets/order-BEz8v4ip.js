import{s as e,t,tt as n}from"./boot-BgbgvSGs.js";t();var r=document.querySelector(`[data-order]`),i=null;try{i=JSON.parse(sessionStorage.getItem(`nl.lastOrder`)||`null`)}catch{}var a=`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>`,o=`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M21 11.5a8.4 8.4 0 0 1-12.4 7.4L3 20.5l1.7-5.4A8.4 8.4 0 1 1 21 11.5z"/></svg>`;function s(t){return`<div class="ord-lines">${t.lines.map(t=>`
    <div class="line">
      <div class="line-thumb ${t.image&&t.image.startsWith(`data:image/jpeg`)?`is-label`:``}">${t.image?`<img src="${t.image}" alt="">`:``}</div>
      <div><div class="line-title">${e(t.title)}${t.qty>1?` × ${t.qty}`:``}</div><div class="line-meta">${e(t.meta)}</div></div>
      <div class="line-price">${n(t.total)}</div>
    </div>`).join(``)}</div>
    <div class="totals" style="margin-top:10px;padding-top:12px;border-top:1px solid var(--hair-dark)">
      <div class="row"><span>Subtotal</span><span>${n(t.subtotal)}</span></div>
      ${(t.shippingLines||[{label:`${t.shipName||`Standard`} shipping`,usd:t.shipping}]).map(t=>`<div class="row muted"><span>${e(t.label)}</span><span>${t.usd?n(t.usd):`Free`}</span></div>`).join(``)}
      <div class="row total"><span>Total</span><span>${n(t.total)}</span></div>
    </div>`}function c(t){let n=[];t.method===`crypto`&&n.push([`Send the message`,`WhatsApp opened with your order written out. If it didn't, use the button above.`]),t.method===`crypto`&&n.push([`Pay in the chat`,`Our rep replies with payment details. Your order is confirmed once payment arrives.`]),t.method===`card`&&n.push([`Confirmation email`,`A receipt is on its way to ${e(t.email||`your inbox`)}.`]),(t.hasLabelRun||t.hasLabelPack)&&n.push([`Approve your proof`,`We email a print proof of every label. Nothing is printed until you approve it.`]);let r=t.shipSpeed===`overnight`?`overnight`:`by standard shipping (${t.shipDetail||`2–5 business days`})`,i=t.labelDays||16,a=[];return t.hasProducts!==!1&&a.push(`Your peptides ship from our US warehouse ${r}, with tracking within 1–3 days of payment.`),(t.hasLabelRun||t.hasLabelPack)&&a.push(`Your custom labels are printed to order and ship separately — about ${i} days.`),n.push([`Tracking`,a.join(` `)]),`<ol class="ord-steps">${n.map(([e,t],n)=>`<li><span class="n">${n+1}</span><span><b>${e}</b>${t}</span></li>`).join(``)}</ol>`}r.innerHTML=i?i.method===`crypto`?`<div class="ord-head">
      <div class="ord-mark is-wa">${o}</div>
      <h1 class="display-m">Finish in WhatsApp${i.name?`, ${e(i.name)}`:``}.</h1>
      <p class="lede">Your order is written out in the chat — just press send. Our rep replies with payment details, instantly, 24/7.</p>
      <div class="ord-ctas"><a class="btn btn--navy btn--lg" href="${e(i.whatsappUrl)}" target="_blank" rel="noopener">${o} Open WhatsApp</a></div>
    </div>
    <div class="ord-grid"><div class="ord-card"><h2>What happens next</h2>${c(i)}</div><div class="ord-card"><h2>Your order</h2>${s(i)}</div></div>`:`<div class="ord-head">
      <div class="ord-mark">${a}</div>
      <h1 class="display-m">Thank you${i.name?`, ${e(i.name)}`:``}.</h1>
      <p class="lede">${i.demo?`Your preview order went through. With live payments, your card${i.card?.last4?` ending ${e(i.card.last4)}`:``} would be charged at this point.`:`Your order is in${i.card?.last4?` and your card ending ${e(i.card.last4)} has been charged`:``}.`}</p>
      <div class="ord-id">Order <b>${e(i.orderId)}</b></div>
      ${i.demo?`<p class="ord-banner"><strong>Preview order.</strong> This was a simulated payment — nothing was charged and no order was sent.</p>`:``}
      <div class="ord-ctas"><a class="btn btn--outline" href="/shop/">Keep shopping</a></div>
    </div>
    <div class="ord-grid"><div class="ord-card"><h2>What happens next</h2>${c(i)}</div><div class="ord-card"><h2>Your order</h2>${s(i)}</div></div>`:`<div class="ord-head">
    <h1 class="display-m">No recent order here.</h1>
    <p class="lede">Orders show on this page right after checkout. Looking for something?</p>
    <div class="ord-ctas"><a class="btn btn--navy btn--lg" href="/shop/">Shop US stock</a><a class="btn btn--outline btn--lg" href="/studio/">Design a label</a></div>
  </div>`;