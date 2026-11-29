import { boot } from '../lib/boot.js';
import '../../styles/controls.css';
import '../../styles/home.css';
import '../../styles/product.css';
import { gsap, ScrollTrigger, reduceMotion } from '../lib/motion.js';
import { products, LABEL_RATES, labelRate, labelsOnlyRate, labelTierIndex, money, cents } from '../lib/catalog.js';
import { productCard, hydrateSnapshots, bindProductClicks, markStock, drawLabelFans } from '../lib/products-ui.js';
import { idbSet } from '../lib/idb.js';
import { esc } from '../lib/ui.js';
import {
  drawLabel, labelCanvas, sampleDesigns, SAMPLE_LOGOS, PALETTES, mixPalette, defaultDesign,
  fontsReady, loadLogo, paletteFromLogo,
} from '../vial/label.js';

boot();

const $ = (s, r = document) => r.querySelector(s);
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const lerp = (a, b, t) => a + (b - a) * t;
const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const easeOut = (t) => 1 - Math.pow(1 - t, 3);
const TAU = Math.PI * 2;
const isMobile = () => window.innerWidth < 900;

// ═══ Hero + story ════════════════════════════════════════════════════════════
async function initStage() {
  const section = $('#stage');
  const sticky = section.querySelector('.stage-sticky');
  const canvas = section.querySelector('.stage-canvas');
  const chips = [...section.querySelectorAll('.float-chip')];
  const logoCard = section.querySelector('.logo-card');
  const dots = [...section.querySelectorAll('[data-dot]')];
  const progressEl = section.querySelector('.story-progress');

  // story steps light up as they pass the middle of the screen
  section.querySelectorAll('.story-step').forEach((step) => {
    ScrollTrigger.create({ trigger: step, start: 'top 62%', end: 'bottom 38%', toggleClass: 'is-active' });
  });

  let mod, stage;
  try {
    mod = await import('../vial/stage.js');
    stage = new mod.VialStage(canvas, { maxDpr: isMobile() ? 1.5 : 1.75 });
  } catch (err) {
    document.documentElement.classList.add('no-webgl');
    return;
  }
  const { VialModel } = mod;
  await fontsReady();

  // ── textures ──
  const northline = await stage.loadTexture('/img/label-northline.jpg');
  const samples = sampleDesigns();
  const sampleTex = samples.map((d) => {
    const c = labelCanvas(1408);
    drawLabel(c.getContext('2d'), d);
    return stage.texture(c);
  });
  const heroSet = [northline, ...sampleTex];

  const storyCanvas = labelCanvas(isMobile() ? 1024 : 1408);
  const storyCtx = storyCanvas.getContext('2d');
  const storyTex = stage.texture(storyCanvas);
  const storyLogo = SAMPLE_LOGOS.meridian(PALETTES[0].primary);
  const storyDesign = defaultDesign({ ...PALETTES[0], brand: 'Meridian Clinic', product: 'BPC-157', strength: '10 mg', left: 'qr', qrUrl: 'https://meridian.example', logo: storyLogo });
  const storyPalettes = [PALETTES[0], PALETTES[1], PALETTES[4]];
  let lastDraw = '';
  const drawStory = (logo, text, pal) => {
    const key = `${logo.toFixed(3)}|${text.toFixed(3)}|${pal.toFixed(3)}`;
    if (key === lastDraw) return;
    lastDraw = key;
    const seg = pal * (storyPalettes.length - 1);
    const i = Math.min(storyPalettes.length - 2, Math.floor(seg));
    const colours = mixPalette(storyPalettes[i], storyPalettes[i + 1], seg - i);
    drawLabel(storyCtx, { ...storyDesign, ...colours, logo: storyLogo }, { logo, text });
    storyTex.needsUpdate = true;
  };
  drawStory(0, 0, 0);

  // the logo card shows the same mark the label is about to receive
  const lc = logoCard.querySelector('canvas');
  lc.getContext('2d').drawImage(storyLogo, 30, 30, 140, 140);

  // ── models ──
  const hero = new VialModel({ tone: 'dark', floor: 'glow', cap: '#13284c', label: northline });
  stage.root.add(hero.group);
  const kit = [];
  for (let i = 0; i < 9; i++) {
    const m = new VialModel({ tone: 'dark', floor: 'none', cap: '#13284c', label: storyTex });
    m.group.visible = false;
    stage.root.add(m.group);
    kit.push(m);
  }
  // formation: a kit of ten in two rows of five — the hero vial stays front and
  // centre, the back row sits half a step over so it shows between the front vials
  const SP = 2.25;
  const slots = [
    [-2 * SP, 0], [-SP, 0], [SP, 0], [2 * SP, 0],
    [-1.5 * SP, -2.7], [-0.5 * SP, -2.7], [0.5 * SP, -2.7], [1.5 * SP, -2.7], [2.5 * SP, -2.7],
  ];

  // ── layout in world units for the current viewport ──
  const L = {};
  const layout = () => {
    const H = hero.height;
    const fill = isMobile() ? 0.38 : 0.56;
    const centerY = H * 0.5;
    const d = stage.frame(H, { fill: isMobile() ? fill : fill, centerY });
    const vh = 2 * d * Math.tan((stage.camera.fov * Math.PI) / 360);
    const vw = vh * stage.camera.aspect;
    if (isMobile()) {
      Object.assign(L, { heroX: 0, heroY: vh * 0.21, storyX: 0, storyY: vh * 0.25, kitX: 0, kitY: vh * 0.3, kitScale: 0.3 });
    } else {
      Object.assign(L, { heroX: vw * 0.22, heroY: -0.1, storyX: vw * 0.2, storyY: -0.15, kitX: vw * 0.19, kitY: 0.25, kitScale: 0.4 });
    }
    const pct = 50 + (L.heroX / vw) * 100;
    sticky.style.setProperty('--vial-x', `${pct}%`);
    // half the vial's on-screen width, so the floating chips sit just clear of it
    sticky.style.setProperty('--vial-half', `${(1 / vw) * sticky.clientWidth}px`);
  };
  stage.onResize = layout;
  layout();

  // ── scroll progress (read each frame, eased so it glides) ──
  const st = ScrollTrigger.create({ trigger: section, start: 'top top', end: 'bottom bottom' });
  let p = 0;

  // hero label carousel: a quick full turn hides each swap behind the vial
  let t = 0, base = 0, swap = null, nextSwap = 3.4, heroIdx = 0, set = 'hero';
  const startSwap = (to) => { swap = { k: 0, to, done: false }; };

  // mouse parallax for the floating chips
  const mouse = { x: 0, y: 0, sx: 0, sy: 0 };
  window.addEventListener('pointermove', (e) => {
    mouse.x = e.clientX / window.innerWidth - 0.5;
    mouse.y = e.clientY / window.innerHeight - 0.5;
  }, { passive: true });

  stage.ticks.add((dt) => {
    t += dt;
    const target = st.progress;
    p = reduceMotion ? target : p + (target - p) * Math.min(1, dt * 7);
    const k = (a, b) => clamp((p - a) / (b - a));

    // which label set should be showing
    const want = p < 0.15 ? 'hero' : 'story';
    if (!swap && want !== set) startSwap(want);
    if (!swap && set === 'hero' && !reduceMotion && t > nextSwap) startSwap('hero');
    let spin = 0;
    if (swap) {
      swap.k = Math.min(1, swap.k + dt / (reduceMotion ? 0.01 : 1.15));
      spin = ease(swap.k) * TAU;
      if (!swap.done && swap.k >= 0.5) {
        swap.done = true;
        if (swap.to === 'hero') {
          if (set === 'hero') heroIdx = (heroIdx + 1) % heroSet.length;
          hero.setLabel(heroSet[heroIdx]);
        } else hero.setLabel(storyTex);
        set = swap.to;
      }
      if (swap.k >= 1) { base += TAU; spin = 0; swap = null; nextSwap = t + 3.4; }
    }

    // story label: logo lands, text sets, colours shift
    const logoIn = easeOut(k(0.31, 0.41));
    const textIn = easeOut(k(0.36, 0.46));
    drawStory(logoIn, textIn, k(0.48, 0.7));

    // rotation: gentle sway in the hero, scripted turns in the story
    let rot;
    if (p < 0.15) rot = reduceMotion ? 0 : Math.sin(t * 0.55) * 0.3;
    else if (p < 0.45) rot = 0;
    else if (p < 0.74) rot = Math.sin(k(0.47, 0.72) * TAU) * 0.75;
    else rot = 0.18;
    const want2 = base + spin + rot;
    hero.spin.rotation.y += (want2 - hero.spin.rotation.y) * Math.min(1, dt * (swap ? 30 : 5));

    // position + kit formation
    const toStory = ease(k(0.06, 0.3));
    const kitP = ease(k(0.74, 0.93));
    const s = lerp(lerp(1, 1.06, toStory), L.kitScale, kitP);
    stage.root.scale.setScalar(s);
    stage.root.position.set(
      lerp(lerp(L.heroX, L.storyX, toStory), L.kitX, kitP),
      lerp(lerp(L.heroY, L.storyY, toStory), L.kitY, kitP),
      0,
    );
    hero.group.position.set(0, 0, 0);
    kit.forEach((m, i) => {
      const local = easeOut(clamp((k(0.74, 0.93) - i * 0.045) / 0.6));
      m.group.visible = local > 0.001;
      if (!m.group.visible) return;
      const [x, z] = slots[i];
      m.group.position.set(x * local, lerp(-1.4, 0, local), z * local);
      m.group.scale.setScalar(Math.max(0.001, local));
      m.spin.rotation.y = hero.spin.rotation.y + 0.15 * (i - 4);
    });

    // DOM bits
    const chipOut = 1 - k(0.04, 0.13);
    mouse.sx += (mouse.x - mouse.sx) * Math.min(1, dt * 4);
    mouse.sy += (mouse.y - mouse.sy) * Math.min(1, dt * 4);
    chips.forEach((c, i) => {
      const depth = [18, -26, 22][i];
      c.style.opacity = chipOut;
      c.style.visibility = chipOut < 0.01 ? 'hidden' : 'visible';
      c.style.transform = `translate3d(${mouse.sx * depth}px, ${mouse.sy * depth + Math.sin(t * 0.9 + i * 2) * 6 - (1 - chipOut) * 30}px, 0)`;
    });
    const cardIn = k(0.17, 0.24) * (1 - k(0.37, 0.41));
    const travel = ease(k(0.27, 0.39));
    logoCard.style.opacity = cardIn;
    logoCard.style.visibility = cardIn < 0.01 ? 'hidden' : 'visible';
    logoCard.style.transform = isMobile()
      ? `translate3d(${travel * 30}vw, ${travel * 12}vh, 0) scale(${1 - travel * 0.55})`
      : `translate3d(${travel * 24}vw, ${-travel * 4}vh, 0) scale(${1 - travel * 0.6}) rotate(${(1 - travel) * -4}deg)`;

    progressEl.classList.toggle('is-on', p > 0.2 && p < 0.995);
    const active = p < 0.52 ? 0 : p < 0.82 ? 1 : 2;
    dots.forEach((d, i) => d.classList.toggle('is-active', i === active));
  });
  stage.start();
}

