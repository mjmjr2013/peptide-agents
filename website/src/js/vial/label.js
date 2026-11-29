// Label artwork, drawn on a 2D canvas. The same drawing feeds the 3D vial, the
// flat preview and the print file attached to an order, so what a clinic sees is
// what the factory gets. Proportions follow Northline's own sticker (660×375,
// 1.76:1), which is what the factory already prints.
import qrcode from 'qrcode-generator';

export const LABEL_RATIO = 1.76;
export const FOOTER_TEXT = 'FOR RESEARCH USE ONLY · NOT FOR HUMAN CONSUMPTION';

export const TEMPLATES = [
  { id: 'clinical', name: 'Clinical', note: 'White label, colour band' },
  { id: 'bold', name: 'Bold', note: 'Full colour, knockout logo' },
  { id: 'minimal', name: 'Minimal', note: 'Quiet, lots of white' },
];

export const FONTS = {
  sans: { name: 'Modern', family: '"Inter Tight Variable", "Inter Tight", system-ui, sans-serif', weight: 700, spaced: 600 },
  serif: { name: 'Classic', family: '"Instrument Serif", Georgia, serif', weight: 400, spaced: 400 },
  mono: { name: 'Technical', family: '"JetBrains Mono Variable", ui-monospace, monospace', weight: 700, spaced: 600 },
};

export const PALETTES = [
  { id: 'harbor', name: 'Harbor', primary: '#0f5e63', accent: '#6cc3b5', bg: '#ffffff', ink: '#0b1f24' },
  { id: 'navy', name: 'Navy & gold', primary: '#10254a', accent: '#c8a45c', bg: '#ffffff', ink: '#0d1526' },
  { id: 'graphite', name: 'Graphite', primary: '#16181d', accent: '#ff7a1a', bg: '#ffffff', ink: '#111317' },
  { id: 'sage', name: 'Sage', primary: '#4a6b57', accent: '#c9a86a', bg: '#fbfaf6', ink: '#1d2a22' },
  { id: 'crimson', name: 'Crimson', primary: '#9d1c32', accent: '#f0b3a8', bg: '#ffffff', ink: '#1f0d12' },
  { id: 'violet', name: 'Violet', primary: '#4b2a8a', accent: '#b59cf2', bg: '#ffffff', ink: '#160f2a' },
];

export function defaultDesign(overrides = {}) {
  return {
    template: 'clinical',
    font: 'sans',
    brand: 'Your Clinic',
    tagline: '',
    logo: null,          // canvas or image, already trimmed
    logoScale: 1,
    knockout: true,      // Bold template: draw the logo in white
    ...PALETTES[0],
    product: 'BPC-157',
    strength: '10 mg',
    left: 'lot',         // 'lot' | 'qr' | 'none'
    right: 'reconstitution', // 'reconstitution' | 'notes' | 'none'
    qrUrl: '',
    ...overrides,
  };
}

