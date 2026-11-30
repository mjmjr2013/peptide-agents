"""HANDOFF §47 — quantity at quote time.

§46 made the US count real: a PAID order takes its vials off its lot. But quoting
still only asked "is a lot released?", so a buyer could be quoted, and could pay
for, 3 kits with 1 kit left, and the payment set off the OVERSOLD email. These
tests pin the check that closes that: at confirm/place an order for more vials
than a product's counted US lots hold is refused with what is left. The answer
comes from the same plan() the payment-time count runs, so the two cannot
disagree. Unpaid quotes hold nothing (Jordan: first to pay gets it).
"""
from __future__ import annotations

import copy
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import inventory, stock  # noqa: E402

REPORT = "https://lab.example/report.pdf"
US = "us"


def lot(rid, name, sku, left=None, kits=None, wh="US", status="released", report=True,
        received="2026-11-01"):
    f = {"lot": name, "sku": sku, "warehouse": wh, "status": status, "received": received}
    if report:
        f["coa_url"] = REPORT
    if left is not None:
        f["vials_remaining"] = left
    if kits is not None:
        f["kits_received"] = kits
    return {"id": rid, "fields": f}


@pytest.fixture
def lots(monkeypatch):
    """The gate ON over a fake Lots table. Returns a setter, which also counts reads."""
    rows: list[dict] = []
    reads: list[int] = []

    def read():
        reads.append(1)
        return copy.deepcopy(rows)
    monkeypatch.setattr(stock, "gate_enabled", lambda: True)
    monkeypatch.setattr(stock, "_read_airtable", read)
    stock._reset_for_tests()

    def set_rows(new):
        rows[:] = new
        stock.refresh(force=True)
    set_rows.reads = reads
    return set_rows


def want(*pairs):
    return [{"sku": sku, "vials": vials} for sku, vials in pairs]


# ── The rule ─────────────────────────────────────────────────────────────────

def test_an_order_within_the_count_passes(lots):
    lots([lot("r1", "L-1", "RT10", left=30)])
    assert inventory.shortfalls(want(("RT10", 30)), US) == []


def test_more_than_is_left_is_refused_with_what_is_left(lots):
    lots([lot("r1", "L-1", "RT10", left=10)])
    assert inventory.shortfalls(want(("RT10", 30)), US) == [
        {"sku": "RT10", "wanted": 30, "left": 10}]


def test_two_lines_of_one_product_count_together(lots):
    lots([lot("r1", "L-1", "RT10", left=30)])
    assert inventory.shortfalls(want(("RT10", 20), ("rt10", 20)), US) == [
        {"sku": "RT10", "wanted": 40, "left": 30}]


def test_every_released_us_lot_of_the_product_counts(lots):
    lots([lot("r1", "L-OLD", "RT10", left=15), lot("r2", "L-NEW", "RT10", kits=2)])
    assert inventory.shortfalls(want(("RT10", 35)), US) == []
    assert inventory.shortfalls(want(("RT10", 40)), US) == [
        {"sku": "RT10", "wanted": 40, "left": 35}]


def test_lots_that_are_not_on_sale_add_nothing(lots):
    lots([lot("r1", "L-1", "RT10", left=10),
          lot("r2", "L-TESTING", "RT10", left=500, status="testing"),
          lot("r3", "L-SOLD", "RT10", left=500, status="sold out"),
          lot("r4", "L-NOREPORT", "RT10", left=500, report=False),
          lot("r5", "C-1", "RT10", left=500, wh="China")])
    assert inventory.shortfalls(want(("RT10", 20)), US) == [
        {"sku": "RT10", "wanted": 20, "left": 10}]


def test_an_uncounted_released_lot_means_no_limit(lots):
    lots([lot("r1", "L-COUNTED", "RT10", left=10), lot("r2", "L-UNCOUNTED", "RT10")])
    assert inventory.shortfalls(want(("RT10", 10_000)), US) == []


def test_only_the_short_product_is_named(lots):
    lots([lot("r1", "L-1", "RT10", left=10), lot("r2", "L-2", "BC10", left=50),
          lot("r3", "L-3", "TR10", left=5)])
    assert inventory.shortfalls(want(("TR10", 10), ("RT10", 20), ("BC10", 20)), US) == [
        {"sku": "TR10", "wanted": 10, "left": 5}, {"sku": "RT10", "wanted": 20, "left": 10}]


