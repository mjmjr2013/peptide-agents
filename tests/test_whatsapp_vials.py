"""WhatsApp Lily takes single vials from the US warehouse — HANDOFF §49.

What these protect:
  1. THE US WAREHOUSE IS ACTUALLY SELECTED. Lily's "warehouse" answer is applied in
     _handle_ordering — from §31 (2026-09-03) to §49 nothing read it there, so every
     WhatsApp buyer was quoted from the China catalog — and the turn on which it changes
     is asked once more with that warehouse's catalog.
  2. THE WEBSITE'S AND THE US SHEET'S NAMES RESOLVE. A website cart reaches Lily as the
     site writes it ("GLP-3 RT 10 mg"); her US catalog uses the sheet's labels
     ("Wolverine (BPC-157/TB-500) 10mg total"). Both resolve to the right SKU — before
     §49 the Wolverine label plus "10mg" resolved to BPC-157.
  3. A SINGLE VIAL IS PRICED AS A VIAL: quantity_vials → the sheet's per-vial price, never
     a kit and never a fraction of one. China never sells one.
  4. A QUANTITY THAT IS NOT A WHOLE NUMBER IS REFUSED, never truncated.
  5. THE VIALS REACH EVERYONE WHO NEEDS THEM: the payment amount, the order record
     (Order Items: kits 0 + vials n), the manifest, the factory's label list, the weekly
     reports and the stock count — and the payout refuses to guess a box count for them.
  6. NO `vials` COLUMN, NO VIAL ORDER: a human takes it instead.
"""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import agents.messaging_agent as ma                                      # noqa: E402
from core import catalog, inventory, manifest, manifest_page, pricing   # noqa: E402
from core.price_sheets import US_ROWS                                    # noqa: E402
from core.shipping import US_OVERNIGHT_USD, US_STANDARD_USD              # noqa: E402

US, CHINA = "us", "china"
VIAL = {sku: vial for sku, _label, vial, _kit in US_ROWS}
KIT = {sku: kit for sku, _label, _vial, kit in US_ROWS}


def _response(payload: dict):
    return SimpleNamespace(content=[SimpleNamespace(text=json.dumps(payload))])


def _collect(warehouse, reply="ok"):
    return _response({"action": "collect", "warehouse": warehouse, "reply_message": reply})


@pytest.fixture
def phone():
    p = "+15550004848"
    stores = (ma._pending_payments, ma._warehouse, ma._lead_stage, ma._pending_handoffs)
    for d in stores:
        d.pop(p, None)
    yield p
    for d in stores:
        d.pop(p, None)


def _ask(phone, answers, said="hello"):
    """One ordering turn with the model's answers scripted; returns (reply, create mock)."""
    with mock.patch.object(ma.claude, "create", side_effect=answers) as create, \
         mock.patch.object(ma, "airtable"):
        reply = ma._handle_ordering(phone, [{"role": "user", "content": said}], None)
    return reply, create


# ── 1. The US warehouse is actually selected ─────────────────────────────────

def test_lilys_us_choice_is_applied_and_the_turn_asked_again_with_the_us_catalog(phone):
    reply, create = _ask(phone, [_collect("us", "written from the china catalog"),
                                 _collect("us", "written from the us catalog")],
                         said="Do you have US stock? I want single vials.")
    assert ma.get_warehouse(phone) == US
    assert reply == "written from the us catalog"
    assert create.call_count == 2
    first, second = (c.kwargs["system"] for c in create.call_args_list)
    assert "CHINA WAREHOUSE — price per kit" in first
    assert "US WAREHOUSE — one price at any quantity" not in first
    assert "US WAREHOUSE — one price at any quantity" in second
    assert "Per vial | Per kit (10 vials)" in second


def test_an_unchanged_warehouse_costs_one_call(phone):
    ma.set_warehouse(phone, US)
    _, create = _ask(phone, [_collect("us")])
    assert create.call_count == 1 and ma.get_warehouse(phone) == US


@pytest.mark.parametrize("said", [None, "", "mars", "USA"])
def test_a_missing_or_unknown_warehouse_keeps_the_earlier_choice(phone, said):
    ma.set_warehouse(phone, US)
    _, create = _ask(phone, [_collect(said)])
    assert create.call_count == 1 and ma.get_warehouse(phone) == US


def test_the_turn_is_asked_again_once_only(phone):
    """A second answer that flips back must not start a loop."""
    _, create = _ask(phone, [_collect("us"), _collect("china"), _collect("us")])
    assert create.call_count == 2
    assert ma.get_warehouse(phone) == US


