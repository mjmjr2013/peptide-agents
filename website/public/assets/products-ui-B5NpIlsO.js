import{B as e,J as t,O as n,T as r,X as i,Z as a,_ as o,b as s,c,ct as l,h as u,it as d,lt as f,m as p,o as m,p as h,s as g,tt as _,v,y}from"./boot-BgbgvSGs.js";var b=e=>t().find(t=>t.id===e)?.name||``;function x(e,{tag:t}={}){let n=e.variants.map(e=>e.strength).join(` · `),r=e.variants[0],a=o(r.sku,`dark`),s=a?`<img src="${a}" alt="" loading="lazy">`:`<span class="ph"></span><img data-snap="${r.sku}" alt="" hidden>`;return`<button class="pcard" type="button" data-product="${e.id}" aria-label="${g(e.name)} — view options">
    <div class="pcard-media">${t?`<span class="badge pcard-tag">${g(t)}</span>`:``}<span class="badge pcard-stock" hidden>Restocking</span>${s}</div>
    <div class="pcard-body">
      <span class="pcard-name">${g(e.name)}</span>
      <span class="pcard-desc">${g(e.descriptor)}</span>
      <div class="pcard-foot">
        <span class="pcard-price">from <b>${_(i(e))}</b> / vial<br><span class="pcard-sizes">${g(n)}</span></span>
        <span class="pcard-go" aria-hidden="true">${c.arrow}</span>
      </div>
    </div>
  </button>`}var S=new WeakSet;function C(e){e.querySelectorAll(`[data-product]`).forEach(e=>{let t=d(e.dataset.product),n=e.querySelector(`.pcard-stock`);if(!t||!n)return;let r=t.variants.every(e=>u(e.sku));n.hidden=!r,e.classList.toggle(`is-restocking`,r)})}function w(e=document){S.has(e)?C(e):(S.add(e),p(()=>C(e)))}function T(e=document){let t=[...e.querySelectorAll(`img[data-snap]`)];if(!t.length)return;let n=new IntersectionObserver(e=>{e.forEach(e=>{if(!e.isIntersecting)return;n.unobserve(e.target);let t=e.target.querySelector(`img[data-snap]`);if(!t)return;let r=t.dataset.snap;v(r,`dark`).then(e=>{let n=t.parentElement?.querySelector(`.ph`);e?t.src=e:(t.src=f(r).label,t.classList.add(`is-label`)),t.hidden=!1,t.removeAttribute(`data-snap`),t.style.opacity=`0`,requestAnimationFrame(()=>{t.style.opacity=`1`,n?.remove()})})})},{rootMargin:`300px 0px`});t.forEach(e=>n.observe(e.parentElement))}function E(e=document){let t=[...e.querySelectorAll(`[data-label-fan]`)];if(!t.length)return;let n=new IntersectionObserver(async e=>{let t=e.filter(e=>e.isIntersecting).map(e=>e.target);if(!t.length)return;t.forEach(e=>n.unobserve(e));let{drawLabel:r,sampleDesigns:i,fontsReady:a}=await y(async()=>{let{drawLabel:e,sampleDesigns:t,fontsReady:n}=await import(`./label-7oBOMCUR.js`).then(e=>e.c);return{drawLabel:e,sampleDesigns:t,fontsReady:n}},[]);await a();let o=i();t.forEach(e=>e.querySelectorAll(`canvas`).forEach((e,t)=>{r(e.getContext(`2d`),o[t%o.length])}))},{rootMargin:`400px 0px`});t.forEach(e=>n.observe(e))}var D,O,k,A;async function j(e){if(k)return k;try{let{VialStage:t,VialModel:n,attachRotate:r}=await y(async()=>{let{VialStage:e,VialModel:t,attachRotate:n}=await import(`./stage-C-8YM0aK.js`);return{VialStage:e,VialModel:t,attachRotate:n}},[]),i=new t(e,{maxDpr:2}),a=new n({tone:`light`,floor:`shadow`,cap:`#1a2a4c`});i.root.add(a.group);let o=r(e,a.spin,{auto:.35,start:-.2});i.ticks.add(e=>o.tick(e));let s=new Map;return k={stage:i,model:a,rot:o,async show(e){let t=f(e);a.set({size:t.vialMl>=10?`10ml`:`3ml`,contents:t.form===`liquid`?`liquid`:`powder`}),s.has(e)||s.set(e,await i.loadTexture(t.label)),a.setLabel(s.get(e)),i.resize(),i.frame(a.height,{fill:.64})}},i.onResize=()=>i.frame(a.height,{fill:.64}),i.start(),k}catch{return e.replaceWith(Object.assign(document.createElement(`div`),{className:`sheet-fallback`})),null}}function M(){p(()=>{D?.classList.contains(`is-open`)&&A&&N()}),O=document.createElement(`div`),O.className=`scrim`,D=document.createElement(`div`),D.className=`sheet`,D.setAttribute(`role`,`dialog`),D.setAttribute(`aria-modal`,`true`),D.setAttribute(`aria-labelledby`,`sheet-title`),D.innerHTML=`
    <button class="icon-btn close" type="button" data-close aria-label="Close">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>
    </button>
    <div class="sheet-media"><canvas role="img" aria-label="3D vial preview"></canvas><span class="try-hint small">Drag to turn</span></div>
    <div class="sheet-body" data-body></div>`,document.body.append(O,D),O.addEventListener(`click`,I),D.querySelector(`[data-close]`).addEventListener(`click`,I),document.addEventListener(`keydown`,e=>{e.key===`Escape`&&D.classList.contains(`is-open`)&&I()}),D.addEventListener(`click`,P)}function N(){let{p:t,sku:n,unit:i,qty:o}=A,s=f(n),d=a(n),p=i===`kit`?s.kitPrice:s.vialPrice,m=D.querySelector(`[data-body]`);m.innerHTML=`
    <span class="badge">${g(b(t.category))}</span>
    <h2 id="sheet-title">${g(t.name)}</h2>
    <p class="sheet-desc">${g(t.descriptor)}</p>
    ${t.variants.length>1?`<div class="opt-group"><span class="label">Strength</span><div class="sizes">
      ${t.variants.map(e=>`<button class="size-btn" type="button" data-sku="${e.sku}" aria-pressed="${e.sku===n}">${g(e.strength)}</button>`).join(``)}
    </div></div>`:`<div class="opt-group"><span class="label">Strength</span><div class="sizes"><span class="size-btn" aria-pressed="true">${g(s.strength)}</span></div></div>`}
    <div class="opt-group"><span class="label">Buy</span><div class="units">
      <button class="unit-opt" type="button" data-unit="vial" aria-pressed="${i===`vial`}">
        <span><strong>Single vial</strong><small>${s.vialMl} mL vial</small></span>
        <span class="p">${_(s.vialPrice)}</span>
      </button>
      <button class="unit-opt" type="button" data-unit="kit" aria-pressed="${i===`kit`}">
        <span><strong>Kit · ${e} vials</strong><small>${_(s.kitPrice/e)} per vial</small></span>
        <span class="p">${_(s.kitPrice)}${d>0?`<span class="save">Save ${_(d)}</span>`:``}</span>
      </button>
    </div></div>
    ${h(n)?`<div class="buy-row">
      <div class="stepper stepper--lg" role="group" aria-label="Quantity">
        <button type="button" data-q="-1" aria-label="Decrease">${c.minus}</button>
        <output>${o}</output>
        <button type="button" data-q="1" aria-label="Increase">${c.plus}</button>
      </div>
      <button class="btn btn--navy btn--lg" type="button" data-add>Add to cart — ${_(p*o)}</button>
    </div>`:`<div class="restock-box">
      <strong>${u(n)?`Restocking`:`Checking stock…`}</strong>
      <p>This one goes back on sale here as soon as new stock is released.</p>
      <a class="btn btn--outline btn--sm" target="_blank" rel="noopener" href="${r(`Hi — when will ${t.name} ${s.strength} be back in stock?`)}">Ask about timing on WhatsApp</a>
    </div>`}
    <div class="sheet-meta">
      <div><span>Form</span><b>${s.form===`liquid`?`Liquid`:`Lyophilized powder`} · ${s.vialMl} mL vial</b></div>
      <div><span>Ships</span><b>From US stock · ${_(l(`standard`).usd)} standard (${g(l(`standard`).detail)}) or ${_(l(`overnight`).usd)} overnight</b></div>
      <div><span>Testing</span><b>Third-party, on a rolling basis · <a href="/coa/" style="text-decoration:underline;text-underline-offset:3px">lab results</a></b></div>
    </div>
    <a class="wl-link" href="/studio/?sku=${encodeURIComponent(n)}">
      <span><strong>Put your brand on this vial</strong><small>50¢ a label, no minimums — shipped free with your order</small></span>
      ${c.arrow}
    </a>
    <p class="tiny muted" style="margin:18px 0 0">For laboratory research use only. Not for human or veterinary use.</p>`}function P(e){let t=e.target.closest(`[data-sku],[data-unit],[data-q],[data-add]`);if(t){if(t.dataset.sku)A.sku=t.dataset.sku,N(),k?.show(A.sku);else if(t.dataset.unit)A.unit=t.dataset.unit,N();else if(t.dataset.q)A.qty=Math.max(1,Math.min(99,A.qty+Number(t.dataset.q))),N();else if(t.hasAttribute(`data-add`)){if(!h(A.sku)){N();return}let e=f(A.sku);n(A.sku,A.unit,A.qty),I(!0),m(`${e.product.name} ${e.strength}`)}}}async function F(e,t){let n=d(e);if(!n)return;D||M(),A={p:n,sku:t&&n.variants.some(e=>e.sku===t)?t:n.variants[0].sku,unit:`vial`,qty:1},N(),O.classList.add(`is-open`),D.classList.add(`is-open`),s(!0),history.replaceState(null,``,`#p=${n.id}`);let r=D.querySelector(`.sheet-media canvas`);(r?await j(r):k)?.show(A.sku),setTimeout(()=>D.querySelector(`[data-add]`)?.focus({preventScroll:!0}),120)}function I(e){D&&(O.classList.remove(`is-open`),D.classList.remove(`is-open`),s(!1),location.hash.startsWith(`#p=`)&&history.replaceState(null,``,location.pathname+location.search))}function L(){let e=location.hash.match(/^#p=([\w-]+)/);e&&d(e[1])&&F(e[1])}function R(e=document){e.addEventListener(`click`,e=>{let t=e.target.closest(`[data-product]`);t&&F(t.dataset.product)})}export{L as a,w as i,E as n,x as o,T as r,R as t};