def test_single_vials_are_counted_as_vials(lots):
    lots([lot("r1", "L-1", "RT10", left=4)])
    assert inventory.shortfalls(want(("RT10", 4)), US) == []
    assert inventory.shortfalls(want(("RT10", 5)), US) == [{"sku": "RT10", "wanted": 5, "left": 4}]


@pytest.mark.parametrize("bad", [None, 0, -10, "ten", True])
def test_lines_with_no_vials_or_no_sku_are_ignored(lots, bad):
    lots([lot("r1", "L-1", "RT10", left=10)])
    assert inventory.shortfalls([{"sku": "RT10", "vials": bad}, {"sku": "", "vials": 50},
                                 {"vials": 50}, None], US) == []


# ── When there is no cap ─────────────────────────────────────────────────────

def test_china_is_never_capped(lots):
    lots([lot("r1", "C-1", "RT10", left=1, wh="China")])
    assert inventory.shortfalls(want(("RT10", 10_000)), "china") == []


def test_lot_gate_off_means_no_cap(monkeypatch):
    monkeypatch.setattr(stock, "gate_enabled", lambda: False)
    monkeypatch.setattr(stock, "_read_airtable", lambda: pytest.fail("read Airtable"))
    assert inventory.shortfalls(want(("RT10", 10_000)), US) == []


def test_stock_cap_off_is_an_escape_hatch(lots, monkeypatch):
    from config import settings
    lots([lot("r1", "L-1", "RT10", left=10)])
    monkeypatch.setattr(settings, "stock_cap", False)
    assert inventory.shortfalls(want(("RT10", 10_000)), US) == []
    monkeypatch.setattr(settings, "stock_cap", True)
    assert inventory.shortfalls(want(("RT10", 10_000)), US) != []


def test_no_usable_read_is_left_to_the_gate_which_refuses_everything(monkeypatch):
    def down():
        raise OSError("Airtable is down")
    monkeypatch.setattr(stock, "gate_enabled", lambda: True)
    monkeypatch.setattr(stock, "_read_airtable", down)
    stock._reset_for_tests()
    assert inventory.shortfalls(want(("RT10", 10)), US) == []
    assert stock.available_skus(US) == set()          # ...because nothing is on sale at all


# ── Cost and freshness ───────────────────────────────────────────────────────

def test_a_quote_costs_no_airtable_read(lots):
    lots([lot("r1", "L-1", "RT10", left=10)])
    before = len(lots.reads)
    for _ in range(5):
        inventory.shortfalls(want(("RT10", 20)), US)
    assert len(lots.reads) == before


class _Table:
    def __init__(self, name, rows, log):
        self.name, self.log = name, log
        self.rows = {r["id"]: copy.deepcopy(r) for r in rows}

    def all(self, formula=None, **_):
        self.log.append((self.name, "all"))
        rows = list(self.rows.values())
        if formula and "RECORD_ID()" in formula:
            ids = set(re.findall(r"RECORD_ID\(\)='(\w+)'", formula))
            rows = [r for r in rows if r["id"] in ids]
        return copy.deepcopy(rows)

    def get(self, rid):
        return copy.deepcopy(self.rows[rid])

    def update(self, rid, fields):
        self.rows[rid]["fields"].update(fields)

    def batch_update(self, records):
        for r in records:
            self.rows[r["id"]]["fields"].update(r["fields"])


def _paying(monkeypatch, lot_records, lines):
    """Counting and the gate ON over fake tables holding one PAID US order made of
    `lines` ([{sku, vials}]). Returns (fake airtable, call log)."""
    log: list = []
    lots_t = _Table("Lots", lot_records, log)
    item_rows = [{"id": f"recI{n}",
                  "fields": {"supplier_sku": ln["sku"],
                             **{k: ln[k] for k in ("kits", "vials") if k in ln}}}
                 for n, ln in enumerate(lines)]
    orders = _Table("Orders", [{"id": "recO1",
                                "createdTime": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                "fields": {"order_ref": "NL-1", "payment_status": "paid",
                                           "warehouse": "us",
                                           "Order Items": [r["id"] for r in item_rows]}}], log)
    items = _Table("Order Items", item_rows, log)
    fake = SimpleNamespace(orders=orders, order_items=items,
                           table=lambda n: {"Lots": lots_t, "Orders": orders}[n])
    monkeypatch.setattr(stock, "gate_enabled", lambda: True)
    monkeypatch.setattr(inventory, "enabled", lambda: True)
    monkeypatch.setattr(inventory, "_airtable", lambda: fake)
    monkeypatch.setattr(inventory, "_email", lambda alert: None)
    monkeypatch.setattr(stock, "_read_airtable", lambda: lots_t.all())
    stock._reset_for_tests()
    return fake, log