// ═══ Label price calculator ══════════════════════════════════════════════════
function initCalc() {
  const range = $('[data-calc-range]');
  const tiersEl = $('[data-tiers]');
  if (!range || !tiersEl) return;
  tiersEl.innerHTML = LABEL_RATES.tiers.map((tier) => `
    <div class="tier">
      <span class="range-lbl">${tier.min <= 1 ? `Up to ${tier.max.toLocaleString()}` : tier.max ? `${tier.min.toLocaleString()}–${tier.max.toLocaleString()}` : `${tier.min.toLocaleString()}+`} labels</span>
      <span class="rate">${cents(tier.rate)}</span>
      <small>per label</small>
    </div>`).join('');
  const qtyEl = $('[data-calc-qty]');
  const sumEl = $('[data-calc-sum]');
  const looseEl = $('[data-calc-loose]');
  const tierEls = [...tiersEl.children];
  const update = () => {
    const n = Number(range.value);
    const rate = labelRate(n);
    qtyEl.textContent = n.toLocaleString();
    sumEl.textContent = `${n.toLocaleString()} labels × ${cents(rate)} = ${money(n * rate)}`;
    if (looseEl) looseEl.textContent = `Labels on their own: ${cents(labelsOnlyRate(n))} each, shipped to you.`;
    const idx = labelTierIndex(n);
    tierEls.forEach((el, i) => el.classList.toggle('is-active', i === idx));
    range.style.setProperty('--fill', `${((n - range.min) / (range.max - range.min)) * 100}%`);
  };
  range.addEventListener('input', update);
  update();
}