def test_a_switch_back_to_china_is_applied_too(phone):
    ma.set_warehouse(phone, US)
    _, create = _ask(phone, [_collect("china"), _collect("china", "china prices")])
    assert create.call_count == 2 and ma.get_warehouse(phone) == CHINA


def test_the_qualifying_handler_no_longer_crashes_on_a_warehouse(phone):
    """The old setter lived here and read a `warehouse` that was never defined: any answer
    naming one raised UnboundLocalError."""
    answer = _response({"action": "continue", "warehouse": "us", "reply_message": "hi dear"})
    with mock.patch.object(ma.claude, "create", return_value=answer), \
         mock.patch.object(ma, "airtable"):
        assert ma._handle_qualifying(phone, [{"role": "user", "content": "hi"}], None, "") == "hi dear"


# ── 2. The website's names and the US sheet's labels resolve ─────────────────

def test_the_us_prompt_maps_the_websites_product_names():
    p = ma._build_order_prompt(US)
    assert "WEBSITE ORDERS" in p
    assert "- GLP-3 RT 10 mg = Retatrutide 10mg" in p
    assert "- Wolverine 10 mg = Wolverine (BPC-157/TB-500) 10mg total" in p
    assert "WEBSITE ORDERS" not in ma._build_order_prompt(CHINA)


def test_every_website_product_name_resolves_to_its_own_sku():
    data = json.loads(ma._SITE_CATALOG.read_text())
    wrong = [(p["name"], v["strength"], v["sku"], pricing.sku_for(p["name"], v["strength"]))
             for p in data["products"] for v in p["variants"]
             if pricing.sku_for(p["name"], v["strength"]) != v["sku"]]
    assert not wrong


@pytest.mark.parametrize("sku,label", [(r[0], r[1]) for r in US_ROWS])
def test_every_us_sheet_label_resolves_to_its_own_sku(sku, label):
    """Lily's US catalog shows these labels; she copies them into line_items."""
    import re
    from core.price_image import get_sku
    m = re.search(r"(\d+\s*(?:mg|mL)(?:\s*total)?)\s*$", label)
    product, dose = label[:m.start()].strip(), m.group(1)
    for spec in (dose, dose.replace(" total", "")):
        assert (pricing.sku_for(product, spec), get_sku(product, spec)) == (sku, sku), spec


@pytest.mark.parametrize("product,spec", [
    ("Wolverine (BPC-157/TB-500)", "10mg"),
    ("Wolverine (BPC-157/TB-500) 10mg total", "10mg"),     # the whole label, as the model wrote it
    ("Wolverine (BPC-157/TB-500) 10mg total", ""),
    ("Wolverine", "10mg/vial")])
def test_wolverine_is_never_priced_as_bpc157(product, spec):
    """Probed with the real model: it copied the label whole, the substring rule matched
    BPC-157, and the guardrail 'corrected' her right $55 a vial to BPC-157's $45."""
    items, _, unpriced = ma._validate_line_items(
        [{"product": product, "spec": spec, "quantity_vials": 3}], US)
    assert not unpriced
    assert (items[0]["sku"], items[0]["unit_price"]) == ("BB10", VIAL["BB10"])


def test_the_cjc_ipamorelin_label_is_the_blend_not_plain_cjc():
    items, _, _ = ma._validate_line_items(
        [{"product": "CJC-1295 (No DAC) / Ipamorelin 10mg total", "spec": "10mg",
          "quantity_kits": 1}], US)
    assert items[0]["sku"] == "CP10"


@pytest.mark.parametrize("product,spec", [("Retatrutide 10mg", "10mg"), ("Retatrutide 10mg", "10mg/vial"),
                                          ("Retatrutide", "10 mg per vial"), ("GLP-3 RT 10 mg", "")])
def test_a_line_is_recorded_as_the_sku_it_is_priced_as(product, spec):
    """'Retatrutide 10mg' was priced as RT10 and recorded with NO SKU — which the lot gate
    refuses as out of stock."""
    items, _, unpriced = ma._validate_line_items(
        [{"product": product, "spec": spec, "quantity_vials": 1}], US)
    assert not unpriced and items[0]["sku"] == "RT10"


def test_two_catalogs_naming_different_products_refuse_the_line(monkeypatch):
    monkeypatch.setattr(ma, "get_sku", lambda product, spec="": "BC10")
    items, _, unpriced = ma._validate_line_items(
        [{"product": "Retatrutide", "spec": "10mg", "quantity_kits": 1}], US)
    assert items == [] and "disagree" in unpriced[0]["reason"]