@pytest.mark.parametrize("lines", [
    want(("RT10", 17)),                      # exactly what is left: 7 + 10
    want(("RT10", 18)),                      # one vial over
    want(("RT10", 10), ("RT10", 10)),        # two lines of one product
    want(("TR10", 999)),                     # an uncounted lot: no limit
    want(("BC10", 3), ("RT10", 5)),
    want(("BC10", 4), ("RT10", 30)),         # two products short
])
def test_refused_now_exactly_when_it_would_be_oversold_if_paid(monkeypatch, lines):
    """The promise of §47: whatever the quote check says is what the payment-time
    count does. Ask first, then really pay the order and read its stock record."""
    fake, _ = _paying(monkeypatch, [lot("r1", "L-A", "RT10", left=7, received="2026-10-01"),
                                    lot("r2", "L-B", "RT10", kits=1),
                                    lot("r3", "L-C", "TR10"), lot("r4", "L-D", "BC10", left=3)],
                      lines)
    said = {s["sku"]: s["wanted"] - s["left"] for s in inventory.shortfalls(lines, US)}
    assert inventory.take_for_order("recO1")["status"] == "taken"
    record = fake.orders.rows["recO1"]["fields"]["stock_taken"]
    oversold: dict[str, int] = {}
    for m in re.finditer(r"^(\w+) −\d+ vials:.*SHORT (\d+)", record, re.M):
        oversold[m.group(1)] = oversold.get(m.group(1), 0) + int(m.group(2))
    assert said == oversold


def test_a_paid_order_is_off_the_very_next_quote_with_no_extra_read(monkeypatch):
    """Lot of 30 vials. A buyer pays for 2 kits; the count takes 20 off. The next
    buyer asking for 2 kits is told 1 kit is left, from the read the count made."""
    _, log = _paying(monkeypatch, [lot("rL", "L-1", "RT10", left=30)], want(("RT10", 20)))
    assert inventory.shortfalls(want(("RT10", 20)), US) == []      # 30 left: 2 kits fit
    assert inventory.take_for_order("recO1")["status"] == "taken"
    reads = sum(1 for t, _ in log if t == "Lots")
    assert inventory.shortfalls(want(("RT10", 20)), US) == [{"sku": "RT10", "wanted": 20, "left": 10}]
    assert sum(1 for t, _ in log if t == "Lots") == reads          # no extra read


# ── What is said ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("vials,text", [(30, "3 kits"), (10, "1 kit"), (1, "1 single vial"),
                                        (5, "5 single vials"), (25, "2 kits and 5 single vials"),
                                        (11, "1 kit and 1 single vial"), (0, "none")])
def test_what_is_left_is_said_in_kits_and_single_vials(vials, text):
    assert inventory.left_text(vials) == text


def _response(text):
    return SimpleNamespace(content=[SimpleNamespace(text=text)])


def _order(action, *lines, coin="USDT"):
    return json.dumps({"action": action, "warehouse": "us", "reply_message": "OK dear",
                       "line_items": [{"product": p, "spec": s, "quantity_kits": k}
                                      for p, s, k in lines],
                       "shipping": "standard", "coin": coin})


def _lily(action, *lines):
    """Run one ordering turn for a US buyer. Returns (reply, airtable mock, manual mock)."""
    import agents.messaging_agent as ma
    phone = "+15550004747"
    ma._pending_payments.pop(phone, None)
    ma.set_warehouse(phone, US)
    try:
        with mock.patch.object(ma.claude, "create", return_value=_response(_order(action, *lines))), \
             mock.patch.object(ma, "airtable") as at, \
             mock.patch.object(ma, "_enter_manual_mode") as manual, \
             mock.patch.object(ma, "_wallet_address", return_value="0xRECEIVING"), \
             mock.patch.object(ma, "_send_to_prospect"), \
             mock.patch("threading.Thread"):
            at.allocate_unique_amount.return_value = (190.01, 190.01)
            at.create_pending_order.return_value = {"id": "recNEW"}
            reply = ma._handle_ordering(phone, [{"role": "user", "content": "3 kits reta 10"}], None)
        return reply, at, manual
    finally:
        ma._pending_payments.pop(phone, None)
        ma._warehouse.pop(phone, None)
        ma._lead_stage.pop(phone, None)


