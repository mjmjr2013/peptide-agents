// The 3D vial. A lathe-turned glass vial with an aluminium crimp and flip-off cap,
// the label wrapped on a cylinder segment, and the product inside (a lyophilised
// cake or liquid). Glass is a small custom shader — camera-fixed studio strip
// lights plus a Fresnel edge — so it reads as glass on navy AND on white without
// needing a backdrop in the scene, and composites over the page's CSS.
import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

// Profiles in vial units (1 unit ≈ 8 mm: a 3 mL vial is 16 mm across, ~32 mm tall).
const GLASS = [
  [0.0, 0.0], [0.78, 0.0], [0.9, 0.012], [0.965, 0.045], [0.995, 0.11], [1.0, 0.2],
  [1.0, 2.68], [0.993, 2.8], [0.97, 2.9], [0.92, 2.99], [0.84, 3.06], [0.74, 3.12],
  [0.65, 3.16], [0.595, 3.2], [0.58, 3.26], [0.585, 3.31],
];
const CRIMP = [
  [0.57, 3.275], [0.66, 3.29], [0.71, 3.31], [0.735, 3.345], [0.745, 3.385], [0.745, 3.655],
  [0.738, 3.69], [0.715, 3.704], [0.6, 3.71], [0.5, 3.712],
];
const CAP = [
  [0.0, 3.935], [0.5, 3.932], [0.66, 3.922], [0.74, 3.9], [0.765, 3.87], [0.772, 3.83],
  [0.772, 3.745], [0.755, 3.712], [0.69, 3.702],
];
const CAKE = [[0.0, 0.035], [0.88, 0.035], [0.915, 0.07], [0.92, 0.42], [0.88, 0.475], [0.6, 0.5], [0.0, 0.497]];
const LIQUID = [[0.0, 0.03], [0.93, 0.03], [0.968, 0.1], [0.972, 2.45], [0.9, 2.47], [0.0, 2.455]];

export const SIZES = {
  '3ml': { sx: 1, sy: 1, label: { h: 1.9, y: 1.42 }, height: 3.935 },
  '10ml': { sx: 1.5, sy: 1.29, label: { h: 2.45, y: 1.83 }, height: 3.935 * 1.29 },
};
const LABEL_RATIO = 1.76;

function lathe(points, sx, sy, segments = 112) {
  return new THREE.LatheGeometry(points.map(([x, y]) => new THREE.Vector2(x * sx, y * sy)), segments);
}

// ── glass ────────────────────────────────────────────────────────────────────
const GLASS_VERT = /* glsl */`
  varying vec3 vN;
  varying vec3 vP;
  void main() {
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    vP = mv.xyz;
    vN = normalize(normalMatrix * normal);
    gl_Position = projectionMatrix * mv;
  }`;
const GLASS_FRAG = /* glsl */`
  uniform vec3 uTint;
  uniform vec3 uEdge;
  uniform float uBody;
  uniform float uHighlight;
  uniform float uSide;
  uniform float uOpacity;
  varying vec3 vN;
  varying vec3 vP;
  void main() {
    vec3 N = normalize(vN);
    if (!gl_FrontFacing) N = -N;
    vec3 V = normalize(-vP);
    float ndv = clamp(dot(N, V), 0.0, 1.0);
    float fres = pow(1.0 - ndv, 2.4);
    // two soft-box reflections fixed to the camera (they stay put as the vial turns)
    float sR = exp(-pow((N.x - 0.56) / 0.085, 2.0));
    float sL = exp(-pow((N.x + 0.80) / 0.045, 2.0)) * 0.75;
    float top = smoothstep(0.82, 0.99, N.y) * 0.28;
    float hl = (sR + sL) * uHighlight + top;
    float wB = uBody, wE = fres, wH = hl;
    vec3 col = (uTint * wB + uEdge * wE + vec3(1.0) * wH) / (wB + wE + wH + 1e-4);
    float a = clamp(wB + wE * 0.8 + wH, 0.0, 0.97) * uSide * uOpacity;
    gl_FragColor = vec4(col, a);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }`;

const TONES = {
  dark: { tint: '#a9c3df', edge: '#dceaf8', body: 0.03, highlight: 0.95 },
  light: { tint: '#b8c6d8', edge: '#55677f', body: 0.07, highlight: 0.95 },
};

