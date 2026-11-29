// Product "photography": each shop card's vial is rendered once in WebGL with the
// product's real Northline label, then kept as an image (memory + sessionStorage)
// so the grid scrolls as plain <img>s and the cart can reuse the same pictures.
// Two looks: 'light' (contact shadow — the cart, checkout and order pages) and
// 'dark' (dark-tone glass on a cool glow — the shop and home grids, which sit on
// navy like the label studio).
import { variant } from '../lib/catalog.js';

const VERSION = 'v3';
const KEY = (sku, tone) => `nl.snap.${VERSION}.${tone === 'dark' ? 'dark.' : ''}${sku}`;
const memKey = (sku, tone) => `${tone}:${sku}`;
const mem = new Map();
let engine = null;
let chain = Promise.resolve();
let idleTimer = null;
let pending = 0;

// The snapshot renderer is only needed while pictures are being made; let its
// WebGL context go once the queue has been quiet for a few seconds.
function releaseSoon() {
  clearTimeout(idleTimer);
  idleTimer = setTimeout(() => {
    if (pending || !engine) return;
    engine.stage.dispose();
    engine.stage.canvas.remove();
    engine = null;
  }, 4000);
}

export function cachedSnapshot(sku, tone = 'light') {
  const k = memKey(sku, tone);
  if (mem.has(k)) return mem.get(k);
  try {
    const s = sessionStorage.getItem(KEY(sku, tone));
    if (s) { mem.set(k, s); return s; }
  } catch { /* storage blocked */ }
  return null;
}

async function getEngine() {
  if (engine) return engine;
  const { VialStage, VialModel } = await import('./stage.js');
  const W = 560, H = 720;
  const canvas = document.createElement('canvas');
  canvas.setAttribute('aria-hidden', 'true');
  canvas.style.cssText = `position:fixed;left:-10000px;top:0;width:${W}px;height:${H}px;pointer-events:none;`;
  document.body.appendChild(canvas);
  const stage = new VialStage(canvas, { maxDpr: 1, preserve: true, exposure: 1.02 });
  const model = new VialModel({ tone: 'light', floor: 'shadow', cap: '#1a2a4c' });
  stage.root.add(model.group);
  engine = { stage, model };
  return engine;
}

function webglAvailable() {
  try {
    const c = document.createElement('canvas');
    return !!(c.getContext('webgl2') || c.getContext('webgl'));
  } catch { return false; }
}

/** Resolve to an image URL for the SKU's vial (rendered once, then cached). */
export function snapshot(sku, tone = 'light') {
  const hit = cachedSnapshot(sku, tone);
  if (hit) return Promise.resolve(hit);
  const v = variant(sku);
  if (!v) return Promise.resolve(null);
  if (!webglAvailable()) return Promise.resolve(null);
  pending++;
  clearTimeout(idleTimer);
  chain = chain.then(async () => {
    const again = cachedSnapshot(sku, tone);
    if (again) return again;
    const { stage, model } = await getEngine();
    const tex = await stage.loadTexture(v.label);
    model.set({
      size: v.vialMl >= 10 ? '10ml' : '3ml', contents: v.form === 'liquid' ? 'liquid' : 'powder',
      tone, floor: tone === 'dark' ? 'glow' : 'shadow', cap: tone === 'dark' ? '#13284c' : '#1a2a4c',
    });
    model.setLabel(tex);
    model.spin.rotation.y = -0.16;
    stage.resize();
    stage.frame(model.height, { fill: 0.8, centerY: model.height * 0.5 });
    stage.render();
    let url;
    try { url = stage.canvas.toDataURL('image/webp', 0.9); } catch { url = null; }
    if (url && !url.startsWith('data:image/webp')) url = stage.canvas.toDataURL('image/png');
    tex.dispose();
    if (url) {
      mem.set(memKey(sku, tone), url);
      try { sessionStorage.setItem(KEY(sku, tone), url); } catch { /* quota — memory cache still works */ }
    }
    return url;
  }).catch(() => null).finally(() => { pending--; releaseSoon(); });
  return chain;
}
