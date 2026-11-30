// Lily on the website (HANDOFF §45). Jordan, 2026-11-29: "a little ... AI chat assistant
// thing that people can click on to ask questions, and it'll be Lily ... that can respond
// right then and there on the website."
//
// The widget only talks; the brain is POST /api/web/chat on the Railway app
// (agents/web_chat.py): same facts as WhatsApp Lily, research-use rules, no orders, no
// payment. Lily answers with text plus page KEYS — the addresses live here, so a reply can
// never put a link to anywhere else on the page. [data-chat-open="wholesale"] opens it on the
// wholesale desk (the /wholesale/ page), where she qualifies 50+ kit/month buyers and sends
// their details to Jordan and Daniel.
//
// Shown only after the research-use gate is passed (lib/gate.js). The transcript is kept on
// this device (nl.chat.v1) and re-sent as context if the server has forgotten the chat.
import { SITE } from './config.js';
import { gateRecord } from './gate.js';
import { lockScroll } from './motion.js';
import { openCart } from './ui.js';
import { waLink } from './whatsapp.js';

const KEY = 'nl.chat.v1';
const MAX_KEEP = 40;          // messages kept on this device
const MAX_SEND = 16;          // messages re-sent as context
const MAX_LEN = 1000;         // characters per message (the server's cap too)
const TIMEOUT_MS = 70000;     // the server gives up before this

const GREETING = {
  general: "Hello dear! I'm Lily from Northline 😊 Ask me anything — stock, prices, shipping or custom labels.",
  wholesale: "Hello dear! I'm Lily 😊 I can set up a call with Daniel for our high-volume pricing. To start — what does your business do, and roughly how many kits a month are you looking at?",
};
const CHIPS = {
  general: ["What's in stock?", 'How fast is shipping?', 'Custom labels', 'Wholesale pricing'],
  wholesale: ["We're a distributor", "We're a reseller", 'About 100 kits a month'],
};