function glassMaterial(side, tone) {
  const t = TONES[tone] || TONES.dark;
  return new THREE.ShaderMaterial({
    uniforms: {
      uTint: { value: new THREE.Color(t.tint) },
      uEdge: { value: new THREE.Color(t.edge) },
      uBody: { value: t.body },
      uHighlight: { value: t.highlight },
      uSide: { value: side === THREE.BackSide ? 0.42 : 1.0 },
      uOpacity: { value: 1 },
    },
    vertexShader: GLASS_VERT,
    fragmentShader: GLASS_FRAG,
    transparent: true,
    depthWrite: false,
    side,
  });
}

// ── floor (contact shadow on light pages, a cool glow on dark ones) ───────────
function radialTexture(stops) {
  const c = document.createElement('canvas');
  c.width = c.height = 256;
  const x = c.getContext('2d');
  const g = x.createRadialGradient(128, 128, 0, 128, 128, 128);
  stops.forEach(([o, col]) => g.addColorStop(o, col));
  x.fillStyle = g;
  x.fillRect(0, 0, 256, 256);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

let shadowTex, glowTex;
function floorMesh(kind, radius) {
  if (kind === 'none') return null;
  const isGlow = kind === 'glow';
  if (isGlow) glowTex ||= radialTexture([[0, 'rgba(160,200,240,0.55)'], [0.35, 'rgba(110,160,215,0.18)'], [1, 'rgba(110,160,215,0)']]);
  else shadowTex ||= radialTexture([[0, 'rgba(6,14,30,0.55)'], [0.3, 'rgba(6,14,30,0.22)'], [1, 'rgba(6,14,30,0)']]);
  const m = new THREE.Mesh(
    new THREE.PlaneGeometry(radius * 4.2, radius * 4.2),
    new THREE.MeshBasicMaterial({
      map: isGlow ? glowTex : shadowTex, transparent: true, depthWrite: false,
      blending: isGlow ? THREE.AdditiveBlending : THREE.NormalBlending, toneMapped: false,
    }),
  );
  m.rotation.x = -Math.PI / 2;
  m.position.y = 0.002;
  m.renderOrder = -1;
  return m;
}

// ── the vial ─────────────────────────────────────────────────────────────────
export class VialModel {
  constructor({ size = '3ml', cap = '#d9dee6', contents = 'powder', tone = 'dark', floor = 'none', label = null } = {}) {
    this.group = new THREE.Group();
    this.spin = new THREE.Group();          // rotates; the floor does not
    this.group.add(this.spin);
    this.opts = { size, cap, contents, tone, floor };
    this.labelTexture = label;
    this.build();
  }

  build() {
    this.disposeMeshes();
    const { size, cap, contents, tone, floor } = this.opts;
    const S = SIZES[size] || SIZES['3ml'];
    const { sx, sy } = S;
    this.size = S;

    const glassGeo = lathe(GLASS, sx, sy);
    this.glassBack = new THREE.Mesh(glassGeo, glassMaterial(THREE.BackSide, tone));
    this.glassFront = new THREE.Mesh(glassGeo, glassMaterial(THREE.FrontSide, tone));
    this.glassBack.renderOrder = 2;
    this.glassFront.renderOrder = 5;

    this.crimp = new THREE.Mesh(lathe(CRIMP, sx, sy), new THREE.MeshPhysicalMaterial({
      color: '#d6dbe3', metalness: 1, roughness: 0.3, envMapIntensity: 1.1,
    }));
    this.cap = new THREE.Mesh(lathe(CAP, sx, sy), new THREE.MeshPhysicalMaterial({
      color: cap, roughness: 0.42, clearcoat: 0.6, clearcoatRoughness: 0.35,
    }));

    if (contents === 'liquid') {
      this.contents = new THREE.Mesh(lathe(LIQUID, sx, sy * 1.18), new THREE.MeshPhysicalMaterial({
        color: '#e7f1fb', roughness: 0.08, transparent: true, opacity: 0.22, depthWrite: false,
      }));
      this.contents.renderOrder = 3;
    } else {
      this.contents = new THREE.Mesh(lathe(CAKE, sx, sy), new THREE.MeshStandardMaterial({ color: '#f2efe8', roughness: 1 }));
      this.contents.renderOrder = 1;
    }

    // label: a cylinder segment centred on +Z so its middle faces the camera
    const r = 1.006 * sx;
    const h = S.label.h;
    const arc = (LABEL_RATIO * h) / r;
    const labelGeo = new THREE.CylinderGeometry(r, r, h, 160, 1, true, -arc / 2, arc);
    this.labelFront = new THREE.Mesh(labelGeo, new THREE.MeshPhysicalMaterial({
      color: '#ffffff', map: this.labelTexture, roughness: 0.46, clearcoat: 0.35, clearcoatRoughness: 0.28,
      alphaTest: 0.5, side: THREE.FrontSide,
    }));
    // the paper's reverse side, seen through the glass when the vial turns away
    this.labelBack = new THREE.Mesh(labelGeo, new THREE.MeshStandardMaterial({
      color: '#ebeae5', roughness: 0.9, side: THREE.BackSide,
    }));
    this.labelFront.position.y = this.labelBack.position.y = S.label.y;
    this.labelFront.renderOrder = 4;
    this.labelBack.renderOrder = 1;
    this.labelFront.visible = this.labelBack.visible = !!this.labelTexture;

    this.spin.add(this.contents, this.labelBack, this.glassBack, this.labelFront, this.crimp, this.cap, this.glassFront);
    this.floor = floorMesh(floor, sx);
    if (this.floor) this.group.add(this.floor);
  }

  get height() { return this.size.height; }

  set(opts) {
    const rebuild = ['size', 'contents', 'tone', 'floor'].some((k) => k in opts && opts[k] !== this.opts[k]);
    Object.assign(this.opts, opts);
    if (rebuild) this.build();
    else if ('cap' in opts) this.cap.material.color.set(opts.cap);
  }

  setLabel(texture) {
    this.labelTexture = texture;
    this.labelFront.material.map = texture;
    this.labelFront.material.needsUpdate = true;
    this.labelFront.visible = this.labelBack.visible = !!texture;
  }

  setOpacity(o) {
    this.group.traverse((m) => {
      if (!m.material) return;
      if (m.material.uniforms?.uOpacity) m.material.uniforms.uOpacity.value = o;
      else { m.material.transparent = o < 1 || m.material.transparent; m.material.opacity = o; }
    });
  }

  disposeMeshes() {
    for (const m of [this.glassBack, this.glassFront, this.crimp, this.cap, this.contents, this.labelFront, this.labelBack, this.floor]) {
      if (!m) continue;
      m.parent?.remove(m);
      if (m !== this.glassBack && m !== this.labelBack) m.geometry.dispose();
      m.material.dispose();
    }
  }

  dispose() { this.disposeMeshes(); }
}

// ── renderer + scene ─────────────────────────────────────────────────────────
export class VialStage {
  constructor(canvas, { maxDpr = 2, preserve = false, exposure = 1.04 } = {}) {
    this.canvas = canvas;
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, preserveDrawingBuffer: preserve, powerPreference: 'high-performance' });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, maxDpr));
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.NeutralToneMapping;
    this.renderer.toneMappingExposure = exposure;
    this.renderer.setClearColor(0x000000, 0);

    this.scene = new THREE.Scene();
    const pmrem = new THREE.PMREMGenerator(this.renderer);
    this.scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    this.scene.environmentIntensity = 0.95;
    pmrem.dispose();

    const key = new THREE.DirectionalLight('#ffffff', 1.5);
    key.position.set(-5, 7, 8);
    const rim = new THREE.DirectionalLight('#cfe2ff', 1.1);
    rim.position.set(6, 4, -5);
    this.scene.add(key, rim);

    this.camera = new THREE.PerspectiveCamera(24, 1, 0.1, 200);
    this.camera.position.set(0, 2, 14);
    this.root = new THREE.Group();
    this.scene.add(this.root);

    this.ticks = new Set();
    this.visible = true;
    this.maxAnisotropy = this.renderer.capabilities.getMaxAnisotropy();
    this._last = performance.now();
    this._resize = this.resize.bind(this);
    this.ro = new ResizeObserver(this._resize);
    this.ro.observe(canvas);
    this.io = new IntersectionObserver(([e]) => { this.visible = e.isIntersecting; }, { rootMargin: '120px' });
    this.io.observe(canvas);
    // Give the GPU context back as soon as the page goes away (not when it is only
    // parked in the back/forward cache), so browsers never hit their context limit.
    this._onHide = (e) => { if (!e.persisted) this.dispose(); };
    window.addEventListener('pagehide', this._onHide);
    this.resize();
  }

  resize() {
    const w = this.canvas.clientWidth || 1, h = this.canvas.clientHeight || 1;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.onResize?.(w, h);
  }

  /** Point the camera so a vial of `height` fills `fill` of the frame. */
  frame(height, { fill = 0.78, centerY = height * 0.5, x = 0 } = {}) {
    const fov = THREE.MathUtils.degToRad(this.camera.fov);
    const byH = (height / fill / 2) / Math.tan(fov / 2);
    const byW = ((height * 0.62) / fill / 2) / (Math.tan(fov / 2) * this.camera.aspect);
    const d = Math.max(byH, byW);
    this.camera.position.set(x, centerY + d * 0.08, d);
    this.camera.lookAt(x, centerY, 0);
    return d;
  }

  texture(canvasOrImage) {
    const tex = canvasOrImage instanceof HTMLCanvasElement ? new THREE.CanvasTexture(canvasOrImage) : new THREE.Texture(canvasOrImage);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = this.maxAnisotropy;
    tex.needsUpdate = true;
    return tex;
  }

  loadTexture(url) {
    return new Promise((resolve, reject) => {
      new THREE.TextureLoader().load(url, (tex) => {
        tex.colorSpace = THREE.SRGBColorSpace;
        tex.anisotropy = this.maxAnisotropy;
        resolve(tex);
      }, undefined, reject);
    });
  }

  render() { this.renderer.render(this.scene, this.camera); }

  start() {
    if (this._raf) return;
    const loop = (now) => {
      this._raf = requestAnimationFrame(loop);
      const dt = Math.min(0.05, (now - this._last) / 1000);
      this._last = now;
      if (!this.visible || document.hidden) return;
      this.ticks.forEach((fn) => fn(dt, now / 1000));
      this.render();
    };
    this._raf = requestAnimationFrame(loop);
  }

  stop() { cancelAnimationFrame(this._raf); this._raf = null; }

  dispose() {
    if (this.disposed) return;
    this.disposed = true;
    this.stop();
    this.ro.disconnect();
    this.io.disconnect();
    window.removeEventListener('pagehide', this._onHide);
    this.renderer.dispose();
    this.renderer.forceContextLoss();   // release the WebGL context now, not at GC time
  }
}