def test_no_catalog_name_contains_a_strength():
    """split_dose takes a strength out of a product name before matching. That is only
    safe because no real name contains one — if a product ever does, this says so."""
    import re
    from core import aliases
    from core.price_image import CATEGORIES
    names = {it["product"] for it in pricing.CATALOG}
    names |= {p for _c, rows in CATEGORIES for _code, p, _s, _ps in rows}
    names |= {label for label, _v in aliases._ALIAS_GROUPS}
    names |= {v for _l, vs in aliases._ALIAS_GROUPS for v in vs}
    assert [n for n in names if aliases.split_dose(n)[1]] == []
    assert not [n for n in names if re.search(r"\b\d+\s*(?:mg|ml|iu|mcg|g)\b", n, re.I)]


@pytest.mark.parametrize("text,want", [
    ("Wolverine (BPC-157/TB-500) 10mg total", ("Wolverine (BPC-157/TB-500)", "10mg")),
    ("Retatrutide 10 mg", ("Retatrutide", "10mg")),
    ("Bacteriostatic Water 10mL", ("Bacteriostatic Water", "10ml")),
    ("PT-141", ("PT-141", "")), ("5-Amino-1MQ", ("5-Amino-1MQ", "")),
    ("MIC (Lipo-C+B12)", ("MIC (Lipo-C+B12)", "")), ("GLOW 70", ("GLOW 70", ""))])
def test_split_dose_takes_out_a_strength_and_nothing_else(text, want):
    from core.aliases import split_dose
    assert split_dose(text) == want


def test_a_website_line_prices_under_the_websites_own_name():
    items, _, unpriced = ma._validate_line_items(
        [{"product": "GLP-3 RT", "spec": "10 mg", "quantity_vials": 2}], US)
    assert not unpriced
    assert [(i["sku"], i["vials"], i["line_total"]) for i in items] == [("RT10", 2, 2 * VIAL["RT10"])]


# ── 3. A single vial is priced as a vial ─────────────────────────────────────

def test_lilys_json_and_rules_carry_single_vials():
    p = ma._build_order_prompt(US)
    assert '"quantity_kits": 0, "quantity_vials": 0, "unit_price": 0' in p
    assert "never quantity_kits 0.3" in p
    assert '"single vial × N"' in p and '"kit of 10 × N"' in p
    assert "China never sells single vials" in p
    assert '{"product": "Retatrutide", "spec": "10mg"}, never {"product": "Retatrutide 10mg"}' in p


@pytest.mark.parametrize("sku", [r[0] for r in US_ROWS])
def test_a_single_vial_is_priced_at_the_sheets_vial_price(sku):
    it = catalog.get(sku)
    items, corrected, unpriced = ma._validate_line_items(
        [{"product": it.product, "spec": it.spec, "quantity_vials": 3, "unit_price": VIAL[sku]}], US)
    assert not unpriced and not corrected
    assert [(i["sku"], i["kits"], i["vials"], i["unit_price"], i["line_total"]) for i in items] == \
        [(sku, 0, 3, VIAL[sku], round(VIAL[sku] * 3, 2))]


def test_kits_and_vials_of_one_product_are_two_lines():
    items, corrected, _ = ma._validate_line_items([
        {"product": "Retatrutide", "spec": "10mg", "quantity_kits": 1, "unit_price": KIT["RT10"]},
        {"product": "Retatrutide", "spec": "10mg", "quantity_vials": 3, "unit_price": VIAL["RT10"]}], US)
    assert not corrected
    assert [(i["kits"], i["vials"], i["line_total"]) for i in items] == \
        [(1, 0, KIT["RT10"]), (0, 3, 3 * VIAL["RT10"])]


def test_one_line_carrying_both_is_split_and_not_flagged():
    items, corrected, unpriced = ma._validate_line_items(
        [{"product": "Retatrutide", "spec": "10mg", "quantity_kits": 1, "quantity_vials": 3,
          "unit_price": 999}], US)
    assert not corrected and not unpriced
    assert [(i["kits"], i["vials"]) for i in items] == [(1, 0), (0, 3)]


def test_china_never_sells_a_single_vial():
    items, _, unpriced = ma._validate_line_items(
        [{"product": "Retatrutide", "spec": "10mg", "quantity_vials": 2}], CHINA)
    assert items == []
    assert unpriced[0]["vials"] == 2 and "US warehouse" in unpriced[0]["reason"]


def test_a_china_only_product_has_no_us_vial_price():
    items, _, unpriced = ma._validate_line_items(
        [{"product": "AOD-9604", "spec": "5mg", "quantity_vials": 2}], US)
    assert items == [] and len(unpriced) == 1


def test_at_cost_a_vial_is_a_tenth_of_our_kit_cost_as_the_at_cost_table_says():
    cost = pricing.cost_for_sku("RT10")
    items, _, _ = ma._validate_line_items(
        [{"product": "Retatrutide", "spec": "10mg", "quantity_vials": 3}], US, at_cost=True)
    assert items[0]["unit_price"] == round(cost / 10, 2)
    assert f"${cost / 10:.2f}" in pricing.get_catalog_text(US, at_cost=True)


