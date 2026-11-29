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
    assert "do not sell labels on their own" in prompt


def test_factory_job_still_asks_for_its_print_run():
    from core import factory
    spec = factory.build_spec_text("NL-TEST", [("BPC-157", "10mg", 3)], wl.FACTORY_MIN_PER_DESIGN)
    assert f"minimum {wl.FACTORY_MIN_PER_DESIGN} stickers per design" in spec