/** Drag to turn, with inertia; drifts slowly on its own when left alone. */
export function attachRotate(el, target, { auto = 0.32, start = 0 } = {}) {
  let dragging = false, lastX = 0, vel = 0, angle = start, idle = 3;
  el.style.touchAction = 'pan-y';
  el.style.cursor = 'grab';
  const down = (e) => { dragging = true; lastX = e.clientX; vel = 0; el.setPointerCapture?.(e.pointerId); el.style.cursor = 'grabbing'; };
  const move = (e) => {
    if (!dragging) return;
    const dx = e.clientX - lastX;
    lastX = e.clientX;
    angle += dx * 0.011;
    vel = dx * 0.011;
    idle = 0;
  };
  const up = () => { dragging = false; el.style.cursor = 'grab'; };
  el.addEventListener('pointerdown', down);
  el.addEventListener('pointermove', move);
  el.addEventListener('pointerup', up);
  el.addEventListener('pointercancel', up);
  return {
    tick(dt) {
      if (!dragging) {
        angle += vel;
        vel *= Math.pow(0.0025, dt);
        idle += dt;
        if (idle > 2.2 && auto) angle += auto * dt * Math.min(1, (idle - 2.2) / 1.5);
      }
      const obj = typeof target === 'function' ? target() : target;
      if (obj) obj.rotation.y += (angle - obj.rotation.y) * Math.min(1, dt * 10);
    },
    set(a) { angle = a; vel = 0; idle = 0; },
    get angle() { return angle; },
    get dragging() { return dragging; },
  };
}
