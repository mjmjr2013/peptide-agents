import{$ as e,G as t,I as n,K as r,U as i,X as a,at as o,d as s,g as c,h as l,i as u,it as d,l as f,m as p,n as m,p as h,r as g,u as _,w as v,x as y}from"./boot-CvBk5SJD.js";var b=e=>i().find(t=>t.id===e)?.name||``;function x(e,{tag:n}={}){let r=e.variants.map(e=>e.strength).join(` · `),i=e.variants[0],o=h(i.sku,`dark`),s=o?`<img src="${o}" alt="" loading="lazy">`:`<span class="ph"></span><img data-snap="${i.sku}" alt="" hidden>`;return`<button class="pcard" type="button" data-product="${e.id}" aria-label="${g(e.name)} — view options">
    <div class="pcard-media">${n?`<span class="badge pcard-tag">${g(n)}</span>`:``}<span class="badge pcard-stock" hidden>Restocking</span>${s}</div>
    <div class="pcard-body">
      <span class="pcard-name">${g(e.name)}</span>
      <span class="pcard-desc">${g(e.descriptor)}</span>
      <div class="pcard-foot">
        <span class="pcard-price">from <b>${a(t(e))}</b> / vial<br><span class="pcard-sizes">${g(r)}</span></span>
        <span class="pcard-go" aria-hidden="true">${u.arrow}</span>
      </div>
    </div>
  </button>`}var S=new WeakSet;function C(t){t.querySelectorAll(`[data-product]`).forEach(t=>{let n=e(t.dataset.product),r=t.querySelector(`.pcard-stock`);if(!n||!r)return;let i=n.variants.every(e=>s(e.sku));r.hidden=!i,t.classList.toggle(`is-restocking`,i)})}function w(e=document){S.has(e)?C(e):(S.add(e),_(()=>C(e)))}function T(e=document){let t=[...e.querySelectorAll(`img[data-snap]`)];if(!t.length)return;let n=new IntersectionObserver(e=>{e.forEach(e=>{if(!e.isIntersecting)return;n.unobserve(e.target);let t=e.target.querySelector(`img[data-snap]`);if(!t)return;let r=t.dataset.snap;p(r,`dark`).then(e=>{let n=t.parentElement?.querySelector(`.ph`);e?t.src=e:(t.src=o(r).label,t.classList.add(`is-label`)),t.hidden=!1,t.removeAttribute(`data-snap`),t.style.opacity=`0`,requestAnimationFrame(()=>{t.style.opacity=`1`,n?.remove()})})})},{rootMargin:`300px 0px`});t.forEach(e=>n.observe(e.parentElement))}function E(e=document){let t=[...e.querySelectorAll(`[data-label-fan]`)];if(!t.length)return;let n=new IntersectionObserver(async e=>{let t=e.filter(e=>e.isIntersecting).map(e=>e.target);if(!t.length)return;t.forEach(e=>n.unobserve(e));let{drawLabel:r,sampleDesigns:i,fontsReady:a}=await l(async()=>{let{drawLabel:e,sampleDesigns:t,fontsReady:n}=await import(`./label-7oBOMCUR.js`).then(e=>e.c);return{drawLabel:e,sampleDesigns:t,fontsReady:n}},[]);await a();let o=i();t.forEach(e=>e.querySelectorAll(`canvas`).forEach((e,t)=>{r(e.getContext(`2d`),o[t%o.length])}))},{rootMargin:`400px 0px`});t.forEach(e=>n.observe(e))}var D,O,k,A;async function j(e){if(k)return k;try{let{VialStage:t,VialModel:n,attachRotate:r}=await l(async()=>{let{VialStage:e,VialModel:t,attachRotate:n}=await import(`./stage-C-8YM0aK.js`);return{VialStage:e,VialModel:t,attachRotate:n}},[]),i=new t(e,{maxDpr:2}),a=new n({tone:`light`,floor:`shadow`,cap:`#1a2a4c`});i.root.add(a.group);let s=r(e,a.spin,{auto:.35,start:-.2});i.ticks.add(e=>s.tick(e));let c=new Map;return k={stage:i,model:a,rot:s,async show(e){let t=o(e);a.set({size:t.vialMl>=10?`10ml`:`3ml`,contents:t.form===`liquid`?`liquid`:`powder`}),c.has(e)||c.set(e,await i.loadTexture(t.label)),a.setLabel(c.get(e)),i.resize(),i.frame(a.height,{fill:.64})}},i.onResize=()=>i.frame(a.height,{fill:.64}),i.start(),k}catch{return e.replaceWith(Object.assign(document.createElement(`div`),{className:`sheet-fallback`})),null}}function M(){_(()=>{D?.classList.contains(`is-open`)&&A&&N()}),O=document.createElement(`div`),O.className=`scrim`,D=document.createElement(`div`),D.className=`sheet`,D.setAttribute(`role`,`dialog`),D.setAttribute(`aria-modal`,`true`),D.setAttribute(`aria-labelledby`,`sheet-title`),D.innerHTML=`
    <button class="icon-btn close" type="button" data-close aria-label="Close">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>
    </button>
    <div class="sheet-media"><canvas role="img" aria-label="3D vial preview"></canvas><span class="try-hint small">Drag to turn</span></div>
    <div class="sheet-body" data-body></div>`,document.body.append(O,D),O.addEventListener(`click`,I),D.querySelector(`[data-close]`).addEventListener(`click`,I),document.addEventListener(`keydown`,e=>{e.key===`Escape`&&D.classList.contains(`is-open`)&&I()}),D.addEventListener(`click`,P)}function N(){let{p:e,sku:t,unit:i,qty:c}=A,l=o(t),p=r(t),m=i===`kit`?l.kitPrice:l.vialPrice,h=D.querySelector(`[data-body]`);h.innerHTML=`
    <span class="badge">${g(b(e.category))}</span>
    <h2 id="sheet-title">${g(e.name)}</h2>
    <p class="sheet-desc">${g(e.descriptor)}</p>
    ${e.variants.length>1?`<div class="opt-group"><span class="label">Strength</span><div class="sizes">
      ${e.variants.map(e=>`<button class="size-btn" type="button" data-sku="${e.sku}" aria-pressed="${e.sku===t}">${g(e.strength)}</button>`).join(``)}
    </div></div>`:`<div class="opt-group"><span class="label">Strength</span><div class="sizes"><span class="size-btn" aria-pressed="true">${g(l.strength)}</span></div></div>`}
    <div class="opt-group"><span class="label">Buy</span><div class="units">
      <button class="unit-opt" type="button" data-unit="vial" aria-pressed="${i===`vial`}">
        <span><strong>Single vial</strong><small>${l.vialMl} mL vial</small></span>
        <span class="p">${a(l.vialPrice)}</span>
      </button>
      <button class="unit-opt" type="button" data-unit="kit" aria-pressed="${i===`kit`}">
        <span><strong>Kit · ${n} vials</strong><small>${a(l.kitPrice/n)} per vial</small></span>
        <span class="p">${a(l.kitPrice)}${p>0?`<span class="save">Save ${a(p)}</span>`:``}</span>
      </button>
    </div></div>
    ${f(t)?`<div class="buy-row">
      <div class="stepper stepper--lg" role="group" aria-label="Quantity">
        <button type="button" data-q="-1" aria-label="Decrease">${u.minus}</button>
        <output>${c}</output>
        <button type="button" data-q="1" aria-label="Increase">${u.plus}</button>
      </div>
      <button class="btn btn--navy btn--lg" type="button" data-add>Add to cart — ${a(m*c)}</button>
    </div>`:`<div class="restock-box">
      <strong>${s(t)?`Restocking`:`Checking stock…`}</strong>
      <p>This one goes back on sale here as soon as new stock is released.</p>
      <a class="btn btn--outline btn--sm" target="_blank" rel="noopener" href="${y(`Hi — when will ${e.name} ${l.strength} be back in stock?`)}">Ask about timing on WhatsApp</a>
    </div>`}
    <div class="sheet-meta">
      <div><span>Form</span><b>${l.form===`liquid`?`Liquid`:`Lyophilized powder`} · ${l.vialMl} mL vial</b></div>
      <div><span>Ships</span><b>From US stock · ${a(d(`standard`).usd)} standard (${g(d(`standard`).detail)}) or ${a(d(`overnight`).usd)} overnight</b></div>
      <div><span>Testing</span><b>Third-party, on a rolling basis · <a href="/coa/" style="text-decoration:underline;text-underline-offset:3px">lab results</a></b></div>
    </div>
    <a class="wl-link" href="/studio/?sku=${encodeURIComponent(t)}">
      <span><strong>Put your brand on this vial</strong><small>50¢ a label, applied free — no minimums</small></span>
      ${u.arrow}
    </a>
    <p class="tiny muted" style="margin:18px 0 0">For laboratory research use only. Not for human or veterinary use.</p>`}function P(e){let t=e.target.closest(`[data-sku],[data-unit],[data-q],[data-add]`);if(t){if(t.dataset.sku)A.sku=t.dataset.sku,N(),k?.show(A.sku);else if(t.dataset.unit)A.unit=t.dataset.unit,N();else if(t.dataset.q)A.qty=Math.max(1,Math.min(99,A.qty+Number(t.dataset.q))),N();else if(t.hasAttribute(`data-add`)){if(!f(A.sku)){N();return}let e=o(A.sku);v(A.sku,A.unit,A.qty),I(!0),m(`${e.product.name} ${e.strength}`)}}}async function F(t,n){let r=e(t);if(!r)return;D||M(),A={p:r,sku:n&&r.variants.some(e=>e.sku===n)?n:r.variants[0].sku,unit:`vial`,qty:1},N(),O.classList.add(`is-open`),D.classList.add(`is-open`),c(!0),history.replaceState(null,``,`#p=${r.id}`);let i=D.querySelector(`.sheet-media canvas`);(i?await j(i):k)?.show(A.sku),setTimeout(()=>D.querySelector(`[data-add]`)?.focus({preventScroll:!0}),120)}function I(e){D&&(O.classList.remove(`is-open`),D.classList.remove(`is-open`),c(!1),location.hash.startsWith(`#p=`)&&history.replaceState(null,``,location.pathname+location.search))}function L(){let t=location.hash.match(/^#p=([\w-]+)/);t&&e(t[1])&&F(t[1])}function R(e=document){e.addEventListener(`click`,e=>{let t=e.target.closest(`[data-product]`);t&&F(t.dataset.product)})}export{L as a,w as i,E as n,x as o,T as r,R as t};