// Page keys Lily may use (agents/web_chat.py LINK_KEYS). tests/test_site_chat.py keeps the two in step.
const LINKS = {
  shop: { label: 'Shop US stock', href: '/shop/' },
  studio: { label: 'Label Studio', href: '/studio/' },
  checkout: { label: 'Checkout', href: '/checkout/' },
  cart: { label: 'View cart', run: () => { close(); openCart(); } },
  wholesale: { label: 'Wholesale', href: '/wholesale/' },
  coa: { label: 'Lab results', href: '/coa/' },
  shipping: { label: 'Shipping', href: '/shipping.html' },
  refunds: { label: 'Refunds & returns', href: '/refunds.html' },
  terms: { label: 'Terms', href: '/terms.html' },
  whatsapp: { label: 'WhatsApp us', href: () => waLink('Hi Lily — I have a question.'), external: true },
  booking: { label: 'Book a call with Daniel', href: (m) => (/^https:\/\//.test(m.bookingUrl || '') ? m.bookingUrl : ''), external: true },
};

const icon = {
  chat: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M20 12.2c0 4-3.6 7.3-8 7.3-1.1 0-2.2-.2-3.1-.6L4 20l1.2-3.6A7 7 0 0 1 4 12.2C4 8.2 7.6 5 12 5s8 3.2 8 7.2z"/><path d="M8.5 12.3h.01M12 12.3h.01M15.5 12.3h.01" stroke-width="2.4"/></svg>',
  close: '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="M5 5l10 10M15 5L5 15"/></svg>',
  reset: '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M4 10a6 6 0 1 0 1.8-4.3M4 4v3.4h3.4"/></svg>',
  send: '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M10 16V4M5 9l5-5 5 5"/></svg>',
  check: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M3.5 8.5l3 3 6-7"/></svg>',
};

let state = null;      // { sid, mode, msgs: [{ role, text, links?, bookingUrl?, booked?, greeting? }], chips }
let root = null;
let busy = false;
let lastFocus = null;
const mobile = () => window.matchMedia('(max-width: 560px)').matches;

const newSid = () => (crypto.randomUUID ? crypto.randomUUID() : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`);

function load() {
  try {
    const s = JSON.parse(localStorage.getItem(KEY) || 'null');
    if (s && typeof s.sid === 'string' && Array.isArray(s.msgs)) return { mode: 'general', chips: [], ...s };
  } catch { /* blocked or corrupt */ }
  return null;
}
function save() {
  try { localStorage.setItem(KEY, JSON.stringify({ ...state, msgs: state.msgs.slice(-MAX_KEEP) })); } catch { /* private mode */ }
}
function fresh(mode = 'general') {
  state = { sid: newSid(), mode, msgs: [{ role: 'assistant', text: GREETING[mode], greeting: true }], chips: CHIPS[mode] };
  save();
}

// ── markup ──────────────────────────────────────────────────────────────────
function mount() {
  if (root) return;
  state = load();
  if (!state) fresh();
  root = document.createElement('div');
  root.className = 'chat-root';
  root.innerHTML = `
    <button class="chat-launch" type="button" data-chat-launch aria-haspopup="dialog" aria-expanded="false" aria-controls="lily-chat">
      <span class="chat-launch-icon">${icon.chat}</span><span class="chat-launch-text">Ask Lily</span>
    </button>
    <section class="chat" id="lily-chat" role="dialog" aria-label="Chat with Lily, Northline's AI assistant" hidden>
      <header class="chat-head">
        <span class="chat-avatar" aria-hidden="true">L</span>
        <span class="chat-who"><strong>Lily</strong><small><i class="chat-dot" aria-hidden="true"></i>AI assistant · replies in seconds</small></span>
        <button class="chat-icon-btn" type="button" data-chat-reset aria-label="Start a new chat" title="Start a new chat">${icon.reset}</button>
        <button class="chat-icon-btn" type="button" data-chat-close aria-label="Close chat">${icon.close}</button>
      </header>
      <div class="chat-log" data-chat-log data-lenis-prevent role="log" aria-live="polite" aria-relevant="additions"></div>
      <div class="chat-chips" data-chat-chips></div>
      <form class="chat-form" data-chat-form>
        <textarea class="chat-input" data-chat-input rows="1" maxlength="${MAX_LEN}" placeholder="Ask Lily anything…" aria-label="Message Lily" enterkeyhint="send"></textarea>
        <button class="chat-send" type="submit" aria-label="Send">${icon.send}</button>
      </form>
      <p class="chat-fine">AI assistant — it can make mistakes. Research use only: Lily can't give dosing or medical advice. <a href="/privacy.html">Privacy</a></p>
    </section>`;
  document.body.appendChild(root);

  const $ = (s) => root.querySelector(s);
  $('[data-chat-launch]').addEventListener('click', () => (isOpen() ? close() : open()));
  $('[data-chat-close]').addEventListener('click', close);
  $('[data-chat-reset]').addEventListener('click', () => { if (!busy) { fresh(state.mode); render(); $('[data-chat-input]').focus(); } });
  const input = $('[data-chat-input]');
  const grow = () => { input.style.height = 'auto'; input.style.height = `${Math.min(input.scrollHeight, 120)}px`; };
  input.addEventListener('input', grow);
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('[data-chat-form]').requestSubmit(); }
  });
  $('[data-chat-form]').addEventListener('submit', (e) => {
    e.preventDefault();
    const text = input.value.trim();
    if (!text || busy) return;
    input.value = '';
    grow();
    send(text);
  });
  root.addEventListener('click', (e) => {
    const chip = e.target.closest('[data-chip]');
    if (chip && !busy) send(chip.dataset.chip);
    const run = e.target.closest('[data-run]');
    if (run) { e.preventDefault(); LINKS[run.dataset.run]?.run?.(); }
  });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && isOpen()) close(); });
  render();
}

const isOpen = () => root && !root.querySelector('.chat').hidden;

export function openChat(mode) {
  if (!root) return;
  if (mode && GREETING[mode] && state.mode !== mode && !busy) {
    if (!state.msgs.some((m) => m.role === 'user')) {
      fresh(mode);                     // nothing said yet: start on the right greeting
    } else {
      // mid-conversation: the wholesale desk joins it with its own greeting
      state.mode = mode;
      if (!state.msgs.some((m) => m.greeting && m.text === GREETING[mode])) {
        state.msgs.push({ role: 'assistant', text: GREETING[mode], greeting: true });
      }
      state.chips = CHIPS[mode];
      save();
    }
    render();
  }
  open();
}

function open() {
  const panel = root.querySelector('.chat');
  lastFocus = document.activeElement;
  panel.hidden = false;
  requestAnimationFrame(() => panel.classList.add('is-open'));
  root.querySelector('[data-chat-launch]').setAttribute('aria-expanded', 'true');
  document.documentElement.classList.add('has-chat');
  if (mobile()) lockScroll(true);
  scrollLog();
  setTimeout(() => root.querySelector('[data-chat-input]').focus({ preventScroll: true }), 60);
}

function close() {
  if (!isOpen()) return;
  const panel = root.querySelector('.chat');
  panel.classList.remove('is-open');
  panel.hidden = true;
  root.querySelector('[data-chat-launch]').setAttribute('aria-expanded', 'false');
  document.documentElement.classList.remove('has-chat');
  lockScroll(false);
  (lastFocus && document.contains(lastFocus) ? lastFocus : root.querySelector('[data-chat-launch]')).focus?.({ preventScroll: true });
}

// ── rendering ───────────────────────────────────────────────────────────────
function bubble(m) {
  const el = document.createElement('div');
  el.className = `msg msg--${m.role === 'user' ? 'you' : 'lily'}`;
  const text = document.createElement('p');
  text.className = 'msg-text';
  text.textContent = m.text;          // never HTML: replies are plain text
  el.appendChild(text);
  if (m.booked) {
    const ok = document.createElement('p');
    ok.className = 'msg-booked';
    ok.innerHTML = `${icon.check}<span>Sent to Daniel</span>`;
    el.appendChild(ok);
  }
  const links = (m.links || []).map((k) => [k, LINKS[k]]).filter(([, l]) => l);
  if (links.length) {
    const row = document.createElement('p');
    row.className = 'msg-links';
    for (const [key, l] of links) {
      const a = document.createElement('a');
      a.className = 'msg-link';
      a.textContent = l.label;
      if (l.run) { a.href = '#'; a.dataset.run = key; } else {
        const href = typeof l.href === 'function' ? l.href(m) : l.href;
        if (!href) continue;
        a.href = href;
        if (l.external) { a.target = '_blank'; a.rel = 'noopener'; }
      }
      row.appendChild(a);
    }
    if (row.children.length) el.appendChild(row);
  }
  return el;
}

function render() {
  const log = root.querySelector('[data-chat-log]');
  log.replaceChildren(...state.msgs.map(bubble));
  if (busy) log.appendChild(typing());
  const chips = root.querySelector('[data-chat-chips]');
  chips.replaceChildren(...(busy ? [] : state.chips || []).map((c) => {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'chat-chip';
    b.dataset.chip = c;
    b.textContent = c;
    return b;
  }));
  chips.hidden = !chips.children.length;
  root.querySelector('.chat-send').disabled = busy;
  scrollLog();
}

function typing() {
  const el = document.createElement('div');
  el.className = 'msg msg--lily msg--typing';
  el.setAttribute('aria-label', 'Lily is typing');
  el.innerHTML = '<span></span><span></span><span></span>';
  return el;
}

function scrollLog() {
  const log = root?.querySelector('[data-chat-log]');
  if (log) requestAnimationFrame(() => { log.scrollTop = log.scrollHeight; });
}

// ── talking to Lily ─────────────────────────────────────────────────────────
async function send(text) {
  text = text.slice(0, MAX_LEN);
  const history = state.msgs.filter((m) => !m.greeting).slice(-MAX_SEND).map((m) => ({ role: m.role, text: m.text }));
  state.msgs.push({ role: 'user', text });
  state.chips = [];
  busy = true;
  save();
  render();
  let reply;
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), TIMEOUT_MS);
  try {
    const res = await fetch(`${SITE.apiBase}/api/web/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session: state.sid, message: text, mode: state.mode, page: location.pathname, history }),
      signal: ctrl.signal,
    });
    const data = await res.json().catch(() => null);
    if (data?.reply) {
      reply = { role: 'assistant', text: data.reply, links: data.links || [], bookingUrl: data.booking_url || '', booked: !!data.booked };
      state.chips = Array.isArray(data.suggestions) ? data.suggestions.slice(0, 3) : [];
    }
  } catch { /* network, timeout */ }
  clearTimeout(timer);
  busy = false;
  state.msgs.push(reply || {
    role: 'assistant',
    text: "Sorry dear, I couldn't connect just now. Please try again in a moment — or message our team on WhatsApp, they reply 24/7.",
    links: ['whatsapp'],
  });
  save();
  render();
}

// ── boot ────────────────────────────────────────────────────────────────────
export function initChat() {
  // Any element can open the chat: <button data-chat-open="wholesale">. Bound before the
  // widget mounts so a click during the gate's fade is not lost.
  document.addEventListener('click', (e) => {
    const t = e.target.closest('[data-chat-open]');
    if (!t || !root) return;
    e.preventDefault();
    openChat(t.dataset.chatOpen || undefined);
  });
  const start = () => {
    mount();
    document.documentElement.classList.add('has-chat-widget');
  };
  // Research use first: no chat until the visitor has passed the gate (and never on the
  // policy pages for someone who has not — the gate does not run there).
  if (gateRecord()) start();
  else document.addEventListener('nl:gate', start, { once: true });
}
