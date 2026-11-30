import{Y as e,c as t,ct as n,ot as r,t as i}from"./boot-C-Cpd3Oa.js";i();var a=`jordan@northlinesupplies.com`,o=[`Purity by HPLC`,`Identity by mass spec`,`Sterility · endotoxin`,`Full COA (PDF)`],s=`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 6h18v12H3z"/><path d="M3 7l9 6 9-6"/></svg>`,c=r(),l=Object.fromEntries(e().map(e=>[e.id,e.name])),u=document.querySelector(`[data-list]`),d=document.querySelector(`[data-cats]`),f=document.querySelector(`[data-search]`),p=document.querySelector(`[data-count]`),m=document.querySelector(`[data-empty]`),h=document.querySelector(`[data-bar]`),g=`all`,_=``;function v(e){let t=e.variants.map(e=>/^([\d.,]+)\s*(\S.*)$/.exec(String(e.strength).trim()));return t.every(Boolean)&&new Set(t.map(e=>e[2])).size===1?`${t.map(e=>e[1]).join(` · `)} ${t[0][2]}`:e.variants.map(e=>e.strength).join(` · `)}var y=e=>e.variants.map(e=>e.sku).join(` · `),b=new Map(c.map(e=>[e.id,`${n(e)} ${y(e).toLowerCase()}`]));function x(e,n){let r=encodeURIComponent(`COA request: ${e.name}`);return`<details class="coa-item" id="${t(e.id)}" style="animation-delay:${Math.min(n,12)*35}ms">
  <summary>
    <span class="coa-id">
      <span class="coa-name">${t(e.name)}</span>
      <span class="coa-meta">${t(l[e.category]||``)} · ${t(v(e))}</span>
      <span class="coa-skus mono">${t(y(e))}</span>
    </span>
    <span class="coa-tag"><i aria-hidden="true"></i>COA pending</span>
  </summary>
  <div class="coa-panel">
    <div>
      <p class="coa-panel-head">What we publish for this compound</p>
      <ul class="coa-checks">${o.map(e=>`<li><span>${e}</span><b>Pending</b></li>`).join(``)}</ul>
    </div>
    <div class="coa-ask">
      <p>Testing for ${t(e.name)} is in progress. The report appears here the day it clears the lab.</p>
      <a class="btn btn--white" href="mailto:${a}?subject=${r}">${s} Request the report</a>
    </div>
  </div>
</details>`}function S(){let n=Object.fromEntries(e().map(e=>[e.id,c.filter(t=>t.category===e.id).length]));d.innerHTML=[{id:`all`,name:`All`},...e().filter(e=>n[e.id])].map(e=>`<button class="chip" type="button" data-cat="${e.id}" aria-pressed="${e.id===g}">
    ${t(e.name)} <span class="count">${e.id===`all`?c.length:n[e.id]}</span></button>`).join(``)}function C(){let e=_.trim().toLowerCase(),t=c.filter(t=>(g===`all`||t.category===g)&&(!e||b.get(t.id).includes(e)));u.innerHTML=t.map(x).join(``),p.textContent=t.length===1?`1 result`:`${t.length} results`,m.hidden=t.length>0}function w(){let e=decodeURIComponent(location.hash.slice(1));if(!e)return;let t=u.querySelector(`details[id="${CSS.escape(e)}"]`);!t&&c.some(t=>t.id===e)&&(g=`all`,_=``,f.value=``,S(),C(),t=u.querySelector(`details[id="${CSS.escape(e)}"]`)),t&&(t.open=!0,requestAnimationFrame(()=>t.scrollIntoView({block:`start`})))}d.addEventListener(`click`,e=>{let t=e.target.closest(`[data-cat]`);t&&(g=t.dataset.cat,S(),C())}),f.addEventListener(`input`,()=>{_=f.value,C()}),document.querySelector(`[data-clear]`).addEventListener(`click`,()=>{f.value=``,_=``,C(),f.focus()}),new IntersectionObserver(([e])=>h.classList.toggle(`is-stuck`,e.intersectionRatio<1),{threshold:[1],rootMargin:`-69px 0px 0px 0px`}).observe(h),document.querySelector(`[data-coa-count]`).textContent=String(c.length),S(),C(),w(),window.addEventListener(`hashchange`,w);