// ── helpers ──────────────────────────────────────────────────────────────────
function rr(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

function font(f, size, weight) {
  return `${weight ?? f.weight} ${Math.round(size)}px ${f.family}`;
}

/** Draw `text` with manual tracking (canvas letterSpacing is not everywhere yet). */
function spaced(ctx, text, x, y, tracking, align = 'center') {
  const chars = [...text];
  const widths = chars.map((c) => ctx.measureText(c).width);
  const total = widths.reduce((a, b) => a + b, 0) + tracking * Math.max(0, chars.length - 1);
  let cx = align === 'center' ? x - total / 2 : align === 'right' ? x - total : x;
  const prev = ctx.textAlign;
  ctx.textAlign = 'left';
  chars.forEach((c, i) => { ctx.fillText(c, cx, y); cx += widths[i] + tracking; });
  ctx.textAlign = prev;
  return total;
}

function spacedWidth(ctx, text, tracking) {
  const chars = [...text];
  return chars.reduce((a, c) => a + ctx.measureText(c).width, 0) + tracking * Math.max(0, chars.length - 1);
}

/** Largest size ≤ `size` at which `text` fits `maxW`. */
function fit(ctx, text, f, size, maxW, weight, tracking = 0) {
  let s = size;
  for (let i = 0; i < 40; i++) {
    ctx.font = font(f, s, weight);
    const w = tracking ? spacedWidth(ctx, text, tracking * s) : ctx.measureText(text).width;
    if (w <= maxW || s < 8) break;
    s *= 0.94;
  }
  ctx.font = font(f, s, weight);
  return s;
}

function drawContained(ctx, img, cx, cy, maxW, maxH, alpha = 1) {
  if (!img) return;
  const iw = img.width || img.naturalWidth, ih = img.height || img.naturalHeight;
  if (!iw || !ih) return;
  const s = Math.min(maxW / iw, maxH / ih);
  const w = iw * s, h = ih * s;
  ctx.save();
  ctx.globalAlpha *= alpha;
  ctx.drawImage(img, cx - w / 2, cy - h / 2, w, h);
  ctx.restore();
}

const tintCache = new WeakMap();
/** The logo as a single-colour silhouette (for knockout on colour). */
export function tinted(img, color) {
  let byColor = tintCache.get(img);
  if (!byColor) { byColor = new Map(); tintCache.set(img, byColor); }
  if (byColor.has(color)) return byColor.get(color);
  const c = document.createElement('canvas');
  c.width = img.width || img.naturalWidth;
  c.height = img.height || img.naturalHeight;
  const x = c.getContext('2d');
  x.drawImage(img, 0, 0);
  x.globalCompositeOperation = 'source-in';
  x.fillStyle = color;
  x.fillRect(0, 0, c.width, c.height);
  byColor.set(color, c);
  return c;
}

function qrMatrix(text) {
  const qr = qrcode(0, 'M');
  qr.addData(text);
  qr.make();
  const n = qr.getModuleCount();
  return { n, dark: (r, c) => qr.isDark(r, c) };
}

function drawQR(ctx, text, x, y, size, color, bg) {
  try {
    const { n, dark } = qrMatrix(text || 'https://northlinesupplies.com/coa');
    const quiet = 2;
    const cell = size / (n + quiet * 2);
    ctx.fillStyle = bg;
    ctx.fillRect(x, y, size, size);
    ctx.fillStyle = color;
    for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) {
      if (dark(r, c)) ctx.fillRect(x + (c + quiet) * cell, y + (r + quiet) * cell, cell + 0.6, cell + 0.6);
    }
  } catch { /* text too long for a QR: leave the box empty */ }
}

function mix(hex, other, t) {
  const a = parseInt(hex.slice(1), 16), b = parseInt(other.slice(1), 16);
  const ch = (v, s) => (v >> s) & 255;
  const m = (s) => Math.round(ch(a, s) + (ch(b, s) - ch(a, s)) * t);
  return `#${((1 << 24) | (m(16) << 16) | (m(8) << 8) | m(0)).toString(16).slice(1)}`;
}

/** Interpolate two palettes (for scroll-driven colour morphs). */
export function mixPalette(a, b, t) {
  return { primary: mix(a.primary, b.primary, t), accent: mix(a.accent, b.accent, t), bg: mix(a.bg, b.bg, t), ink: mix(a.ink, b.ink, t) };
}

// ── side panels (clinical template) ──────────────────────────────────────────
function leftPanel(ctx, d, W, H, f) {
  const cx = W * 0.135, top = H * 0.12;
  ctx.fillStyle = d.ink;
  if (d.left === 'qr') {
    ctx.font = font(f, H * 0.045, f.spaced);
    ctx.textBaseline = 'alphabetic';
    ctx.fillStyle = d.ink;
    spaced(ctx, 'SCAN', cx, top + H * 0.03, H * 0.008);
    const s = Math.min(W * 0.15, H * 0.44);
    drawQR(ctx, d.qrUrl, cx - s / 2, top + H * 0.07, s, d.ink, d.bg);
    ctx.strokeStyle = d.primary;
    ctx.lineWidth = H * 0.006;
    rr(ctx, cx - s / 2 - H * 0.012, top + H * 0.058, s + H * 0.024, s + H * 0.024, H * 0.02);
    ctx.stroke();
  } else if (d.left === 'lot') {
    const rows = ['LOT', 'DATE', 'EXP'];
    ctx.textBaseline = 'alphabetic';
    rows.forEach((r, i) => {
      const y = top + H * (0.12 + i * 0.19);
      ctx.fillStyle = d.ink;
      ctx.globalAlpha = 0.7;
      ctx.font = font(f, H * 0.044, f.spaced);
      spaced(ctx, r, W * 0.055, y, H * 0.006, 'left');
      ctx.globalAlpha = 0.35;
      ctx.fillRect(W * 0.055, y + H * 0.07, W * 0.16, H * 0.005);
      ctx.globalAlpha = 1;
    });
  }
}