@pytest.mark.parametrize("action", ["confirm", "place"])
def test_lily_says_what_is_left_and_takes_no_order(lots, action):
    lots([lot("r1", "L-1", "RT10", left=10)])
    reply, at, manual = _lily(action, ("Retatrutide", "10mg", 3))
    assert reply == ("So sorry dear 🙏 we only have 1 kit of Retatrutide 10mg left right now. "
                     "Would you like to take what we have, dear?")
    at.create_pending_order.assert_not_called()
    at.allocate_unique_amount.assert_not_called()       # no payment amount was even reserved
    manual.assert_not_called()                          # stock, not a question for the boss


def test_lily_names_every_short_product_in_one_reply(lots):
    lots([lot("r1", "L-1", "RT10", left=20), lot("r2", "L-2", "BC10", left=15),
          lot("r3", "L-3", "TR10", left=100)])
    reply, at, _ = _lily("confirm", ("Retatrutide", "10mg", 3), ("Tirzepatide", "10mg", 2),
                         ("BPC-157", "10mg", 2))
    assert reply == ("So sorry dear 🙏 we don't have enough for the whole order right now. Here "
                     "is what we have left:\n• Retatrutide 10mg — 2 kits\n"
                     "• BPC-157 10mg — 1 kit and 5 single vials\n"
                     "Would you like to take what we have, dear?")
    at.create_pending_order.assert_not_called()


def test_lily_places_an_order_that_fits(lots):
    lots([lot("r1", "L-1", "RT10", left=30)])
    reply, at, manual = _lily("place", ("Retatrutide", "10mg", 3))
    at.create_pending_order.assert_called_once()
    manual.assert_not_called()


def test_lily_adds_up_two_lines_of_one_product(lots):
    lots([lot("r1", "L-1", "RT10", left=30)])
    reply, at, _ = _lily("place", ("Retatrutide", "10mg", 2), ("Retatrutide", "10mg", 2))
    assert "we only have 3 kits of Retatrutide 10mg left" in reply
    at.create_pending_order.assert_not_called()


def test_lily_sells_any_quantity_from_an_uncounted_lot(lots):
    lots([lot("r1", "L-1", "RT10")])                 # released, no count: no limit (§46)
    _, at, _ = _lily("place", ("Retatrutide", "10mg", 50))
    at.create_pending_order.assert_called_once()


def test_out_of_stock_still_comes_first(lots):
    lots([lot("r1", "L-1", "RT10", left=10)])
    reply, at, _ = _lily("confirm", ("Retatrutide", "20mg", 3))
    assert "out of stock" in reply and "only have" not in reply
    at.create_pending_order.assert_not_called()


def test_china_orders_are_not_capped(lots):
    import agents.messaging_agent as ma
    lots([lot("r1", "C-1", "RT10", left=1, wh="China")])
    items, _, _ = ma._validate_line_items(
        [{"product": "Retatrutide", "spec": "10mg", "quantity_kits": 40}], "china")
    assert ma._out_of_stock(items, "china") == [] and ma._over_stock(items, "china") == []


def test_a_product_emptied_meanwhile_is_out_of_stock_not_zero_left():
    import agents.messaging_agent as ma
    reply = ma._over_stock_reply([{"sku": "RT10", "wanted": 30, "left": 0,
                                   "name": "Retatrutide 10mg"}], US)
    assert "Retatrutide 10mg is out of stock right now" in reply
    assert "only have" not in reply and "none" not in reply


def test_an_order_line_with_vials_is_checked_in_vials(lots):
    """Lily's lines are whole kits today; a line that carries `vials` (single
    vials) is checked as vials, so this keeps working when she sells them."""
    import agents.messaging_agent as ma
    lots([lot("r1", "L-1", "RT10", left=4)])
    line = {"product": "Retatrutide", "spec": "10mg", "kits": 0, "vials": 5, "sku": "RT10"}
    assert ma._over_stock([line], US) == [{"sku": "RT10", "wanted": 5, "left": 4,
                                           "name": "Retatrutide 10mg"}]
    assert "4 single vials of Retatrutide 10mg" in ma._over_stock_reply(ma._over_stock([line], US), US)


# ── The card checkout (Jordan: block there, show no stock numbers on the shop) ─

# The shop's own names (website/src/data/catalog.json): RT10 is "GLP-3 RT" there.
SHOP_NAMES = {"RT10": "GLP-3 RT 10 mg", "BC10": "BPC-157 10 mg", "TR10": "Tirzepatide 10 mg"}.get


