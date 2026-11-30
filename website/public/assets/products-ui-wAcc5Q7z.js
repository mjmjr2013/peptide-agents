import{I as e,K as t,W as n,Z as r,at as i,d as a,et as o,g as s,h as c,i as l,it as u,l as d,m as f,n as p,p as m,q as h,r as g,u as _,w as v,x as y}from"./boot-CF-WDDcI.js";var b=e=>n().find(t=>t.id===e)?.name||``;function x(e,{tag:n}={}){let i=e.variants.map(e=>e.strength).join(` · `),a=e.variants[0],o=m(a.sku,`dark`),s=o?`<img src="${o}" alt="" loading="lazy">`:`<span class="ph"></span><img data-snap="${a.sku}" alt="" hidden>`;return`<button class="pcard" type="button" data-product="${e.id}" aria-label="${g(e.name)} — view options">
    <div class="pcard-media">${n?`<span class="badge pcard-tag">${g(n)}</span>`:``}<span class="badge pcard-stock" hidden>Restocking</span>${s}</div>
    <div class="pcard-body">
      <span class="pcard-name">${g(e.name)}</span>
      <span class="pcard-desc">${g(e.descriptor)}</span>
      <div class="pcard-foot">
        <span class="pcard-price">from <b>${r(t(e))}</b> / vial<br><span class="pcard-sizes">${g(i)}</span></span>
        <span class="pcard-go" aria-hidden="true">${l.arrow}</span>
      </div>
    </div>
  </button>`}var S=new WeakSet;function C(e){e.querySelectorAll(`[data-product]`).forEach(e=>{let t=o(e.dataset.product),n=e.querySelector(`.pcard-stock`);if(!t||!n)return;let r=t.variants.every(e=>a(e.sku));n.hidden=!r,e.classList.toggle(`is-restocking`,r)})}function w(e=document){S.has(e)?C(e):(S.add(e),_(()=>C(e)))}function T(e=document){let t=[...e.querySelectorAll(`img[data-snap]`)];if(!t.length)return;let n=new IntersectionObserver(e=>{e.forEach(e=>{if(!e.isIntersecting)return;n.unobserve(e.target);let t=e.target.querySelector(`img[data-snap]`);if(!t)return;let r=t.dataset.snap;f(r,`dark`).then(e=>{let n=t.parentElement?.querySelector(`.ph`);e?t.src=e:(t.src=i(r).label,t.classList.add(`is-label`)),t.hidden=!1,t.removeAttribute(`data-snap`),t.style.opacity=`0`,requestAnimationFrame(()=>{t.style.opacity=`1`,n?.remove()})})})},{rootMargin:`300px 0px`});t.forEach(e=>n.observe(e.parentElement))}function E(e=document){let t=[...e.querySelectorAll(`[data-label-fan]`)];if(!t.length)return;let n=new IntersectionObserver(async e=>{let t=e.filter(e=>e.isIntersecting).map(e=>e.target);if(!t.length)return;t.forEach(e=>n.unobserve(e));let{drawLabel:r,sampleDesigns:i,fontsReady:a}=await c(async()=>{let{drawLabel:e,sampleDesigns:t,fontsReady:n}=await import(`./label-7oBOMCUR.js`).then(e=>e.c);return{drawLabel:e,sampleDesigns:t,fontsReady:n}},[]);await a();let o=i();t.forEach(e=>e.querySelectorAll(`canvas`).forEach((e,t)=>{r(e.getContext(`2d`),o[t%o.length])}))},{rootMargin:`400px 0px`});t.forEach(e=>n.observe(e))}var D,O,k,A;async function j(e){if(k)return k;try{let{VialStage:t,VialModel:n,attachRotate:r}=await c(async()=>{let{VialStage:e,VialModel:t,attachRotate:n}=await import(`./stage-C-8YM0aK.js`);return{VialStage:e,VialModel:t,attachRotate:n}},[]),a=new t(e,{maxDpr:2}),o=new n({tone:`light`,floor:`shadow`,cap:`#1a2a4c`});a.root.add(o.group);let s=r(e,o.spin,{auto:.35,start:-.2});a.ticks.add(e=>s.tick(e));let l=new Map;return k={stage:a,model:o,rot:s,async show(e){let t=i(e);o.set({size:t.vialMl>=10?`10ml`:`3ml`,contents:t.form===`liquid`?`liquid`:`powder`}),l.has(e)||l.set(e,await a.loadTexture(t.label)),o.setLabel(l.get(e)),a.resize(),a.frame(o.height,{fill:.64})}},a.onResize=()=>a.frame(o.height,{fill:.64}),a.start(),k}catch{return e.replaceWith(Object.assign(document.createElement(`div`),{className:`sheet-fallback`})),null}}function M(){_(()=>{D?.classList.contains(`is-open`)&&A&&N()}),O=document.createElement(`div`),O.className=`scrim`,D=document.createElement(`div`),D.className=`sheet`,D.setAttribute(`role`,`dialog`),D.setAttribute(`aria-modal`,`true`),D.setAttribute(`aria-labelledby`,`sheet-title`),D.innerHTML=`
    <button class="icon-btn close" type="button" data-close aria-label="Close">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>
    </button>
    <div class="sheet-media"><canvas role="img" aria-label="3D vial preview"></canvas><span class="try-hint small">Drag to turn</span></div>
    <div class="sheet-body" data-body></div>`,document.body.append(O,D),O.addEventListener(`click`,I),D.querySelector(`[data-close]`).addEventListener(`click`,I),document.addEventListener(`keydown`,e=>{e.key===`Escape`&&D.classList.contains(`is-open`)&&I()}),D.addEventListener(`click`,P)}function N(){let{p:t,sku:n,unit:o,qty:s}=A,c=i(n),f=h(n),p=o===`kit`?c.kitPrice:c.vialPrice,m=D.querySelector(`[data-body]`);m.innerHTML=`
    <span class="badge">${g(b(t.category))}</span>
    <h2 id="sheet-title">${g(t.name)}</h2>
    <p class="sheet-desc">${g(t.descriptor)}</p>
    ${t.variants.length>1?`<div class="opt-group"><span class="label">Strength</span><div class="sizes">
      ${t.variants.map(e=>`<button class="size-btn" type="button" data-sku="${e.sku}" aria-pressed="${e.sku===n}">${g(e.strength)}</button>`).join(``)}
    </div></div>`:`<div class="opt-group"><span class="label">Strength</span><div class="sizes"><span class="size-btn" aria-pressed="true">${g(c.strength)}</span></div></div>`}
    <div class="opt-group"><span class="label">Buy</span><div class="units">
      <button class="unit-opt" type="button" data-unit="vial" aria-pressed="${o===`vial`}">
        <span><strong>Single vial</strong><small>${c.vialMl} mL vial</small></span>
        <span class="p">${r(c.vialPrice)}</span>
      </button>
      <button class="unit-opt" type="button" data-unit="kit" aria-pressed="${o===`kit`}">
        <span><strong>Kit · ${e} vials</strong><small>${r(c.kitPrice/e)} per vial</small></span>
        <span class="p">${r(c.kitPrice)}${f>0?`<span class="save">Save ${r(f)}</span>`:``}</span>
      </button>
    </div></div>
    ${d(n)?`<div class="buy-row">
      <div class="stepper stepper--lg" role="group" aria-label="Quantity">
        <button type="button" data-q="-1" aria-label="Decrease">${l.minus}</button>
        <output>${s}</output>
        <button type="button" data-q="1" aria-label="Increase">${l.plus}</button>
      </div>
      <button class="btn btn--navy btn--lg" type="button" data-add>Add to cart — ${r(p*s)}</button>
    </div>`:`<div class="restock-box">
      <strong>${a(n)?`Restocking`:`Checking stock…`}</strong>
      <p>This one goes back on sale here as soon as new stock is released.</p>
      <a class="btn btn--outline btn--sm" target="_blank" rel="noopener" href="${y(`Hi — when will ${t.name} ${c.strength} be back in stock?`)}">Ask about timing on WhatsApp</a>
    </div>`}
    <div class="sheet-meta">
      <div><span>Form</span><b>${c.form===`liquid`?`Liquid`:`Lyophilized powder`} · ${c.vialMl} mL vial</b></div>
      <div><span>Ships</span><b>From US stock · ${r(u(`standard`).usd)} standard (${g(u(`standard`).detail)}) or ${r(u(`overnight`).usd)} overnight</b></div>
      <div><span>Testing</span><b>Third-party, on a rolling basis · <a href="/coa/" style="text-decoration:underline;text-underline-offset:3px">lab results</a></b></div>
    </div>
    <a class="wl-link" href="/studio/?sku=${encodeURIComponent(n)}">
      <span><strong>Put your brand on this vial</strong><small>50¢ a label, applied free — no minimums</small></span>
      ${l.arrow}
    </a>
    <p class="tiny muted" style="margin:18px 0 0">For laboratory research use only. Not for human or veterinary use.</p>`}function P(e){let t=e.target.closest(`[data-sku],[data-unit],[data-q],[data-add]`);if(t){if(t.dataset.sku)A.sku=t.dataset.sku,N(),k?.show(A.sku);else if(t.dataset.unit)A.unit=t.dataset.unit,N();else if(t.dataset.q)A.qty=Math.max(1,Math.min(99,A.qty+Number(t.dataset.q))),N();else if(t.hasAttribute(`data-add`)){if(!d(A.sku)){N();return}let e=i(A.sku);v(A.sku,A.unit,A.qty),I(!0),p(`${e.product.name} ${e.strength}`)}}}async function F(e,t){let n=o(e);if(!n)return;D||M(),A={p:n,sku:t&&n.variants.some(e=>e.sku===t)?t:n.variants[0].sku,unit:`vial`,qty:1},N(),O.classList.add(`is-open`),D.classList.add(`is-open`),s(!0),history.replaceState(null,``,`#p=${n.id}`);let r=D.querySelector(`.sheet-media canvas`);(r?await j(r):k)?.show(A.sku),setTimeout(()=>D.querySelector(`[data-add]`)?.focus({preventScroll:!0}),120)}function I(e){D&&(O.classList.remove(`is-open`),D.classList.remove(`is-open`),s(!1),location.hash.startsWith(`#p=`)&&history.replaceState(null,``,location.pathname+location.search))}function L(){let e=location.hash.match(/^#p=([\w-]+)/);e&&o(e[1])&&F(e[1])}function R(e=document){e.addEventListener(`click`,e=>{let t=e.target.closest(`[data-product]`);t&&F(t.dataset.product)})}export{L as a,w as i,E as n,x as o,T as r,R as t};