def test_a_vial_line_does_not_move_the_china_tier():
    """24 China kits plus single vials (refused) must not price as 25+ kits."""
    items, _, unpriced = ma._validate_line_items([
        {"product": "Retatrutide", "spec": "10mg", "quantity_kits": 24},
        {"product": "Retatrutide", "spec": "10mg", "quantity_vials": 10}], CHINA)
    assert items[0]["unit_price"] == pricing.price_for_sku("RT10", 24, CHINA)
    assert len(unpriced) == 1


# ── 4. A quantity that is not whole is refused, never truncated ──────────────

@pytest.mark.parametrize("field,value", [
    ("quantity_kits", 0.2), ("quantity_kits", 1.5), ("quantity_kits", "0.5"),
    ("quantity_kits", "two"), ("quantity_vials", 2.5), ("quantity_vials", "three")])
def test_a_quantity_that_is_not_whole_is_refused(field, value):
    items, _, unpriced = ma._validate_line_items(
        [{"product": "Retatrutide", "spec": "10mg", field: value}], US)
    assert items == [] and len(unpriced) == 1
    assert "whole number" in unpriced[0]["reason"]


@pytest.mark.parametrize("value", [None, "", 0, "0", -1, -2.5, False])
def test_no_quantity_is_still_just_no_line(value):
    assert ma._validate_line_items(
        [{"product": "Retatrutide", "spec": "10mg", "quantity_kits": value}], US) == ([], False, [])


def test_a_whole_number_written_as_text_still_counts():
    items, _, _ = ma._validate_line_items(
        [{"product": "Retatrutide", "spec": "10mg", "quantity_kits": "2", "quantity_vials": "3.0"}], US)
    assert [(i["kits"], i["vials"]) for i in items] == [(2, 0), (0, 3)]


# ── 5. Through the order: amount, record, replies ────────────────────────────

def _place(phone, payload, *answers, vials_missing=False):
    with mock.patch.object(ma.claude, "create",
                           side_effect=list(answers) or [_response(payload)]) as create, \
         mock.patch.object(ma, "airtable") as at, \
         mock.patch.object(ma, "_wallet_address", return_value="0xRECEIVING"), \
         mock.patch.object(ma, "_send_to_prospect"), \
         mock.patch.object(ma, "_notify_operators") as ops, \
         mock.patch("threading.Thread"):
        at.vials_field_missing.return_value = vials_missing
        at._vials_field_ok = True
        at.allocate_unique_amount.side_effect = lambda total, coin, **k: (total + 0.01, total + 0.01)
        at.create_pending_order.return_value = {"id": "recORDER"}
        reply = ma._handle_ordering(phone, [{"role": "user", "content": "USDT please"}], None)
    return reply, at, ops, create


def _vial_order(product="GLP-3 RT", spec="10 mg", vials=2, unit=50, shipping="standard"):
    return {"action": "place", "warehouse": "us", "reply_message": "",
            "line_items": [{"product": product, "spec": spec, "quantity_vials": vials,
                            "unit_price": unit}],
            "shipping": shipping, "coin": "USDT"}


def test_a_website_vial_cart_is_charged_and_recorded_as_vials(phone):
    ma.set_warehouse(phone, US)
    _, at, _, _ = _place(phone, _vial_order())
    assert at.allocate_unique_amount.call_args.args[0] == 2 * VIAL["RT10"] + US_STANDARD_USD
    args = at.create_pending_order.call_args.args
    assert [(i["sku"], i["kits"], i["vials"], i["line_total"]) for i in args[2]] == \
        [("RT10", 0, 2, 2 * VIAL["RT10"])]
    assert args[8] == US


def test_kits_and_vials_on_one_order_add_up(phone):
    ma.set_warehouse(phone, US)
    order = _vial_order(product="BPC-157", spec="10mg", vials=3, unit=45, shipping="expedited")
    order["line_items"].insert(0, {"product": "Retatrutide", "spec": "10mg", "quantity_kits": 1,
                                   "unit_price": 175})
    _, at, _, _ = _place(phone, order)
    assert at.allocate_unique_amount.call_args.args[0] == \
        KIT["RT10"] + 3 * VIAL["BC10"] + US_OVERNIGHT_USD
    assert at.create_pending_order.call_args.kwargs["shipping"] == "overnight"


