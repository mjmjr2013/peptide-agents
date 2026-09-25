"""HANDOFF §34 QA-2: a returning customer asked "Are all products tested with
COAs... looking for a new vendor... place an order to check quality" and, minutes
later, "Do you have a US warehouse or all shipped from China". Neither message
asked for pricing, but Claude chose action "send_price_list" for both (Railway
logs 2026-09-21T02:12:29Z and 03:00:22Z: "[PriceList] Sending china XLSX (no
text)... Claude triggered price list send"), which is silent-by-design — so both
real questions went completely unanswered.

The order prompt told Claude to "prefer send_price_list" whenever in doubt, with
no carve-out for a message that also asks something else, and nothing warning it
off letting an earlier price-list ask in the same conversation pull a later,
unrelated question into another silent send. Fix: the prompt now says a message
only qualifies for send_price_list when pricing is the WHOLE ask, and any other
real question (COAs, warehouse/shipping, etc.) must get a text answer, judged
fresh on each message rather than carried over from an earlier price-list ask.
"""
from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def test_order_prompt_scopes_send_price_list_to_pricing_only_asks():
    import agents.messaging_agent as ma
    p = ma._build_order_prompt("china")
    assert "only qualifies for send_price_list when pricing/the catalog is the WHOLE ask" in p
    assert "COAs" in p and "warehouse" in p
    assert "do NOT use send_price_list for it" in p


def test_order_prompt_warns_against_carrying_the_action_across_messages():
    import agents.messaging_agent as ma
    p = ma._build_order_prompt("china")
    assert "judge each new message on what" in p
    assert "don't let an earlier price-list send pull a later" in p
