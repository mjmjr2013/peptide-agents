import{$ as e,C as t,F as n,G as r,H as i,J as a,V as o,d as s,et as c,g as l,h as u,i as d,l as f,m as p,n as m,p as h,r as g,u as _,x as v,z as y}from"./boot-8ETs63cq.js";var b=e=>y().find(t=>t.id===e)?.name||``;function x(e,{tag:t}={}){let n=e.variants.map(e=>e.strength).join(` · `),i=e.variants[0],a=h(i.sku),s=a?`<img src="${a}" alt="" loading="lazy">`:`<span class="ph"></span><img data-snap="${i.sku}" alt="" hidden>`;return`<button class="pcard" type="button" data-product="${e.id}" aria-label="${g(e.name)} — view options">
    <div class="pcard-media">${t?`<span class="badge pcard-tag">${g(t)}</span>`:``}<span class="badge pcard-stock" hidden>Restocking</span>${s}</div>
    <div class="pcard-body">
      <span class="pcard-name">${g(e.name)}</span>
      <span class="pcard-desc">${g(e.descriptor)}</span>
      <div class="pcard-foot">
        <span class="pcard-price">from <b>${r(o(e))}</b> / vial<br><span class="pcard-sizes">${g(n)}</span></span>
        <span class="pcard-go" aria-hidden="true">${d.arrow}</span>
      </div>
    </div>
  </button>`}var S=new WeakSet;function C(e){e.querySelectorAll(`[data-product]`).forEach(e=>{let t=a(e.dataset.product),n=e.querySelector(`.pcard-stock`);if(!t||!n)return;let r=t.variants.every(e=>s(e.sku));n.hidden=!r,e.classList.toggle(`is-restocking`,r)})}function w(e=document){S.has(e)?C(e):(S.add(e),_(()=>C(e)))}function T(e=document){let t=[...e.querySelectorAll(`img[data-snap]`)];if(!t.length)return;let n=new IntersectionObserver(e=>{e.forEach(e=>{if(!e.isIntersecting)return;n.unobserve(e.target);let t=e.target.querySelector(`img[data-snap]`);if(!t)return;let r=t.dataset.snap;p(r).then(e=>{let n=t.parentElement?.querySelector(`.ph`);e?t.src=e:(t.src=c(r).label,t.classList.add(`is-label`)),t.hidden=!1,t.removeAttribute(`data-snap`),t.style.opacity=`0`,requestAnimationFrame(()=>{t.style.opacity=`1`,n?.remove()})})})},{rootMargin:`300px 0px`});t.forEach(e=>n.observe(e.parentElement))}var E,D,O,k;async function A(e){if(O)return O;try{let{VialStage:t,VialModel:n,attachRotate:r}=await u(async()=>{let{VialStage:e,VialModel:t,attachRotate:n}=await import(`./stage-C-8YM0aK.js`);return{VialStage:e,VialModel:t,attachRotate:n}},[]),i=new t(e,{maxDpr:2}),a=new n({tone:`light`,floor:`shadow`,cap:`#1a2a4c`});i.root.add(a.group);let o=r(e,a.spin,{auto:.35,start:-.2});i.ticks.add(e=>o.tick(e));let s=new Map;return O={stage:i,model:a,rot:o,async show(e){let t=c(e);a.set({size:t.vialMl>=10?`10ml`:`3ml`,contents:t.form===`liquid`?`liquid`:`powder`}),s.has(e)||s.set(e,await i.loadTexture(t.label)),a.setLabel(s.get(e)),i.resize(),i.frame(a.height,{fill:.64})}},i.onResize=()=>i.frame(a.height,{fill:.64}),i.start(),O}catch{return e.replaceWith(Object.assign(document.createElement(`div`),{className:`sheet-fallback`})),null}}function j(){_(()=>{E?.classList.contains(`is-open`)&&k&&M()}),D=document.createElement(`div`),D.className=`scrim`,E=document.createElement(`div`),E.className=`sheet`,E.setAttribute(`role`,`dialog`),E.setAttribute(`aria-modal`,`true`),E.setAttribute(`aria-labelledby`,`sheet-title`),E.innerHTML=`
    <button class="icon-btn close" type="button" data-close aria-label="Close">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>
    </button>
    <div class="sheet-media"><canvas role="img" aria-label="3D vial preview"></canvas><span class="try-hint small">Drag to turn</span></div>
    <div class="sheet-body" data-body></div>`,document.body.append(D,E),D.addEventListener(`click`,F),E.querySelector(`[data-close]`).addEventListener(`click`,F),document.addEventListener(`keydown`,e=>{e.key===`Escape`&&E.classList.contains(`is-open`)&&F()}),E.addEventListener(`click`,N)}function M(){let{p:t,sku:a,unit:o,qty:l}=k,u=c(a),p=i(a),m=o===`kit`?u.kitPrice:u.vialPrice,h=E.querySelector(`[data-body]`);h.innerHTML=`
    <span class="badge">${g(b(t.category))}</span>
    <h2 id="sheet-title">${g(t.name)}</h2>
    <p class="sheet-desc">${g(t.descriptor)}</p>
    ${t.variants.length>1?`<div class="opt-group"><span class="label">Strength</span><div class="sizes">
      ${t.variants.map(e=>`<button class="size-btn" type="button" data-sku="${e.sku}" aria-pressed="${e.sku===a}">${g(e.strength)}</button>`).join(``)}
    </div></div>`:`<div class="opt-group"><span class="label">Strength</span><div class="sizes"><span class="size-btn" aria-pressed="true">${g(u.strength)}</span></div></div>`}
    <div class="opt-group"><span class="label">Buy</span><div class="units">
      <button class="unit-opt" type="button" data-unit="vial" aria-pressed="${o===`vial`}">
        <span><strong>Single vial</strong><small>${u.vialMl} mL vial</small></span>
        <span class="p">${r(u.vialPrice)}</span>
      </button>
      <button class="unit-opt" type="button" data-unit="kit" aria-pressed="${o===`kit`}">
        <span><strong>Kit · ${n} vials</strong><small>${r(u.kitPrice/n)} per vial</small></span>
        <span class="p">${r(u.kitPrice)}${p>0?`<span class="save">Save ${r(p)}</span>`:``}</span>
      </button>
    </div></div>
    ${f(a)?`<div class="buy-row">
      <div class="stepper stepper--lg" role="group" aria-label="Quantity">
        <button type="button" data-q="-1" aria-label="Decrease">${d.minus}</button>
        <output>${l}</output>
        <button type="button" data-q="1" aria-label="Increase">${d.plus}</button>
      </div>
      <button class="btn btn--navy btn--lg" type="button" data-add>Add to cart — ${r(m*l)}</button>
    </div>`:`<div class="restock-box">
      <strong>${s(a)?`Restocking`:`Checking stock…`}</strong>
      <p>This one goes back on sale here as soon as new stock is released.</p>
      <a class="btn btn--outline btn--sm" target="_blank" rel="noopener" href="${v(`Hi — when will ${t.name} ${u.strength} be back in stock?`)}">Ask about timing on WhatsApp</a>
    </div>`}
    <div class="sheet-meta">
      <div><span>Form</span><b>${u.form===`liquid`?`Liquid`:`Lyophilized powder`} · ${u.vialMl} mL vial</b></div>
      <div><span>Ships</span><b>From US stock · ${r(e(`standard`).usd)} standard (${g(e(`standard`).detail)}) or ${r(e(`overnight`).usd)} overnight</b></div>
      <div><span>Testing</span><b>Third-party, on a rolling basis · <a href="/coa/" style="text-decoration:underline;text-underline-offset:3px">lab results</a></b></div>
    </div>
    <a class="wl-link" href="/studio/?sku=${encodeURIComponent(a)}">
      <span><strong>Put your brand on this vial</strong><small>50¢ a label, applied free — no minimums</small></span>
      ${d.arrow}
    </a>
    <p class="tiny muted" style="margin:18px 0 0">For laboratory research use only. Not for human or veterinary use.</p>`}function N(e){let n=e.target.closest(`[data-sku],[data-unit],[data-q],[data-add]`);if(n){if(n.dataset.sku)k.sku=n.dataset.sku,M(),O?.show(k.sku);else if(n.dataset.unit)k.unit=n.dataset.unit,M();else if(n.dataset.q)k.qty=Math.max(1,Math.min(99,k.qty+Number(n.dataset.q))),M();else if(n.hasAttribute(`data-add`)){if(!f(k.sku)){M();return}let e=c(k.sku);t(k.sku,k.unit,k.qty),F(!0),m(`${e.product.name} ${e.strength}`)}}}async function P(e,t){let n=a(e);if(!n)return;E||j(),k={p:n,sku:t&&n.variants.some(e=>e.sku===t)?t:n.variants[0].sku,unit:`vial`,qty:1},M(),D.classList.add(`is-open`),E.classList.add(`is-open`),l(!0),history.replaceState(null,``,`#p=${n.id}`);let r=E.querySelector(`.sheet-media canvas`);(r?await A(r):O)?.show(k.sku),setTimeout(()=>E.querySelector(`[data-add]`)?.focus({preventScroll:!0}),120)}function F(e){E&&(D.classList.remove(`is-open`),E.classList.remove(`is-open`),l(!1),location.hash.startsWith(`#p=`)&&history.replaceState(null,``,location.pathname+location.search))}function I(){let e=location.hash.match(/^#p=([\w-]+)/);e&&a(e[1])&&P(e[1])}function L(e=document){e.addEventListener(`click`,e=>{let t=e.target.closest(`[data-product]`);t&&P(t.dataset.product)})}export{x as a,I as i,T as n,w as r,L as t};