def test_the_first_us_turn_is_placed_at_us_prices(phone):
    """The buyer's first message names the US; the code still held China. The re-asked
    turn places the order at US vial prices, recorded as a US order."""
    placed = _response(_vial_order())
    _, at, _, create = _place(phone, None, placed, placed)
    assert create.call_count == 2
    assert at.allocate_unique_amount.call_args.args[0] == 2 * VIAL["RT10"] + US_STANDARD_USD
    assert at.create_pending_order.call_args.args[8] == US


def test_a_wrong_vial_price_is_restated_per_vial(phone):
    ma.set_warehouse(phone, US)
    payload = dict(_vial_order(product="Retatrutide", spec="10mg", unit=45), action="confirm")
    reply, at, _, _ = _place(phone, payload)
    assert "2x Retatrutide 10mg at $50/vial" in reply
    assert not at.create_pending_order.called


def test_a_china_vial_order_goes_to_a_human_and_says_why(phone):
    ma.set_warehouse(phone, CHINA)
    reply, at, ops, _ = _place(phone, dict(_vial_order(product="Retatrutide", spec="10mg"),
                                           warehouse="china"))
    assert not at.create_pending_order.called
    assert ma.get_stage(phone) == "manual" and "boss" in reply
    alert = ops.call_args.args[0]
    assert alert.startswith("LARGE ORDER — 2 single vials Retatrutide 10mg")
    assert "single vials are sold only from the US warehouse" in alert


# ── 6. No `vials` column, no vial order ──────────────────────────────────────

def test_no_vials_column_means_a_human_takes_the_vial_order(phone, monkeypatch):
    monkeypatch.setitem(ma._vials_column, "ok", False)
    ma.set_warehouse(phone, US)
    reply, at, ops, _ = _place(phone, _vial_order(), vials_missing=True)
    assert not at.create_pending_order.called and not at.allocate_unique_amount.called
    assert ma.get_stage(phone) == "manual" and "boss" in reply
    assert "no 'vials' column" in ops.call_args.args[0]


def test_a_kit_order_never_waits_on_the_vials_column(phone, monkeypatch):
    monkeypatch.setitem(ma._vials_column, "ok", False)
    ma.set_warehouse(phone, US)
    kits = {"action": "place", "warehouse": "us", "reply_message": "", "shipping": "standard",
            "coin": "USDT", "line_items": [{"product": "Retatrutide", "spec": "10mg",
                                            "quantity_kits": 1}]}
    _, at, _, _ = _place(phone, kits, vials_missing=True)
    assert at.create_pending_order.called
    assert not at.vials_field_missing.called


def _fake_airtable(monkeypatch, missing=False, field_ok=True):
    fake = mock.Mock(_vials_field_ok=field_ok)
    fake.vials_field_missing.return_value = missing
    monkeypatch.setattr(ma, "airtable", fake)
    monkeypatch.setitem(ma._vials_column, "ok", False)
    monkeypatch.setitem(ma._vials_column, "checked_at", 0.0)
    return fake


def test_a_present_column_is_read_once(monkeypatch):
    fake = _fake_airtable(monkeypatch)
    assert ma._vials_column_ok() and ma._vials_column_ok()
    assert fake.vials_field_missing.call_count == 1


def test_a_missing_column_is_asked_again_after_ten_minutes(monkeypatch):
    fake = _fake_airtable(monkeypatch, missing=True)
    assert ma._vials_column_ok() is False and ma._vials_column_ok() is False
    assert fake.vials_field_missing.call_count == 1
    fake.vials_field_missing.return_value = False
    ma._vials_column["checked_at"] -= ma._VIALS_RECHECK_S + 1
    assert ma._vials_column_ok() is True


def test_a_failed_read_is_not_an_answer(monkeypatch):
    fake = _fake_airtable(monkeypatch)
    fake.vials_field_missing.side_effect = RuntimeError("airtable 503")
    assert ma._vials_column_ok() is False
    fake.vials_field_missing.side_effect = None
    assert ma._vials_column_ok() is True


def test_a_write_that_found_the_column_gone_wins(monkeypatch):
    fake = _fake_airtable(monkeypatch, field_ok=False)
    assert ma._vials_column_ok() is False
    assert not fake.vials_field_missing.called


# ── The order record (Order Items: kits 0 + vials n) ─────────────────────────

def _client():
    from core.airtable_client import AirtableClient
    c = AirtableClient.__new__(AirtableClient)
    c.api = mock.Mock()
    orders, items = mock.Mock(), mock.Mock()
    orders.create.return_value = {"id": "recORDER"}
    c.table = lambda name: {"Orders": orders, "Order Items": items}[name]
    c._lot_field_ok = False
    return c, orders, items