def test_the_card_checkout_sentence_names_only_what_is_short(lots):
    from core import web_stock
    lots([lot("r1", "L-1", "RT10", left=10), lot("r2", "L-2", "BC10", left=15),
          lot("r3", "L-3", "TR10", left=100)])
    assert web_stock.cart_shortfall(want(("RT10", 10), ("TR10", 50)), SHOP_NAMES) == ""
    assert web_stock.cart_shortfall(want(("RT10", 30)), SHOP_NAMES) == (
        "Not enough stock — GLP-3 RT 10 mg: only 1 kit left. "
        "Please lower the quantity in your cart to check out.")
    assert web_stock.cart_shortfall(want(("RT10", 20), ("BC10", 16), ("TR10", 10)), SHOP_NAMES) == (
        "Not enough stock — GLP-3 RT 10 mg: only 1 kit left; BPC-157 10 mg: only 1 kit and "
        "5 single vials left. Please lower the quantities in your cart to check out.")


def test_the_card_checkout_must_say_which_names_the_shop_uses():
    """No fallback to the price sheet's names ("Retatrutide"), which the site does not use."""
    import inspect
    from core import web_stock
    assert inspect.signature(web_stock.cart_shortfall).parameters["display"].default \
        is inspect.Parameter.empty


def test_a_label_runs_kits_come_off_the_same_count(lots):
    """A label run is kits of US stock too: a cart of 1 loose kit plus a 1-kit
    label run of the same product is 20 vials against what is left."""
    from core import web_stock
    lots([lot("r1", "L-1", "RT10", left=10)])
    loose, run = {"sku": "RT10", "vials": 10}, {"sku": "RT10", "vials": 10}
    assert web_stock.cart_shortfall([loose], SHOP_NAMES) == ""
    assert "only 1 kit left" in web_stock.cart_shortfall([loose, run], SHOP_NAMES)


# ── Lines that carry both kits and vials (WhatsApp single vials, the card checkout) ──

def test_a_kit_line_written_with_vials_zero_is_still_capped(lots):
    """WhatsApp's validated lines become {kits: n, vials: 0} or {kits: 0, vials: n}.
    A kit line with vials 0 once read as no vials at all, and walked past the cap."""
    import agents.messaging_agent as ma
    lots([lot("r1", "L-1", "RT10", left=10)])
    kit_line = {"product": "Retatrutide", "spec": "10mg", "kits": 3, "vials": 0, "sku": "RT10"}
    vial_line = {"product": "Retatrutide", "spec": "10mg", "kits": 0, "vials": 4, "sku": "RT10"}
    assert ma._over_stock([kit_line], US) == [{"sku": "RT10", "wanted": 30, "left": 10,
                                               "name": "Retatrutide 10mg"}]
    assert ma._over_stock([vial_line], US) == []
    assert ma._over_stock([{**kit_line, "kits": 1}, vial_line], US)[0]["wanted"] == 14


def test_a_paid_kit_line_written_with_vials_zero_comes_off_the_lot(monkeypatch):
    """The payment-time count reads the same function, so the paid kits come off."""
    fake, _ = _paying(monkeypatch, [lot("rL", "L-1", "RT10", left=30)],
                      [{"sku": "RT10", "kits": 2, "vials": 0}, {"sku": "RT10", "kits": 0, "vials": 3}])
    assert inventory.take_for_order("recO1")["status"] == "taken"
    assert fake.table("Lots").rows["rL"]["fields"]["vials_remaining"] == 7


def test_the_stock_endpoint_still_shows_no_levels(lots):
    from core import web_stock
    lots([lot("r1", "L-1", "RT10", left=10)])
    assert web_stock.us_on_sale() == {"ok": True, "warehouse": "us", "gate": True, "skus": ["RT10"]}


# ── Ops ──────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("cap", [True, False])
def test_the_daily_email_says_when_the_quantity_check_is_off(lots, monkeypatch, cap):
    from agents import health_monitor as hm
    from config import settings
    sent = []
    monkeypatch.setattr(hm, "_email", lambda s, b: sent.append((s, b)))
    monkeypatch.setattr(settings, "stock_cap", cap)
    monkeypatch.setattr(inventory, "_missing_fields", lambda: [])
    lots([lot("r1", "L-1", "RT10", left=10)])
    hm.check_stock()
    said = "\n".join(b for _, b in sent)
    assert ("quantity check is OFF" in said) is (not cap)
