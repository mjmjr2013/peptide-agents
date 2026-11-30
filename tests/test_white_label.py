"""
White-label rate card — 2026-11-29 (core/white_label.py).

Jordan replaced Daniel's 2026-08-17 card (per design, 100-sticker minimum, half-price
reprints) with one card for WhatsApp and the website: labels only on vials bought from
us, one per vial, applied free, no minimum, ONE rate for every label on the order by its
total count. These tests pin the new card, keep the old one on the record, and check
that Lily's prompt and the factory job follow it.

Run:  python3 -m pytest tests/test_white_label.py -q
"""
from __future__ import annotations
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("ANTHROPIC_API_KEY", "unused-by-white-label-tests")

from core import white_label as wl      # noqa: E402


def test_rate_card_is_jordans_2026_11_29_card():
    assert wl.TIERS == [
        (1, 500, 0.50), (501, 1000, 0.40), (1001, 2000, 0.30), (2001, 5000, 0.20), (5001, None, 0.10),
    ]
    assert wl.LABELS_PER_KIT == 10


def test_the_superseded_2026_08_17_card_is_on_record():
    assert wl.CARD_2026_08_17 == {
        "min_per_design": 100,
        "tiers": [(100, 249, 0.40), (250, 499, 0.32), (500, 999, 0.25), (1000, None, 0.20)],
        "repeat_multiplier": 0.5,
    }


@pytest.mark.parametrize("labels, rate", [
    (1, 0.50), (10, 0.50), (500, 0.50), (501, 0.40), (1000, 0.40), (1001, 0.30), (2000, 0.30),
    (2001, 0.20), (5000, 0.20), (5001, 0.10), (10000, 0.10), (250000, 0.10),
])
def test_tier_boundaries(labels, rate):
    assert wl.rate_for(labels) == rate


def test_one_rate_covers_every_label_on_the_order():
    assert wl.label_fee(500) == 250.00
    assert wl.label_fee(510) == 204.00            # the 40¢ rate applies to all 510
    assert wl.quote(wl.labels_for_kits(3)) == {"labels": 30, "rate": 0.50, "total": 15.00}


def test_no_minimum_but_a_label_order_has_labels():
    assert wl.rate_for(1) == 0.50                  # one vial is enough
    assert wl.label_fee(0) == 0
    with pytest.raises(wl.WhiteLabelError):
        wl.rate_for(0)


def test_lily_is_given_the_new_card():
    text = wl.table_text()
    for price in ("$0.50", "$0.40", "$0.30", "$0.20", "$0.10"):
        assert price in text
    assert "NO minimum" in text and "one label per vial" in text and "for free" in text
    for stale in ("Minimum 100", "$0.32", "$0.25", "per design", "repeat"):
        assert stale not in text, stale


def test_lilys_order_prompt_carries_the_card():
    import agents.messaging_agent as ma
    prompt = ma._build_order_prompt()
    assert wl.table_text() in prompt
    assert "stickers per design" not in prompt
    # Labels on their own are sold since 2026-11-29 — and the peptides deal is pushed.
    assert "do not sell labels on their own" not in prompt
    assert "Labels can ALSO be bought on their own" in prompt
    assert "half\n  price and we apply them for free" in prompt
    assert "the vial size (3 mL or 10 mL)" in prompt


# ── labels on their own (Jordan, 2026-11-29: "Double", no minimum) ───────────
def test_labels_on_their_own_cost_double_on_the_same_tiers():
    assert wl.LABELS_ONLY_MULTIPLIER == 2
    assert [wl.labels_only_rate(n) for n in (1, 500, 501, 1000, 1001, 2000, 2001, 5000, 5001, 90000)] == [
        1.00, 1.00, 0.80, 0.80, 0.60, 0.60, 0.40, 0.40, 0.20, 0.20]
    assert wl.labels_only_rate(1) == 1.00              # no minimum
    with pytest.raises(wl.WhiteLabelError):
        wl.labels_only_rate(0)


def test_every_label_on_the_order_sets_one_tier_for_both_kinds():
    # 300 applied + 300 on their own = 600 labels -> the 501-1,000 tier for both
    q = wl.quote_order(300, 300)
    assert (q["labels"], q["rate"], q["labels_only_rate"]) == (600, 0.40, 0.80)
    assert q["total"] == 300 * 0.40 + 300 * 0.80 == 360.00
    assert wl.quote_order(30) == {"labels": 30, "applied": 30, "labels_only": 0, "rate": 0.50,
                                  "labels_only_rate": 1.00, "total": 15.00}
    assert wl.quote_order(0, 250)["total"] == 250.00


def test_lily_is_given_the_labels_only_card():
    text = wl.table_text()
    assert "LABELS ON THEIR OWN" in text and "DOUBLE" in text
    assert "$1.00 / $0.80 / $0.60 / $0.40 / $0.20" in text
    assert "the best deal" in text


def test_factory_job_still_asks_for_its_print_run():
    from core import factory
    spec = factory.build_spec_text("NL-TEST", [("BPC-157", "10mg", 3)], wl.FACTORY_MIN_PER_DESIGN)
    assert f"minimum {wl.FACTORY_MIN_PER_DESIGN} stickers per design" in spec


def test_lily_knows_label_orders_take_16_days_and_labels_only_ship_for_50():
    """Jordan, 2026-11-29: custom-label orders take about 16 days; labels alone ship for
    $50 with no overnight option."""
    import agents.messaging_agent as ma
    from core import shipping
    assert (shipping.LABEL_ORDER_DAYS, shipping.LABELS_ONLY_SHIPPING_USD) == (16, 50)
    p = ma._build_order_prompt("us")
    assert "ANY order with custom labels takes about\n  16 days" in p
    assert "Labels bought ON THEIR OWN ship separately for a flat $50" in p
    assert "NO\n  overnight option for them" in p
    assert "CUSTOM LABELS are the exception: they take about 16 days" in p
