"""
The website side of Lily's chat and the wholesale page (HANDOFF §45, 2026-11-29).

  * every page boots the widget (lib/chat.js), and only after the research-use gate;
  * replies are rendered as text, never HTML; links are the page keys the backend allows,
    and the two lists cannot drift apart;
  * the chat log scrolls inside a Lenis page (data-lenis-prevent — the lesson of the gate);
  * the visitor is told it is an AI assistant and that it gives no dosing or medical advice;
  * /wholesale/ exists, is in the build, opens Lily on the wholesale desk, states the 50-kit
    threshold, and quotes no wholesale price; the header, menu and footer link to it;
  * the privacy policy says the website chat is answered by an AI assistant.

Run:  python3 -m pytest tests/test_site_chat.py -q
"""
from __future__ import annotations

import re
from pathlib import Path

from agents import web_chat

SITE = Path(__file__).resolve().parent.parent / "website"
CHAT = (SITE / "src" / "js" / "lib" / "chat.js").read_text()
CHAT_CSS = (SITE / "src" / "styles" / "chat.css").read_text()
BOOT = (SITE / "src" / "js" / "lib" / "boot.js").read_text()
WHOLESALE = (SITE / "wholesale" / "index.html").read_text()


def test_every_page_boots_the_chat_after_the_gate():
    assert "import { initChat } from './chat.js';" in BOOT and "initChat();" in BOOT
    assert "import '../../styles/chat.css';" in BOOT
    assert BOOT.index("initGate();") < BOOT.index("initChat();")
    assert "if (gateRecord()) start();" in CHAT
    assert "document.addEventListener('nl:gate', start, { once: true });" in CHAT


def test_link_keys_match_the_backend():
    block = CHAT[CHAT.index("const LINKS = {"):CHAT.index("};", CHAT.index("const LINKS = {"))]
    keys = re.findall(r"^\s{2}(\w+): \{", block, re.M)
    assert keys == list(web_chat.LINK_KEYS)


def test_replies_are_text_and_links_are_safe():
    assert "text.textContent = m.text;" in CHAT
    assert "innerHTML = m.text" not in CHAT and "innerHTML = text" not in CHAT
    # the booking link is only ever an https address the server sent
    assert "/^https:\\/\\//.test(m.bookingUrl || '')" in CHAT


def test_the_chat_scrolls_inside_a_lenis_page():
    assert 'data-chat-log data-lenis-prevent' in CHAT
    assert "overscroll-behavior: contain" in CHAT_CSS


def test_visitors_are_told_what_they_are_talking_to():
    assert "AI assistant" in CHAT
    assert "Research use only: Lily can't give dosing or medical advice." in CHAT
    assert 'aria-label="Chat with Lily, Northline\'s AI assistant"' in CHAT


def test_message_cap_matches_the_server():
    assert f"const MAX_LEN = {web_chat.MAX_MESSAGE};" in CHAT
    assert "`${SITE.apiBase}/api/web/chat`" in CHAT


def test_the_launcher_clears_the_studio_bar_and_sits_below_drawers():
    assert 'body[data-page="studio"] .chat-launch' in CHAT_CSS
    launch = int(re.search(r"\.chat-launch \{[^}]*z-index: (\d+)", CHAT_CSS).group(1))
    panel = int(re.search(r"\n\.chat \{[^}]*z-index: (\d+)", CHAT_CSS).group(1))
    assert launch < 60 and 80 < panel < 90      # under the header/scrim; under the cart drawer


# ── /wholesale/ ──────────────────────────────────────────────────────────────
def test_wholesale_page_is_built_and_linked():
    assert "wholesale: 'wholesale/index.html'," in (SITE / "vite.config.js").read_text()
    assert '<script type="module" src="/src/js/pages/wholesale.js"></script>' in WHOLESALE
    assert 'data-page="wholesale"' in WHOLESALE
    header = (SITE / "src" / "partials" / "header.html").read_text()
    footer = (SITE / "src" / "partials" / "footer.html").read_text()
    assert header.count('href="/wholesale/"') == 2              # desktop nav + mobile menu
    assert 'href="/wholesale/"' in footer and "data-chat-open" in footer


def test_wholesale_page_opens_lily_and_states_the_threshold():
    assert WHOLESALE.count('data-chat-open="wholesale"') >= 2
    assert "50 or more kits a month" in WHOLESALE
    assert "research use only" in WHOLESALE.lower() and "21" in WHOLESALE


def test_wholesale_page_quotes_no_wholesale_price():
    text = re.sub(r"<[^>]+>", " ", WHOLESALE)
    prices = re.findall(r"\$\s?\d[\d,.]*", text)
    assert prices == ["$15"], prices                            # only the standard shipping span
    assert not re.search(r"\d+\s?%\s*(off|discount|less)", text, re.I)
    assert "We don't apply them yet" in WHOLESALE               # labels: same truth as everywhere


def test_privacy_policy_covers_the_ai_chat():
    privacy = (SITE / "privacy.html").read_text()
    assert "the chat on our website" in privacy
    assert "answered by an AI assistant" in privacy


def test_the_built_site_has_the_chat_and_the_wholesale_page():
    built = "".join(p.read_text(encoding="utf-8") for p in (SITE / "public" / "assets").glob("*.js"))
    assert "/api/web/chat" in built and "nl.chat.v1" in built
    page = (SITE / "public" / "wholesale" / "index.html").read_text()
    assert "Moving serious volume?" in page and 'data-chat-open="wholesale"' in page
