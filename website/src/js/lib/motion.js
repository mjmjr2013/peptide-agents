// Motion: Lenis smooth scrolling driven by GSAP's ticker, scroll-triggered reveals
// and split-line headings. Everything degrades to static when the visitor asks
// for reduced motion.
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { SplitText } from 'gsap/SplitText';
import Lenis from 'lenis';
import 'lenis/dist/lenis.css';

gsap.registerPlugin(ScrollTrigger, SplitText);

export { gsap, ScrollTrigger, SplitText };
export const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
export let lenis = null;

export function initMotion({ smooth = true } = {}) {
  document.documentElement.classList.remove('no-js');
  if (reduceMotion) {
    document.documentElement.classList.add('reduced-motion');
    return;
  }
  if (smooth) {
    lenis = new Lenis({ lerp: 0.1, wheelMultiplier: 1, smoothWheel: true, syncTouch: false });
    lenis.on('scroll', ScrollTrigger.update);
    gsap.ticker.add((t) => lenis.raf(t * 1000));
    gsap.ticker.lagSmoothing(0);
    // in-page anchors glide instead of jumping
    document.addEventListener('click', (e) => {
      const a = e.target.closest('a[href^="#"], a[href^="/#"]');
      if (!a) return;
      const hash = a.getAttribute('href').replace(/^\//, '');
      if (a.getAttribute('href').startsWith('/#') && location.pathname !== '/') return;
      const el = hash.length > 1 && document.querySelector(hash);
      if (!el) return;
      e.preventDefault();
      lenis.scrollTo(el, { offset: -70, duration: 1.4 });
    });
  }
}

export function scrollTo(target, opts = {}) {
  if (lenis) lenis.scrollTo(target, { offset: -90, duration: 1.2, ...opts });
  else (typeof target === 'string' ? document.querySelector(target) : target)?.scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'start' });
}

export function lockScroll(on) {
  if (lenis) (on ? lenis.stop() : lenis.start());
  document.documentElement.style.overflow = on ? 'hidden' : '';
}

/** Fade-and-rise for .reveal elements and children of [data-stagger]. */
export function reveals(root = document) {
  if (reduceMotion) {
    root.querySelectorAll('.reveal').forEach((el) => { el.style.opacity = 1; el.style.transform = 'none'; });
    return;
  }
  root.querySelectorAll('[data-stagger]').forEach((group) => {
    const kids = [...group.children].filter((c) => c.classList.contains('reveal'));
    if (!kids.length) return;
    gsap.to(kids, {
      opacity: 1, y: 0, duration: 1.1, ease: 'expo.out', stagger: 0.08,
      scrollTrigger: { trigger: group, start: 'top 86%' },
    });
  });
  root.querySelectorAll('.reveal').forEach((el) => {
    if (el.parentElement?.hasAttribute('data-stagger')) return;
    gsap.to(el, {
      opacity: 1, y: 0, duration: 1.1, ease: 'expo.out',
      scrollTrigger: { trigger: el, start: 'top 88%' },
    });
  });
}

/** Line-by-line masked rise for [data-split] headings. */
export function splitHeadings(root = document) {
  const els = root.querySelectorAll('[data-split]');
  if (reduceMotion || !els.length) return;
  document.fonts.ready.then(() => {
    els.forEach((el) => {
      const split = SplitText.create(el, { type: 'lines', mask: 'lines', linesClass: 'split-line' });
      gsap.from(split.lines, {
        yPercent: 110, duration: 1.25, ease: 'expo.out', stagger: 0.09,
        delay: el.dataset.split === 'now' ? 0.15 : 0,
        scrollTrigger: el.dataset.split === 'now' ? undefined : { trigger: el, start: 'top 86%' },
      });
    });
    ScrollTrigger.refresh();
  });
}