_LINES = [{"product": "Retatrutide", "spec": "10mg", "kits": 1, "vials": 0, "sku": "RT10",
           "line_total": 175.0},
          {"product": "BPC-157", "spec": "10mg", "kits": 0, "vials": 3, "sku": "BC10",
           "line_total": 135.0}]


def test_a_vial_line_is_recorded_as_kits_0_plus_a_vials_count():
    c, orders, items = _client()
    c.create_pending_order("recLEAD", "+1", _LINES, 325.01, "USDT", 325.01, "NL-V", "W48",
                           "us", shipping="standard")
    assert orders.create.call_args.args[0]["product"] == \
        "1x Retatrutide 10mg, 3 single vials BPC-157 10mg"
    kit_row, vial_row = (cl.args[0] for cl in items.create.call_args_list)
    assert kit_row["kits"] == 1 and "vials" not in kit_row
    assert (vial_row["kits"], vial_row["vials"]) == (0, 3)
    assert vial_row["item"] == "NL-V · BPC-157 10mg · 3 single vials"


def test_the_column_check_is_a_read_of_that_one_field():
    c, _, items = _client()
    items.all.return_value = []
    assert c.vials_field_missing() is False
    items.all.assert_called_once_with(fields=["vials"], max_records=1)
    items.all.side_effect = Exception('422 {"type": "UNKNOWN_FIELD_NAME", '
                                      '"message": "Unknown field name: \\"vials\\""}')
    assert c.vials_field_missing() is True
    items.all.side_effect = Exception("503 Service Unavailable")
    with pytest.raises(RuntimeError):
        c.vials_field_missing()
    assert not items.create.called and not items.update.called


# ── Downstream: manifest, factory labels, payout, weekly reports, stock ─────

def _rec(sku, product, spec, kits=0, vials=None):
    f = {"supplier_sku": sku, "product": product, "spec": spec, "kits": kits}
    if vials is not None:
        f["vials"] = vials
    return {"fields": f}


_ORDER = {"id": "recV1", "fields": {"order_ref": "NL-V1", "ship_name": "Jane Doe",
                                    "address_line1": "1 Main St", "city": "Austin",
                                    "state_province": "TX", "postal_code": "78701",
                                    "country": "USA", "ship_phone": "+15125550100"}}


def test_the_manifest_lists_a_vial_only_order_as_one_package_of_vials():
    v = manifest.order_view(_ORDER, lambda o: [_rec("RT10", "Retatrutide", "10mg", vials=2)])
    assert v["package_count"] == 1 and v["vials"] == 2
    (row,) = v["packages"][0]["rows"]
    assert (row["sku"], row["kits"], row["vials"]) == ("RT10", 0, 2)
    page = manifest_page.render([v], [], "tok")
    assert "2 vials" in page and "2 single vials" in page and "0 kits" not in page


def test_the_manifest_packs_vials_with_the_kits():
    v = manifest.order_view(_ORDER, lambda o: [_rec("RT10", "Retatrutide", "10mg", kits=1),
                                               _rec("BC10", "BPC-157", "10mg", vials=3)])
    assert v["package_count"] == 1
    assert [(r["sku"], r["kits"], r["vials"]) for r in v["packages"][0]["rows"]] == \
        [("RT10", 1, 0), ("BC10", 0, 3)]
    assert "1 kit + 3 single vials" in manifest_page.render([v], [], "tok")


def test_the_factory_label_list_leaves_single_vials_out(monkeypatch):
    """Single vials come off US shelf stock, which arrived already labelled (§33i printed
    USSTOCK26's 870), so they ask the factory for nothing — and no "0 labels" row."""
    from agents import warehouse_payout as wp
    from tools import send_sticker_list as ssl
    fake = mock.Mock()
    fake.get_orders_needing_stickers.return_value = [_ORDER]
    fake.get_items_for_order.return_value = [_rec("RT10", "Retatrutide", "10mg", kits=1),
                                             _rec("BC10", "BPC-157", "10mg", vials=3),
                                             _rec("RT10", "Retatrutide", "10mg", vials=2)]
    monkeypatch.setattr(ssl, "airtable", fake)
    monkeypatch.setattr(wp, "airtable", fake)
    ids, rows = ssl._current_label_needs()
    assert ids == ["recV1"]
    assert {r["sku"]: r["vials"] for r in rows} == {"RT10": 10}


def test_the_payout_lists_a_vial_order_for_a_human_instead_of_paying_it_at_zero(monkeypatch):
    from agents import warehouse_payout as wp
    from core import warehouse_fees
    fake = mock.Mock()
    fake.get_items_for_order.return_value = [_rec("RT10", "Retatrutide", "10mg", vials=2)]
    monkeypatch.setattr(wp, "airtable", fake)
    items, problems = wp._order_items(_ORDER)
    assert items == [] and any("2 single vials" in p for p in problems)
    batch = warehouse_fees.fee_for_batch([{"id": "r1", "ref": "NL-V1", "items": items,
                                           "problems": problems}])
    assert batch["orders"] == 0 and batch["total_usd"] == 0.0
    assert "pay this order by hand" in batch["skipped"][0]["reason"]