function rightPanel(ctx, d, W, H, f) {
  const x0 = W * 0.79, top = H * 0.12;
  ctx.textBaseline = 'alphabetic';
  if (d.right === 'reconstitution') {
    ctx.fillStyle = d.ink;
    ctx.font = font(f, H * 0.04, f.spaced);
    ctx.globalAlpha = 0.75;
    spaced(ctx, 'RECONSTITUTE', W * 0.895, top + H * 0.03, H * 0.004);
    ctx.globalAlpha = 1;
    ['1 mL', '2 mL', '3 mL'].forEach((t, i) => {
      const y = top + H * (0.1 + i * 0.165);
      const b = H * 0.085;
      ctx.strokeStyle = d.ink;
      ctx.lineWidth = H * 0.006;
      rr(ctx, x0 + W * 0.02, y, b, b, H * 0.012);
      ctx.stroke();
      ctx.fillStyle = d.ink;
      ctx.font = font(f, H * 0.06, 500);
      ctx.fillText(t, x0 + W * 0.02 + b + W * 0.02, y + b * 0.78);
    });
  } else if (d.right === 'notes') {
    ctx.fillStyle = d.ink;
    ctx.globalAlpha = 0.7;
    ctx.font = font(f, H * 0.044, f.spaced);
    spaced(ctx, 'NOTES', x0 + W * 0.02, top + H * 0.03, H * 0.006, 'left');
    ctx.globalAlpha = 0.3;
    for (let i = 0; i < 4; i++) ctx.fillRect(x0 + W * 0.02, top + H * (0.15 + i * 0.13), W * 0.15, H * 0.005);
    ctx.globalAlpha = 1;
  }
}

// ── templates ────────────────────────────────────────────────────────────────
function clinical(ctx, d, W, H, f, a) {
  const pad = H * 0.035;
  ctx.fillStyle = d.bg;
  rr(ctx, 0, 0, W, H, H * 0.05);
  ctx.fill();
  // frame
  ctx.strokeStyle = d.primary;
  ctx.lineWidth = H * 0.008;
  rr(ctx, pad, pad, W - pad * 2, H - pad * 2, H * 0.04);
  ctx.stroke();
  // footer band
  const bandY = H * 0.8;
  ctx.save();
  rr(ctx, pad, pad, W - pad * 2, H - pad * 2, H * 0.04);
  ctx.clip();
  ctx.fillStyle = d.primary;
  ctx.fillRect(0, bandY, W, H);
  ctx.restore();
  ctx.fillStyle = d.bg;
  ctx.textBaseline = 'middle';
  const fs = fit(ctx, FOOTER_TEXT, f, H * 0.05, W * 0.84, f.spaced, 0.12);
  spaced(ctx, FOOTER_TEXT, W / 2, bandY + (H - pad - bandY) / 2 + H * 0.004, fs * 0.12);
  // dividers
  ctx.fillStyle = d.accent;
  ctx.fillRect(W * 0.255, H * 0.11, H * 0.007, H * 0.6);
  ctx.fillRect(W * 0.745, H * 0.11, H * 0.007, H * 0.6);
  leftPanel(ctx, d, W, H, f);
  rightPanel(ctx, d, W, H, f);
  // centre
  const cx = W / 2;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'alphabetic';
  const hasLogo = !!d.logo;
  if (hasLogo) {
    const s = 0.62 + 0.38 * a.logo;
    drawContained(ctx, d.logo, cx, H * 0.215, W * 0.3 * d.logoScale * s, H * 0.22 * d.logoScale * s, a.logo);
  }
  ctx.globalAlpha = a.text;
  ctx.fillStyle = d.ink;
  const brand = (d.brand || '').toUpperCase();
  if (brand) {
    const size = fit(ctx, brand, f, hasLogo ? H * 0.052 : H * 0.085, W * 0.44, f.spaced, 0.16);
    ctx.globalAlpha = a.text * (hasLogo ? 0.78 : 1);
    spaced(ctx, brand, cx, hasLogo ? H * 0.405 : H * 0.27, size * 0.16);
    ctx.globalAlpha = a.text;
  }
  ctx.fillStyle = d.primary;
  fit(ctx, d.product || '', f, H * 0.16, W * 0.45, f.weight);
  ctx.fillText(d.product || '', cx, H * 0.585);
  ctx.fillStyle = d.ink;
  fit(ctx, d.strength || '', f, H * 0.105, W * 0.4, f.weight);
  ctx.fillText(d.strength || '', cx, H * 0.725);
  if (d.tagline) {
    ctx.globalAlpha = a.text * 0.6;
    fit(ctx, d.tagline, f, H * 0.036, W * 0.4, 500);
    ctx.fillText(d.tagline, cx, H * 0.775);
  }
  ctx.globalAlpha = 1;
}