// ═══ Try it ══════════════════════════════════════════════════════════════════
function initTry() {
  const section = $('#try');
  const drop = section.querySelector('[data-drop]');
  const input = section.querySelector('[data-file]');
  const brandInput = section.querySelector('#try-brand');
  const swatchesEl = section.querySelector('[data-swatches]');
  const flat = section.querySelector('.try-label');
  const canvas3d = section.querySelector('.try-canvas');
  const title = section.querySelector('[data-drop-title]');

  const design = defaultDesign({ brand: brandInput.value, product: 'BPC-157', strength: '10 mg' });
  let logoPalette = null;
  let paletteId = PALETTES[0].id;
  const label = labelCanvas(1408);
  const lctx = label.getContext('2d');
  let tex = null;

  flat.width = 704; flat.height = 400;
  const fctx = flat.getContext('2d');

  const redraw = () => {
    drawLabel(lctx, design);
    fctx.clearRect(0, 0, flat.width, flat.height);
    fctx.drawImage(label, 0, 0, flat.width, flat.height);
    if (tex) tex.needsUpdate = true;
  };

  const persist = () => {
    const { logo, ...rest } = design;
    try { localStorage.setItem('nl.studio.draft', JSON.stringify({ ...rest, paletteId, hasLogo: !!logo, from: 'home' })); } catch { /* ignore */ }
  };

  const renderSwatches = () => {
    const list = [...(logoPalette ? [{ id: 'logo', name: 'From your logo', ...logoPalette }] : []), ...PALETTES];
    swatchesEl.innerHTML = list.map((pl) => `<button class="swatch" type="button" data-pal="${pl.id}" ${pl.id === 'logo' ? 'data-logo' : ''}
      style="background:${pl.primary}" aria-label="${esc(pl.name)}" aria-pressed="${pl.id === paletteId}" title="${esc(pl.name)}"></button>`).join('');
  };
  swatchesEl.addEventListener('click', (e) => {
    const b = e.target.closest('[data-pal]');
    if (!b) return;
    paletteId = b.dataset.pal;
    const pl = paletteId === 'logo' ? logoPalette : PALETTES.find((x) => x.id === paletteId);
    Object.assign(design, { primary: pl.primary, accent: pl.accent, bg: pl.bg, ink: pl.ink });
    renderSwatches(); redraw(); persist();
  });

  brandInput.addEventListener('input', () => { design.brand = brandInput.value.trim(); redraw(); persist(); });

  const useFile = async (file) => {
    if (!file || !file.type.startsWith('image/')) { title.textContent = 'Please choose an image file'; return; }
    title.textContent = 'Reading your logo…';
    try {
      const { canvas } = await loadLogo(file);
      const src = await new Promise((res) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = () => res(null); r.readAsDataURL(file); });
      if (src) idbSet('nl.studio.logoSrc', src);
      design.logo = canvas;
      logoPalette = paletteFromLogo(canvas);
      paletteId = 'logo';
      Object.assign(design, logoPalette);
      renderSwatches(); redraw();
      drop.classList.add('has-file');
      title.textContent = `${file.name.length > 28 ? `${file.name.slice(0, 25)}…` : file.name} — looking good`;
      await idbSet('nl.studio.logo', canvas.toDataURL('image/png'));
      persist();
    } catch (err) {
      title.textContent = err.message || 'That file could not be read';
    }
  };
  input.addEventListener('change', () => useFile(input.files[0]));
  ['dragenter', 'dragover'].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add('is-over'); }));
  ['dragleave', 'drop'].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove('is-over'); }));
  drop.addEventListener('drop', (e) => useFile(e.dataTransfer.files[0]));

  renderSwatches();
  fontsReady().then(redraw);

  // 3D only when the section is about to be seen
  const io = new IntersectionObserver(async ([e]) => {
    if (!e.isIntersecting) return;
    io.disconnect();
    try {
      const { VialStage, VialModel, attachRotate } = await import('../vial/stage.js');
      const stage = new VialStage(canvas3d, { maxDpr: isMobile() ? 1.5 : 2 });
      tex = stage.texture(label);
      const model = new VialModel({ tone: 'light', floor: 'shadow', cap: '#1a2a4c', label: tex });
      stage.root.add(model.group);
      const rot = attachRotate(canvas3d, model.spin, { auto: 0.4, start: -0.15 });
      stage.ticks.add((dt) => rot.tick(dt));
      stage.onResize = () => stage.frame(model.height, { fill: 0.72 });
      stage.resize();
      stage.start();
      if (import.meta.env.DEV) window.__tryStage = { stage, model };
    } catch {
      canvas3d.parentElement.style.display = 'none';
    }
  }, { rootMargin: '400px 0px' });
  io.observe(section);
}

// ═══ Shop teaser ═════════════════════════════════════════════════════════════
function initTeaser() {
  const grid = $('[data-teaser]');
  if (!grid) return;
  const featured = products().filter((p) => p.featured).slice(0, 8);
  grid.innerHTML = featured.map((p) => productCard(p)).join('');
  grid.setAttribute('data-stagger', '');
  [...grid.children].forEach((c) => c.classList.add('reveal'));
  hydrateSnapshots(grid);
  markStock(grid);
  drawLabelFans();
  bindProductClicks(grid);
}

// ═══ Parallax ════════════════════════════════════════════════════════════════
function initParallax() {
  if (reduceMotion) return;
  document.querySelectorAll('[data-parallax]').forEach((img) => {
    gsap.fromTo(img, { yPercent: -9 }, { yPercent: 0, ease: 'none', scrollTrigger: { trigger: img.parentElement, start: 'top bottom', end: 'bottom top', scrub: true } });
  });
}

initTeaser();
initCalc();
initTry();
initParallax();
initStage();