def test_a_kit_order_is_paid_exactly_as_before(monkeypatch):
    from agents import warehouse_payout as wp
    fake = mock.Mock()
    fake.get_items_for_order.return_value = [_rec("RT10", "Retatrutide", "10mg", kits=2)]
    monkeypatch.setattr(wp, "airtable", fake)
    items, problems = wp._order_items(_ORDER)
    assert (items, problems) == (
        [{"sku": "RT10", "product": "Retatrutide", "spec": "10mg", "kits": 2}], [])


def test_the_weekly_reports_name_single_vials(monkeypatch):
    from openpyxl import load_workbook
    from agents import weekly_report as wr
    fake = mock.Mock()
    fake.get_items_for_order.return_value = [_rec("RT10", "Retatrutide", "10mg", kits=1),
                                             _rec("BC10", "BPC-157", "10mg", vials=3)]
    monkeypatch.setattr(wr, "airtable", fake)
    text = "\n".join(wr.build_warehouse_whatsapp([_ORDER], "today"))
    assert "• 1x Retatrutide 10mg" in text and "• 3 single vials BPC-157 10mg" in text
    assert "0x" not in text
    sheet = list(load_workbook(io.BytesIO(wr.build_supplier_bulk([_ORDER], "w"))).active.values)
    assert sheet[1] == ("SKU", "Product", "Spec", "Total Kits", "Single Vials")
    assert ("BC10", "BPC-157", "10mg", 0, 3) in sheet and ("RT10", "Retatrutide", "10mg", 1, 0) in sheet
    assert sheet[-1] == (None, None, "TOTAL KITS", 1, 3)
    xlsx = list(load_workbook(io.BytesIO(wr.build_warehouse_manifest([_ORDER], "w"))).active.values)
    assert xlsx[2][4] == "1x Retatrutide 10mg; 3 single vials BPC-157 10mg"


def test_a_week_without_vials_keeps_the_supplier_sheet_as_it_was(monkeypatch):
    from openpyxl import load_workbook
    from agents import weekly_report as wr
    fake = mock.Mock()
    fake.get_items_for_order.return_value = [_rec("RT10", "Retatrutide", "10mg", kits=2)]
    monkeypatch.setattr(wr, "airtable", fake)
    sheet = list(load_workbook(io.BytesIO(wr.build_supplier_bulk([_ORDER], "w"))).active.values)
    assert sheet[1] == ("SKU", "Product", "Spec", "Total Kits")
    assert sheet[-1] == (None, None, "TOTAL KITS", 2)


def test_the_stock_count_takes_a_vial_line_as_its_vials():
    assert inventory.vials_for_item({"kits": 0, "vials": 3}) == 3
    assert inventory.vials_for_item({"kits": 2, "vials": 0}) == 20     # a kit line, never 0
    assert inventory.order_lines([_rec("BC10", "BPC-157", "10mg", vials=3),
                                  _rec("RT10", "Retatrutide", "10mg", kits=1)]) == [
        {"sku": "BC10", "vials": 3, "lots": []}, {"sku": "RT10", "vials": 10, "lots": []}]


# ── Operator alerts name vials ───────────────────────────────────────────────

def test_the_operator_alert_and_status_name_single_vials(phone):
    with mock.patch.object(ma, "_notify_operators") as ops:
        ma._enter_manual_mode(phone, "Retatrutide", "10mg", 0, [{"role": "user", "content": "x"}],
                              vials=2, reason="because")
    assert ops.call_args.args[0].startswith(
        "LARGE ORDER — 2 single vials Retatrutide 10mg\nWhy it needs you: because\n")
    with mock.patch.object(ma, "_is_operator", return_value=True):
        assert "2 single vials Retatrutide 10mg" in ma._handle_operator("+1999", "status")


# ── With the lot gate and the §47 quantity check on ──────────────────────────
# Until §49 none of this could run for a WhatsApp buyer: the warehouse never
# switched to the US, so §47's check (US lots only) was dormant on WhatsApp.