function bold(ctx, d, W, H, f, a) {
  ctx.save();
  rr(ctx, 0, 0, W, H, H * 0.05);
  ctx.clip();
  ctx.fillStyle = d.primary;
  ctx.fillRect(0, 0, W, H);
  const g = ctx.createLinearGradient(0, 0, W, H);
  g.addColorStop(0, 'rgba(255,255,255,0.10)');
  g.addColorStop(0.5, 'rgba(255,255,255,0)');
  g.addColorStop(1, 'rgba(0,0,0,0.18)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, W, H);
  // accent bar
  ctx.fillStyle = d.accent;
  ctx.fillRect(W * 0.255, H * 0.16, H * 0.008, H * 0.56);
  ctx.restore();
  const white = '#ffffff';
  // logo in the left third
  if (d.logo) {
    const s = 0.62 + 0.38 * a.logo;
    const img = d.knockout ? tinted(d.logo, white) : d.logo;
    drawContained(ctx, img, W * 0.15, H * 0.44, W * 0.17 * d.logoScale * s, H * 0.42 * d.logoScale * s, a.logo);
  }
  ctx.globalAlpha = a.text;
  ctx.textAlign = 'left';
  ctx.textBaseline = 'alphabetic';
  const x = W * 0.295;
  const brand = (d.brand || '').toUpperCase();
  ctx.fillStyle = white;
  if (brand) {
    const size = fit(ctx, brand, f, H * 0.055, W * 0.42, f.spaced, 0.18);
    ctx.globalAlpha = a.text * 0.8;
    spaced(ctx, brand, x, H * 0.27, size * 0.18, 'left');
    ctx.globalAlpha = a.text;
  }
  fit(ctx, d.product || '', f, H * 0.2, W * 0.48, f.weight);
  ctx.fillText(d.product || '', x - H * 0.006, H * 0.5);
  ctx.fillStyle = d.accent;
  fit(ctx, d.strength || '', f, H * 0.12, W * 0.4, f.weight);
  ctx.fillText(d.strength || '', x, H * 0.66);
  if (d.tagline) {
    ctx.fillStyle = white;
    ctx.globalAlpha = a.text * 0.7;
    fit(ctx, d.tagline, f, H * 0.04, W * 0.4, 500);
    ctx.fillText(d.tagline, x, H * 0.74);
  }
  ctx.globalAlpha = 1;
  // footer
  ctx.fillStyle = white;
  ctx.globalAlpha = 0.85;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillRect(W * 0.06, H * 0.82, W * 0.88, H * 0.004);
  const fs = fit(ctx, FOOTER_TEXT, f, H * 0.045, W * 0.86, f.spaced, 0.12);
  spaced(ctx, FOOTER_TEXT, W / 2, H * 0.895, fs * 0.12);
  ctx.globalAlpha = 1;
}

function minimal(ctx, d, W, H, f, a) {
  ctx.fillStyle = d.bg;
  rr(ctx, 0, 0, W, H, H * 0.05);
  ctx.fill();
  ctx.strokeStyle = d.ink;
  ctx.globalAlpha = 0.16;
  ctx.lineWidth = H * 0.005;
  rr(ctx, H * 0.05, H * 0.05, W - H * 0.1, H - H * 0.1, H * 0.035);
  ctx.stroke();
  ctx.globalAlpha = 1;
  const cx = W / 2;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'alphabetic';
  if (d.logo) {
    const s = 0.62 + 0.38 * a.logo;
    drawContained(ctx, d.logo, cx, H * 0.2, W * 0.2 * d.logoScale * s, H * 0.16 * d.logoScale * s, a.logo);
  }
  ctx.globalAlpha = a.text;
  const brand = (d.brand || '').toUpperCase();
  ctx.fillStyle = d.ink;
  if (brand) {
    const size = fit(ctx, brand, f, H * 0.045, W * 0.5, f.spaced, 0.32);
    ctx.globalAlpha = a.text * 0.7;
    spaced(ctx, brand, cx, d.logo ? H * 0.36 : H * 0.3, size * 0.32);
    ctx.globalAlpha = a.text;
  }
  fit(ctx, d.product || '', f, H * 0.14, W * 0.56, f === FONTS.serif ? 400 : 600);
  ctx.fillText(d.product || '', cx, H * 0.56);
  ctx.fillStyle = d.primary;
  ctx.fillRect(cx - W * 0.035, H * 0.605, W * 0.07, H * 0.007);
  fit(ctx, d.strength || '', f, H * 0.075, W * 0.4, f === FONTS.serif ? 400 : 600);
  ctx.fillText(d.strength || '', cx, H * 0.7);
  ctx.fillStyle = d.ink;
  if (d.tagline) {
    ctx.globalAlpha = a.text * 0.55;
    fit(ctx, d.tagline, f, H * 0.036, W * 0.4, 500);
    ctx.fillText(d.tagline, cx, H * 0.765);
  }
  ctx.globalAlpha = 0.6;
  ctx.textBaseline = 'middle';
  const fs = fit(ctx, FOOTER_TEXT, f, H * 0.036, W * 0.7, f.spaced, 0.14);
  spaced(ctx, FOOTER_TEXT, cx, H * 0.875, fs * 0.14);
  ctx.globalAlpha = 1;
  // small side marks keep the wrap-around sides from looking empty
  ctx.fillStyle = d.ink;
  ctx.globalAlpha = 0.45;
  ctx.font = font(f, H * 0.034, f.spaced);
  if (d.left !== 'none') { spaced(ctx, 'LOT ________', W * 0.07, H * 0.46, H * 0.004, 'left'); spaced(ctx, 'EXP ________', W * 0.07, H * 0.56, H * 0.004, 'left'); }
  ctx.globalAlpha = 1;
}

const DRAW = { clinical, bold, minimal };

/**
 * Draw a label into `ctx` filling its canvas. `anim` lets the landing page fade
 * the logo and text in ({logo: 0–1, text: 0–1}); omit it for the finished label.
 */
export function drawLabel(ctx, design, anim = {}) {
  const W = ctx.canvas.width, H = ctx.canvas.height;
  const d = { ...defaultDesign(), ...design };
  const f = FONTS[d.font] || FONTS.sans;
  const a = { logo: 1, text: 1, ...anim };
  ctx.save();
  ctx.clearRect(0, 0, W, H);
  (DRAW[d.template] || clinical)(ctx, d, W, H, f, a);
  ctx.restore();
}

export function labelCanvas(width = 1408) {
  const c = document.createElement('canvas');
  c.width = width;
  c.height = Math.round(width / LABEL_RATIO);
  return c;
}

/** Finished label as an image (print file / cart preview). */
export function renderLabel(design, { width = 1408, type = 'image/png', quality } = {}) {
  const c = labelCanvas(width);
  drawLabel(c.getContext('2d'), design);
  return c.toDataURL(type, quality);
}

// ── logos ────────────────────────────────────────────────────────────────────
/**
 * Load a logo file the visitor dropped, optionally knock out a white background,
 * and trim empty margins so it sits at the right size on every template.
 */
export async function loadLogo(file, { removeWhite = true, max = 1200 } = {}) {
  const url = URL.createObjectURL(file);
  try {
    const img = await new Promise((resolve, reject) => {
      const i = new Image();
      i.onload = () => resolve(i);
      i.onerror = () => reject(new Error('That file could not be read as an image.'));
      i.src = url;
    });
    let w = img.naturalWidth || 800, h = img.naturalHeight || 800;
    const s = Math.min(1, max / Math.max(w, h));
    w = Math.max(1, Math.round(w * s)); h = Math.max(1, Math.round(h * s));
    const c = document.createElement('canvas');
    c.width = w; c.height = h;
    const x = c.getContext('2d', { willReadFrequently: true });
    x.drawImage(img, 0, 0, w, h);
    const raw = x.getImageData(0, 0, w, h);
    const hadWhite = removeWhite && whiteBackground(raw);
    if (hadWhite) knockWhite(raw);
    x.putImageData(raw, 0, 0);
    return { canvas: trim(c), removedWhite: hadWhite };
  } finally {
    URL.revokeObjectURL(url);
  }
}

/** Does the image sit on an opaque white-ish background? (corners decide) */
function whiteBackground({ data, width, height }) {
  const pts = [[2, 2], [width - 3, 2], [2, height - 3], [width - 3, height - 3]];
  return pts.every(([px, py]) => {
    const i = (py * width + px) * 4;
    return data[i + 3] > 240 && data[i] > 232 && data[i + 1] > 232 && data[i + 2] > 232;
  });
}

function knockWhite({ data }) {
  for (let i = 0; i < data.length; i += 4) {
    const m = Math.min(data[i], data[i + 1], data[i + 2]);
    if (m > 226) data[i + 3] = Math.round(data[i + 3] * Math.max(0, (255 - m) / 29));
  }
}

function trim(c) {
  const x = c.getContext('2d', { willReadFrequently: true });
  const { data, width, height } = x.getImageData(0, 0, c.width, c.height);
  let x0 = width, y0 = height, x1 = -1, y1 = -1;
  for (let y = 0; y < height; y++) for (let xx = 0; xx < width; xx++) {
    if (data[(y * width + xx) * 4 + 3] > 12) {
      if (xx < x0) x0 = xx; if (xx > x1) x1 = xx; if (y < y0) y0 = y; if (y > y1) y1 = y;
    }
  }
  if (x1 < 0) return c;
  const out = document.createElement('canvas');
  out.width = x1 - x0 + 1; out.height = y1 - y0 + 1;
  out.getContext('2d').drawImage(c, x0, y0, out.width, out.height, 0, 0, out.width, out.height);
  return out;
}

/** A palette that matches the logo: its strongest colour, plus a lighter accent. */
export function paletteFromLogo(img) {
  const n = 48;
  const c = document.createElement('canvas');
  const s = n / Math.max(img.width, img.height);
  c.width = Math.max(1, Math.round(img.width * s)); c.height = Math.max(1, Math.round(img.height * s));
  const x = c.getContext('2d', { willReadFrequently: true });
  x.drawImage(img, 0, 0, c.width, c.height);
  const { data } = x.getImageData(0, 0, c.width, c.height);
  // Bucket the opaque, coloured pixels (4 bits per channel); the heaviest bucket,
  // weighted by saturation, is the brand colour. Greys and near-whites don't vote.
  const buckets = new Map();
  let darkest = null, darkL = 1;
  for (let i = 0; i < data.length; i += 4) {
    if (data[i + 3] < 160) continue;
    const r = data[i], g = data[i + 1], b = data[i + 2];
    const max = Math.max(r, g, b), min = Math.min(r, g, b);
    const l = (max + min) / 510, sat = max === 0 ? 0 : (max - min) / max;
    if (l < darkL) { darkL = l; darkest = [r, g, b]; }
    if (l > 0.93 || sat < 0.22) continue;
    const key = ((r >> 4) << 8) | ((g >> 4) << 4) | (b >> 4);
    const e = buckets.get(key) || { weight: 0, count: 0, r: 0, g: 0, b: 0 };
    e.weight += 1 + sat; e.count += 1; e.r += r; e.g += g; e.b += b;
    buckets.set(key, e);
  }
  const hex = (r, g, b) => `#${[r, g, b].map((v) => Math.round(v).toString(16).padStart(2, '0')).join('')}`;
  const top = [...buckets.values()].sort((a, b) => b.weight - a.weight)[0];
  let primary = top
    ? hex(top.r / top.count, top.g / top.count, top.b / top.count)
    : hex(...(darkest || [16, 37, 74]));
  // keep the primary dark enough to carry white text on the colour band
  primary = darkenTo(primary, 0.42);
  const accent = mix(primary, '#ffffff', 0.55);
  return { primary, accent, bg: '#ffffff', ink: mix(primary, '#05070c', 0.78) };
}

function luminance(hex) {
  const n = parseInt(hex.slice(1), 16);
  const lin = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
  return 0.2126 * lin((n >> 16) & 255) + 0.7152 * lin((n >> 8) & 255) + 0.0722 * lin(n & 255);
}

function darkenTo(hex, maxLum) {
  let h = hex;
  for (let i = 0; i < 12 && luminance(h) > maxLum * 0.45; i++) h = mix(h, '#000000', 0.12);
  return h;
}

// ── sample brands (landing page) ─────────────────────────────────────────────
function sampleCanvas(w, h, draw) {
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  draw(c.getContext('2d'), w, h);
  return c;
}

export const SAMPLE_LOGOS = {
  meridian: (color = '#0f5e63') => sampleCanvas(400, 400, (x, w) => {
    x.strokeStyle = color; x.lineWidth = 26;
    x.beginPath(); x.arc(w / 2, w / 2, 160, 0, Math.PI * 2); x.stroke();
    x.lineWidth = 18;
    x.beginPath(); x.ellipse(w / 2, w / 2, 70, 160, 0, 0, Math.PI * 2); x.stroke();
    x.beginPath(); x.moveTo(40, w / 2); x.lineTo(w - 40, w / 2); x.stroke();
  }),
  apex: (color = '#16181d') => sampleCanvas(440, 380, (x) => {
    x.fillStyle = color;
    x.beginPath(); x.moveTo(220, 10); x.lineTo(430, 370); x.lineTo(10, 370); x.closePath(); x.fill();
    x.globalCompositeOperation = 'destination-out';
    x.beginPath(); x.moveTo(220, 150); x.lineTo(300, 290); x.lineTo(140, 290); x.closePath(); x.fill();
  }),
  halcyon: (color = '#4a6b57') => sampleCanvas(420, 420, (x) => {
    x.fillStyle = color;
    x.beginPath(); x.arc(210, 210, 190, 0, Math.PI * 2); x.fill();
    x.globalCompositeOperation = 'destination-out';
    x.beginPath(); x.arc(270, 160, 165, 0, Math.PI * 2); x.fill();
    x.globalCompositeOperation = 'source-over';
    x.beginPath(); x.arc(300, 120, 34, 0, Math.PI * 2); x.fill();
  }),
};

export function sampleDesigns() {
  return [
    defaultDesign({
      template: 'clinical', ...PALETTES[0], brand: 'Meridian Clinic', tagline: '',
      logo: SAMPLE_LOGOS.meridian(PALETTES[0].primary), product: 'BPC-157', strength: '10 mg', left: 'qr', qrUrl: 'https://meridian.example',
    }),
    defaultDesign({
      template: 'bold', ...PALETTES[2], brand: 'Apex Research', tagline: '',
      logo: SAMPLE_LOGOS.apex('#ffffff'), product: 'Tirzepatide', strength: '30 mg',
    }),
    defaultDesign({
      template: 'minimal', font: 'serif', ...PALETTES[3], brand: 'Halcyon Health', tagline: 'Longevity programme',
      logo: SAMPLE_LOGOS.halcyon(PALETTES[3].primary), product: 'NAD⁺', strength: '500 mg',
    }),
  ];
}

/** Make sure the canvas has the web fonts before drawing text with them. */
export function fontsReady() {
  if (!document.fonts?.load) return Promise.resolve();
  return Promise.all([
    document.fonts.load('700 64px "Inter Tight Variable"'),
    document.fonts.load('600 64px "Inter Tight Variable"'),
    document.fonts.load('400 64px "Instrument Serif"'),
    document.fonts.load('700 64px "JetBrains Mono Variable"'),
  ]).catch(() => {});
}
