"""
US-warehouse shipping, two speeds — and rolling-basis testing copy (2026-11-29).

SHIPPING. Jordan: "$15 flat no matter what, and then depending on the speed that
they want, like overnight, it would be a $30 charge for faster shipping" — and the
$30 is the whole charge, not $15 + $30. Until that day the US had ONE service,
$30 overnight, and every piece of copy said "ships overnight". Now:

  * standard $15 (2-5 business days, the default) or overnight $30, on WhatsApp
    and on the website alike, with no free threshold at either speed;
  * the speed is recorded on the order (Airtable `shipping`) and shown on the
    warehouse manifest — before this, nothing recorded it at all, so an overnight
    order could not be told from a standard one;
  * nothing promises overnight for a standard order.

TESTING. "Get rid of the every lot tested language. That's not true. We test on a
rolling basis." The §39 promise — every lot tested, nothing on sale until its
report is in — must not come back in anything a buyer reads: Lily's prompt, the
WhatsApp price list, the website source, the lab-results page, or the built site.

Run:  python3 -m pytest tests/test_us_shipping.py -q
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import pricing, shipping  # noqa: E402
from core.shipping import US_OVERNIGHT_USD, US_STANDARD_DAYS, US_STANDARD_USD  # noqa: E402

US, CHINA = pricing.WAREHOUSE_US, pricing.WAREHOUSE_CHINA


# ── the charge ───────────────────────────────────────────────────────────────

def test_the_two_us_speeds_are_15_and_30():
    assert (US_STANDARD_USD, US_OVERNIGHT_USD) == (15, 30)
    assert US_STANDARD_DAYS == "2-5 business days"


@pytest.mark.parametrize("given,speed,usd", [
    ("standard", "standard", 15),
    (None, "standard", 15),            # Lily left it blank: the default, never a surprise charge
    ("", "standard", 15),
    ("expedited", "overnight", 30),    # Lily's JSON word for the faster speed
    ("overnight", "overnight", 30),    # the website's word
    (" Overnight ", "overnight", 30),
    ("express", "standard", 15),       # unknown words are the default
])
def test_us_speed_and_charge(given, speed, usd):
    assert shipping.shipping_option(given, US) == speed
    # overnight REPLACES the $15 — it is not added on top of it
    assert shipping.shipping_quote(given, 250.0, warehouse=US) == usd


@pytest.mark.parametrize("speed,usd", [("standard", 15), ("expedited", 30)])
def test_no_free_threshold_at_either_us_speed(speed, usd):
    assert shipping.shipping_quote(speed, 5000.0, warehouse=US) == usd
    assert shipping.shipping_quote(speed, 5000.0, warehouse=US, free_threshold=False) == usd


def test_china_is_unchanged():
    assert shipping.shipping_quote("standard", 100.0) == 95
    assert shipping.shipping_quote("expedited", 100.0) == 235
    assert shipping.shipping_quote("standard", 1500.0) == 0
    assert shipping.shipping_quote("standard", 1500.0, free_threshold=False) == 95
    # only "expedited" was ever expedited from China — "overnight" is not a China word
    assert shipping.shipping_quote("overnight", 100.0) == 95
    assert shipping.shipping_option("expedited", CHINA) == "expedited"
    assert shipping.shipping_option("overnight", CHINA) == "standard"
    assert shipping.shipping_option(None, CHINA) == "standard"


# ── what Lily is told ────────────────────────────────────────────────────────

def test_lily_offers_both_us_speeds_and_never_overnight_for_standard():
    import agents.messaging_agent as ma
    p = ma._build_order_prompt(US)
    assert f"Standard: ${US_STANDARD_USD} flat, {US_STANDARD_DAYS}" in p
    assert f"Overnight: ${US_OVERNIGHT_USD} flat" in p
    assert "REPLACES" in p and "never promise overnight" in p
    assert '"expedited"\n  means overnight' in p
    assert f"standard ${US_STANDARD_USD}\n   ({US_STANDARD_DAYS}) or overnight ${US_OVERNIGHT_USD}" in p
    for stale in ("That is the only option", "no expedited upgrade", "$30 flat overnight, no choice",
                  "ships overnight", "$30 flat, overnight"):
        assert stale not in p, stale


def test_an_at_cost_buyer_hears_both_us_speeds():
    import agents.messaging_agent as ma
    p = ma._build_order_prompt(US, at_cost=True)
    assert f"${US_STANDARD_USD} standard or ${US_OVERNIGHT_USD} overnight from the US warehouse" in p


def _response(text: str):
    return SimpleNamespace(content=[SimpleNamespace(text=text)])


@pytest.mark.parametrize("said,speed,ship", [("standard", "standard", 15),
                                              ("expedited", "overnight", 30)])
def test_a_us_order_is_charged_and_recorded_at_the_agreed_speed(said, speed, ship):
    import agents.messaging_agent as ma
    phone = "+15550007771"
    ma._pending_payments.pop(phone, None)
    ma.set_warehouse(phone, US)
    placed = json.dumps({"action": "place", "warehouse": "us", "reply_message": "",
                         "line_items": [{"product": "Retatrutide", "spec": "10mg",
                                         "quantity_kits": 1}],
                         "shipping": said, "coin": "USDT"})
    try:
        with mock.patch.object(ma.claude, "create", return_value=_response(placed)), \
             mock.patch.object(ma, "airtable") as at, \
             mock.patch.object(ma, "_wallet_address", return_value="0xRECEIVING"), \
             mock.patch.object(ma, "_send_to_prospect"), \
             mock.patch("threading.Thread"):
            at.allocate_unique_amount.return_value = (999.01, 999.01)
            ma._handle_ordering(phone, [{"role": "user", "content": "yes please"}], None)
        # the charge is the RT10 US kit + the speed's price
        from core import catalog
        assert at.allocate_unique_amount.call_args.args[0] == catalog.get("RT10").us_kit_price + ship
        assert at.create_pending_order.call_args.kwargs["shipping"] == speed
    finally:
        ma._pending_payments.pop(phone, None)
        ma._warehouse.pop(phone, None)
        ma._lead_stage.pop(phone, None)


# ── the order record ─────────────────────────────────────────────────────────

def _client():
    from core.airtable_client import AirtableClient
    c = AirtableClient.__new__(AirtableClient)
    c.api = mock.Mock()
    orders, items = mock.Mock(), mock.Mock()
    orders.create.return_value = {"id": "recORDER"}
    c.table = lambda name: {"Orders": orders, "Order Items": items}[name]
    c._lot_field_ok = False
    return c, orders


_ITEM = [{"product": "Retatrutide", "spec": "10mg", "kits": 1, "sku": "RT10", "line_total": 250}]


def test_the_order_record_carries_the_speed():
    c, orders = _client()
    c.create_pending_order("recLEAD", "+1", _ITEM, 280.01, "USDT", 280.01, "NL-1", "W48",
                           "us", shipping="overnight")
    f = orders.create.call_args.args[0]
    assert (f["warehouse"], f["shipping"]) == ("us", "overnight")


def test_a_missing_shipping_column_never_loses_the_order_or_the_warehouse():
    c, orders = _client()
    orders.create.side_effect = [
        Exception('422 Client Error: {"type": "UNKNOWN_FIELD_NAME", '
                  '"message": "Unknown field name: \\"shipping\\""}'),
        {"id": "recORDER"}]
    c.create_pending_order("recLEAD", "+1", _ITEM, 265.01, "USDT", 265.01, "NL-2", "W48",
                           "us", shipping="standard")
    f = orders.create.call_args.args[0]
    assert "shipping" not in f and f["warehouse"] == "us"
    assert c._shipping_field_ok is False and c._warehouse_field_ok is True


def test_an_unnamed_unknown_field_drops_the_newest_column_first():
    c, orders = _client()
    orders.create.side_effect = [Exception("422 UNKNOWN_FIELD_NAME"), {"id": "recORDER"}]
    c.create_pending_order("recLEAD", "+1", _ITEM, 265.01, "USDT", 265.01, "NL-3", "W48",
                           "us", shipping="standard")
    assert orders.create.call_args.args[0]["warehouse"] == "us"


# ── the warehouse manifest ───────────────────────────────────────────────────

def _view(speed: str):
    from core.manifest import order_view
    order = {"id": "recO", "createdTime": "2026-11-29T00:00:00.000Z",
             "fields": {"order_ref": "NL-9", "ship_name": "Test Buyer", "shipping": speed}}
    fetch = lambda o: [{"fields": {"supplier_sku": "RT10", "product": "Retatrutide",
                                   "spec": "10mg", "kits": 1}}]
    return order_view(order, fetch)


def test_the_manifest_shows_overnight_loud_and_standard_quiet():
    from core import manifest_page as page
    card = lambda speed: page._card(_view(speed), page.TAB_LABEL, "tok")
    assert _view("overnight")["shipping"] == "overnight"
    assert "ship fast" in card("overnight") and "OVERNIGHT" in card("overnight")
    assert "EXPEDITED" in card("expedited")
    assert "Standard shipping" in card("standard") and "ship fast" not in card("standard")
    assert '<span class="ship' not in card("")    # older orders: nothing, not a guess


# ── the WhatsApp price list and the US sheet ─────────────────────────────────

def test_the_us_price_list_names_both_speeds():
    text = "\n".join(pricing.build_price_list_messages(US))
    assert f"${US_STANDARD_USD} standard ({US_STANDARD_DAYS}) or ${US_OVERNIGHT_USD} overnight" in text
    assert "$30 flat" not in text and "express shipping" not in text


def test_the_served_us_sheet_names_both_speeds():
    from openpyxl import load_workbook
    ws = load_workbook(ROOT / "static" / "price_list_us.xlsx").active
    assert ws["A2"].value == (f"US domestic stock  •  shipping ${US_STANDARD_USD} standard "
                              f"({US_STANDARD_DAYS}) or ${US_OVERNIGHT_USD} overnight")


# ── testing is on a rolling basis: the old promise must not come back ────────

# Phrases of the §39 promise, lower-cased. None is true under rolling testing.
_OLD_CLAIMS = ("every lot", "every new lot", "each tested lot", "every compound",
               "nothing goes on sale until", "nothing sells until", "nothing sells untested",
               "until its report is in", "until its test report", "tested before it goes on sale",
               "tested before they sell", "tested before sale", "tested first",
               "retested every", "only sell stock whose lot has passed",
               "new stock is being tested")


def _claims(text: str) -> list[str]:
    low = text.lower()
    return [c for c in _OLD_CLAIMS if c in low]


@pytest.mark.parametrize("warehouse", [CHINA, US])
@pytest.mark.parametrize("at_cost", [False, True])
def test_lilys_prompt_carries_no_every_lot_promise(warehouse, at_cost):
    import agents.messaging_agent as ma
    p = ma._build_order_prompt(warehouse, at_cost=at_cost)
    # the prompt NAMES the claim in order to forbid it; that sentence is not a claim
    p = p.replace("NEVER say that every lot or every batch is tested", "")
    assert _claims(p) == []
    assert "third-party testing on a rolling basis" in p


@pytest.mark.parametrize("available", [set(), {"RT10"}])
def test_the_stock_headers_carry_no_testing_promise(available):
    for wh in (CHINA, US):
        assert _claims(pricing.get_catalog_text(wh, available=available)) == []
        assert _claims("\n".join(pricing.build_price_list_messages(wh, available=available))) == []


SITE = ROOT / "website"


def _site_sources() -> list[Path]:
    # website/coa.html is the pre-redesign lab page: not a build input, and
    # static/_redirects sends /coa.html to /coa/ — website/coa/index.html, which the
    # */index.html glob picks up (a built page since §50; its list is in src/js/pages/coa.js).
    pages = [p for p in list(SITE.glob("*.html")) + list(SITE.glob("*/index.html"))
             if p.parent.name not in {"public", "static", "node_modules", ".preview-dist"}
             and p.name != "coa.html"]
    return pages + sorted((SITE / "src").rglob("*.js"))


def test_the_website_source_carries_no_every_lot_promise():
    found = {str(p.relative_to(SITE)): _claims(p.read_text(encoding="utf-8"))
             for p in _site_sources()}
    assert {k: v for k, v in found.items() if v} == {}


def test_the_built_site_carries_no_every_lot_promise():
    """website/public is what Cloudflare serves; a stale build would still say it."""
    built = list((SITE / "public").rglob("*.html")) + list((SITE / "public" / "assets").glob("*.js"))
    assert built, "website/public is empty — run the site build"
    found = {str(p.relative_to(SITE)): _claims(p.read_text(encoding="utf-8")) for p in built}
    assert {k: v for k, v in found.items() if v} == {}


# The old one-service copy, which promised overnight for EVERY US order. ("Overnight
# shipping" on its own is fine — it is the label of the overnight option.)
_OVERNIGHT_FOR_ALL = ("ships overnight", "shipped overnight", "ship overnight from",
                      "items ship overnight", "ship overnight for a flat",
                      "overnight shipping, ", "overnight shipping · ", "<b>overnight</b> shipping",
                      "<span>overnight shipping</span>", "overnight from us stock",
                      "(overnight) ·")


def test_nothing_on_the_site_promises_overnight_for_every_order():
    built = list((SITE / "public").rglob("*.html")) + list((SITE / "public" / "assets").glob("*.js"))
    found = {}
    for p in _site_sources() + built:
        low = p.read_text(encoding="utf-8").lower()
        hit = [c for c in _OVERNIGHT_FOR_ALL if c in low]
        if hit:
            found[str(p.relative_to(SITE))] = hit
    assert found == {}


def test_the_whatsapp_hand_off_names_the_speed():
    src = (SITE / "src" / "js" / "lib" / "whatsapp.js").read_text()
    assert "shipLabel(snap.ship)" in src and "(overnight) ·" not in src