@pytest.fixture
def us_lots(monkeypatch):
    """The gate ON over a fake Lots table holding the given US rows."""
    import copy
    from core import stock
    rows: list[dict] = []
    monkeypatch.setattr(stock, "gate_enabled", lambda: True)
    monkeypatch.setattr(stock, "_read_airtable", lambda: copy.deepcopy(rows))
    stock._reset_for_tests()

    def set_rows(*lots):
        rows[:] = [{"id": f"rec{n}", "fields": {
            "lot": f"L-{sku}", "sku": sku, "warehouse": "US", "status": "released",
            "received": "2026-11-01", "coa_url": "https://lab.example/report.pdf",
            **({"vials_remaining": left} if left is not None else {})}}
            for n, (sku, left) in enumerate(lots)]
        stock.refresh(force=True)
    yield set_rows
    stock._reset_for_tests()


def _lines(*lines):
    return [{"product": p, "spec": s, **({"quantity_vials": n} if unit == "vial" else
                                         {"quantity_kits": n})} for p, s, unit, n in lines]


def _gated_place(phone, *lines, action="place"):
    payload = {"action": action, "warehouse": "us", "reply_message": "OK dear",
               "line_items": _lines(*lines), "shipping": "standard", "coin": "USDT"}
    ma.set_warehouse(phone, US)
    return _place(phone, payload)


def test_a_vial_order_bigger_than_the_lot_is_told_what_is_left(phone, us_lots):
    us_lots(("RT10", 3))
    reply, at, ops, _ = _gated_place(phone, ("Retatrutide", "10mg", "vial", 5))
    assert reply == ("So sorry dear 🙏 we only have 3 single vials of Retatrutide 10mg left "
                     "right now. Would you like to take what we have, dear?")
    assert not at.create_pending_order.called and not ops.called


def test_kits_and_vials_of_one_product_count_together_against_the_lot(phone, us_lots):
    us_lots(("RT10", 12))
    reply, at, _, _ = _gated_place(phone, ("Retatrutide", "10mg", "kit", 1),
                                   ("Retatrutide", "10mg", "vial", 3))
    assert "we only have 1 kit and 2 single vials of Retatrutide 10mg left" in reply
    assert not at.create_pending_order.called


def test_a_vial_order_that_fits_the_lot_is_placed(phone, us_lots):
    us_lots(("RT10", 12))
    _, at, _, _ = _gated_place(phone, ("Retatrutide", "10mg", "kit", 1),
                               ("Retatrutide", "10mg", "vial", 2))
    items = at.create_pending_order.call_args.args[2]
    assert [(i["sku"], i["kits"], i["vials"]) for i in items] == [("RT10", 1, 0), ("RT10", 0, 2)]


def test_a_strength_in_the_product_name_is_still_in_stock(phone, us_lots):
    """'Retatrutide 10mg' used to be recorded with no SKU — and a line with no SKU is
    out of stock to the lot gate, so the model's most natural spelling was refused."""
    us_lots(("RT10", None))
    _, at, _, _ = _gated_place(phone, ("Retatrutide 10mg", "10mg/vial", "vial", 2))
    assert at.create_pending_order.call_args.args[2][0]["sku"] == "RT10"


def test_a_first_us_turn_is_checked_against_us_stock(phone, us_lots):
    """The code held China when the turn began; the order is checked and placed at the US."""
    us_lots(("RT10", None))
    placed = _response(_vial_order())
    _, at, _, create = _place(phone, None, placed, placed)
    assert create.call_count == 2 and at.create_pending_order.call_args.args[8] == US


# ── The field tool ───────────────────────────────────────────────────────────

def _items_schema(*fields):
    return {"tables": [{"id": "tOI", "name": "Order Items",
                        "fields": [{"name": f, "type": "number"} for f in fields]}]}


def test_the_field_tool_check_is_read_only(monkeypatch, capsys):
    import tools.add_order_item_vials_field as tool
    calls = []
    monkeypatch.setattr(tool, "_req", lambda m, p, b=None: calls.append(m) or _items_schema("kits"))
    assert tool.main(["--check"]) == 2 and calls == ["GET"]
    assert "Order Items.vials: MISSING" in capsys.readouterr().out


def test_the_field_tool_creates_the_field_once(monkeypatch):
    import tools.add_order_item_vials_field as tool
    calls = []
    monkeypatch.setattr(tool, "_req", lambda m, p, b=None: calls.append((m, p, b)) or _items_schema("kits"))
    assert tool.main([]) == 0
    assert [c for c in calls if c[0] == "POST"] == [("POST", "/tables/tOI/fields", tool.FIELD)]
    assert (tool.FIELD["name"], tool.FIELD["type"], tool.FIELD["options"]) == \
        ("vials", "number", {"precision": 0})
    calls.clear()
    monkeypatch.setattr(tool, "_req", lambda m, p, b=None: calls.append((m, p, b)) or
                        _items_schema("kits", "vials"))
    assert tool.main([]) == 0 and [c[0] for c in calls] == ["GET"]     # already there: nothing written
