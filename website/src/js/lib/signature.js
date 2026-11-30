// Signature pad for the checkout's research-use agreement (Jordan, 2026-11-29: a signature
// at the end of checkout, as other research suppliers do). Pointer events on a canvas,
// crisp at any pixel ratio. Strokes are kept as points so the pad can be redrawn after a
// resize, and so the exported record is dark ink on white whatever the page looks like.
export function signaturePad(canvas, { ink = '#f3f6fb', onChange } = {}) {
  const ctx = canvas.getContext('2d');
  let paths = [];
  let current = null;

  function strokePaths(c, color) {
    c.lineCap = 'round'; c.lineJoin = 'round'; c.lineWidth = 2.4; c.strokeStyle = color;
    for (const p of paths) {
      c.beginPath();
      c.moveTo(p[0][0], p[0][1]);
      if (p.length === 1) c.lineTo(p[0][0] + 0.1, p[0][1]);
      for (let i = 1; i < p.length; i++) {
        const [x0, y0] = p[i - 1], [x1, y1] = p[i];
        c.quadraticCurveTo(x0, y0, (x0 + x1) / 2, (y0 + y1) / 2);
      }
      c.stroke();
    }
  }

  function redraw() {
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.restore();
    strokePaths(ctx, ink);
  }

  function size() {
    const r = canvas.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.max(1, Math.round(r.width * dpr));
    canvas.height = Math.max(1, Math.round(r.height * dpr));
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    redraw();
  }

  const point = (e) => {
    const r = canvas.getBoundingClientRect();
    return [e.clientX - r.left, e.clientY - r.top];
  };
  canvas.addEventListener('pointerdown', (e) => {
    e.preventDefault();
    try { canvas.setPointerCapture(e.pointerId); } catch { /* not every pointer can be captured */ }
    current = [point(e)];
    paths.push(current);
    redraw();
  });
  canvas.addEventListener('pointermove', (e) => {
    if (!current) return;
    current.push(point(e));
    redraw();
  });
  const end = () => { if (current) { current = null; onChange?.(); } };
  canvas.addEventListener('pointerup', end);
  canvas.addEventListener('pointercancel', end);
  canvas.style.touchAction = 'none';                // a finger draws instead of scrolling
  new ResizeObserver(size).observe(canvas);
  size();

  /** Total length of ink, in CSS pixels — a dot or a slip is not a signature. */
  const inkLength = () => paths.reduce((sum, p) => sum + p.slice(1)
    .reduce((s, q, i) => s + Math.hypot(q[0] - p[i][0], q[1] - p[i][1]), 0), 0);

  return {
    isEmpty: () => inkLength() < 40,
    clear() { paths = []; current = null; redraw(); onChange?.(); },
    /** PNG of the signature — dark ink on white — for the order record. */
    toDataURL() {
      const r = canvas.getBoundingClientRect();
      const out = document.createElement('canvas');
      out.width = Math.max(1, Math.round(r.width * 2));
      out.height = Math.max(1, Math.round(r.height * 2));
      const c = out.getContext('2d');
      c.fillStyle = '#fff';
      c.fillRect(0, 0, out.width, out.height);
      c.setTransform(2, 0, 0, 2, 0, 0);
      strokePaths(c, '#0a1222');
      return out.toDataURL('image/png');
    },
  };
}
