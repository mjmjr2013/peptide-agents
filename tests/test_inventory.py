"""HANDOFF §46 — automatic stock counting for the US warehouse.

Until §46 "in stock" meant "a released lot exists": nothing counted sales, so the
website and Lily sold a product until someone remembered to set its lot `sold out`.
These tests pin the count that replaced that: a paid order takes its vials off its
US lot exactly once, an empty lot goes sold out by itself and off sale everywhere,
and low stock / sold out / oversold reach ops by email — never WhatsApp.
"""
from __future__ import annotations

import copy
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import inventory, stock  # noqa: E402

_REAL_ENABLED = inventory.enabled          # conftest swaps it out for every test
REPORT = "https://lab.example/report.pdf"
NOW = datetime.now(timezone.utc)
TEN_MIN_AGO = (NOW - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")


def lot(rid, name, sku, left=None, kits=None, wh="US", status="released",
        received="2026-11-01", report=True):
    f = {"lot": name, "sku": sku, "warehouse": wh, "status": status, "received": received}
    if report:
        f["coa_url"] = REPORT
    if left is not None:
        f["vials_remaining"] = left
    if kits is not None:
        f["kits_received"] = kits
    return {"id": rid, "fields": f}


def item(rid, sku, kits=None, lots="", vials=None):
    f = {"item": f"NL-T · {sku}", "supplier_sku": sku}
    if kits is not None:
        f["kits"] = kits
    if vials is not None:
        f["vials"] = vials
    if lots:
        f["lot"] = lots
    return {"id": rid, "fields": f}


def order(rid="recORDER1", ref="NL-T1", items=(), wh="us", status="paid", taken=None,
          created=None):
    f = {"order_ref": ref, "payment_status": status, "warehouse": wh, "Order Items": list(items)}
    if taken is not None:
        f["stock_taken"] = taken
    return {"id": rid, "createdTime": created or NOW.isoformat().replace("+00:00", "Z"),
            "fields": f}


class FakeTable:
    """Just enough of a pyairtable Table, logging every call in one shared list."""

    def __init__(self, name, records, log):
        self.name, self.log = name, log
        self.rows = {r["id"]: copy.deepcopy(r) for r in records}
        self.fail_batch = None

    def all(self, formula=None, fields=None, **_):
        self.log.append((self.name, "all", formula))
        rows = list(self.rows.values())
        if formula and "RECORD_ID()" in formula:
            ids = set(re.findall(r"RECORD_ID\(\)='(\w+)'", formula))
            rows = [r for r in rows if r["id"] in ids]
        return copy.deepcopy(rows)

    def get(self, rid):
        self.log.append((self.name, "get", rid))
        return copy.deepcopy(self.rows[rid])

    def update(self, rid, fields):
        self.log.append((self.name, "update", (rid, copy.deepcopy(fields))))
        self.rows[rid]["fields"].update(fields)
        return copy.deepcopy(self.rows[rid])

    def batch_update(self, records):
        self.log.append((self.name, "batch_update", copy.deepcopy(records)))
        if self.fail_batch:
            raise self.fail_batch
        for r in records:
            self.rows[r["id"]]["fields"].update(r["fields"])
        return []


class FakeAirtable:
    def __init__(self, lots, orders, items):
        self.log: list = []
        self.lots = FakeTable("Lots", lots, self.log)
        self.orders = FakeTable("Orders", orders, self.log)
        self.order_items = FakeTable("Order Items", items, self.log)
        self.sent: list = []

    def table(self, name):
        return {"Lots": self.lots, "Orders": self.orders, "Order Items": self.order_items}[name]

    def writes(self):
        return [(t, op) for t, op, _ in self.log if op in ("update", "batch_update")]

    def lot_reads(self):
        return sum(1 for t, op, _ in self.log if t == "Lots" and op == "all")

    def marker(self, rid="recORDER1"):
        return self.orders.rows[rid]["fields"].get("stock_taken", "")


@pytest.fixture
def counting(monkeypatch):
    """Counting ON against fake tables, the gate ON reading the same fake Lots table,
    and every email captured. Call it with the rows to start from."""
    from config import settings
    sent: list = []
    monkeypatch.setattr(inventory, "enabled", lambda: True)
    monkeypatch.setattr(stock, "gate_enabled", lambda: True)
    monkeypatch.setattr(settings, "operator_emails", ["ops@example.test"])
    monkeypatch.setattr(settings, "low_stock_vials", 20)
    monkeypatch.setattr("agents.weekly_report._send_email",
                        lambda subject, body, att, recipients=None, cc=None:
                        sent.append({"subject": subject, "body": body, "to": recipients}) or True)

    def build(lots=(), orders=(), items=()):
        fake = FakeAirtable(lots, orders, items)
        fake.sent = sent
        monkeypatch.setattr(inventory, "_airtable", lambda: fake)
        monkeypatch.setattr(stock, "_read_airtable", lambda: fake.lots.all())
        stock._reset_for_tests()
        return fake
    return build


def _rows(*records):
    return inventory.lot_rows(list(records))


# ── The count ────────────────────────────────────────────────────────────────

def test_a_lot_count_is_vials_remaining_else_kits_received_times_ten():
    assert stock.lot_count({"vials_remaining": 37, "kits_received": 50}) == 37
    assert stock.lot_count({"vials_remaining": 0, "kits_received": 50}) == 0
    assert stock.lot_count({"kits_received": 12}) == 120
    assert stock.lot_count({}) is None                    # not counted: sells as before §46
    assert stock.lot_count({"vials_remaining": True}) is None


def test_an_order_line_is_counted_in_vials():
    assert inventory.vials_for_item({"kits": 2}) == 20
    assert inventory.vials_for_item({"kits": 1.0}) == 10
    # §47: kits x 10 PLUS vials. A kit line carries vials 0 (WhatsApp, the card
    # checkout), and that once read as "no vials", so it was never counted.
    assert inventory.vials_for_item({"kits": 3, "vials": 0}) == 30   # a kit line
    assert inventory.vials_for_item({"kits": 0, "vials": 4}) == 4    # a single-vial line
    assert inventory.vials_for_item({"kits": 3, "vials": 4}) == 34   # both: never read as nothing
    assert inventory.vials_for_item({"kits": -2, "vials": 5}) == 5   # junk never subtracts
    assert inventory.vials_for_item({}) == 0


# ── The gate keeps failing closed ────────────────────────────────────────────

def test_the_gate_never_sells_a_counted_us_lot_at_zero():
    lots, rejected = stock.parse_lots([
        lot("r1", "L-EMPTY", "RT10", left=0),              # released, but counted to zero
        lot("r2", "L-NO-KITS", "RT20", kits=0),
        lot("r3", "L-OK", "RT30", left=5),
        lot("r4", "L-NOCOUNT", "RT60"),                     # not counted: sells as before
        lot("r5", "C-ZERO", "RT10", left=0, wh="China"),    # China lots are not counted
    ])
    assert lots["us"] == {"RT30": ["L-OK"], "RT60": ["L-NOCOUNT"]}
    assert lots["china"] == {"RT10": ["C-ZERO"]}
    assert {r["lot"] for r in rejected} == {"L-EMPTY", "L-NO-KITS"}
    assert all("count is 0" in r["reason"] for r in rejected)


def test_uncounted_us_lots_are_listed():
    recs = [lot("r1", "L-A", "RT10", left=5), lot("r2", "L-B", "RT20"),
            lot("r3", "C-1", "RT10", wh="China"), lot("r4", "L-C", "RT30", status="testing")]
    assert stock.uncounted_lots(recs) == [{"lot": "L-B", "sku": "RT20", "warehouse": "us"}]


# ── Which lots an order comes off ────────────────────────────────────────────

def test_the_recorded_lot_goes_first_then_the_oldest():
    rows = _rows(lot("rNEW", "L-NEW", "RT10", left=50, received="2026-11-20"),
                 lot("rOLD", "L-OLD", "RT10", left=5, received="2026-10-01"),
                 lot("rREC", "L-REC", "RT10", left=8, received="2026-11-25"))
    p = inventory.plan([{"sku": "RT10", "vials": 20, "lots": ["L-REC"]}], rows)
    assert [(d["lot"], d["vials"]) for d in p["lines"][0]["draws"]] == [
        ("L-REC", 8), ("L-OLD", 5), ("L-NEW", 7)]
    assert {c["lot"]: (c["before"], c["after"]) for c in p["changes"].values()} == {
        "L-REC": (8, 0), "L-OLD": (5, 0), "L-NEW": (50, 43)}
    assert p["skus"]["RT10"] == {"before": 63, "after": 43, "open_uncounted": []}
    assert p["lines"][0]["short"] == 0


def test_more_than_is_left_is_oversold_and_never_negative():
    p = inventory.plan([{"sku": "BC10", "vials": 30, "lots": ["L1"]}],
                       _rows(lot("r1", "L1", "BC10", left=12)))
    assert p["changes"]["r1"] == {"lot": "L1", "sku": "BC10", "before": 12, "after": 0}
    assert p["lines"][0]["short"] == 18


def test_a_sold_out_counted_product_is_short_not_uncounted():
    # Two buyers quoted the last kit; the first paid. The second finds the lot sold out.
    p = inventory.plan([{"sku": "BC10", "vials": 10, "lots": ["L1"]}],
                       _rows(lot("r1", "L1", "BC10", left=0, status="sold out")))
    assert p["changes"] == {} and p["lines"][0]["short"] == 10


def test_an_uncounted_lot_is_never_short():
    p = inventory.plan([{"sku": "RT10", "vials": 10, "lots": ["TEST-X"]}],
                       _rows(lot("r1", "TEST-X", "RT10")))
    ln = p["lines"][0]
    assert p["changes"] == {} and ln["short"] == 0 and ln["uncounted"] == 10
    assert "not counted" in inventory.record_text(p)


def test_only_released_us_lots_with_a_report_are_counted_down():
    rows = _rows(lot("rC", "C1", "RT10", left=100, wh="China"),
                 lot("rT", "T1", "RT10", left=100, status="testing"),
                 lot("rN", "N1", "RT10", left=100, report=False),
                 lot("rU", "U1", "RT10", left=10))
    assert list(inventory.plan([{"sku": "RT10", "vials": 10, "lots": []}], rows)["changes"]) == ["rU"]


def test_two_lines_of_one_product_share_the_count():
    p = inventory.plan([{"sku": "RT10", "vials": 10, "lots": []},
                        {"sku": "RT10", "vials": 10, "lots": []}],
                       _rows(lot("r1", "L1", "RT10", left=15)))
    assert p["changes"]["r1"]["after"] == 0
    assert [ln["short"] for ln in p["lines"]] == [0, 5]
    assert p["skus"]["RT10"]["before"] == 15


# ── Taking it: once, in three writes ─────────────────────────────────────────

def test_a_paid_order_is_counted_exactly_once(counting):
    its = [item("recI1", "RT10", kits=2, lots="L1")]
    fake = counting(lots=[lot("rL1", "L1", "RT10", left=100)],
                    orders=[order(items=["recI1"])], items=its)
    assert inventory.take_for_order("recORDER1")["status"] == "taken"
    # claim → one batch of lot writes → the plain record
    assert fake.writes() == [("Orders", "update"), ("Lots", "batch_update"), ("Orders", "update")]
    claim = next(x for t, op, x in fake.log if t == "Orders" and op == "update")[1]["stock_taken"]
    assert claim.startswith("PENDING")
    assert fake.lots.rows["rL1"]["fields"]["vials_remaining"] == 80
    assert fake.lots.rows["rL1"]["fields"]["status"] == "released"
    assert fake.marker().startswith("RT10 −20 vials: L1 100→80\ncounted ")
    # the order's items in ONE read, not one per item
    assert sum(1 for t, op, _ in fake.log if t == "Order Items") == 1
    # again (the watcher and the reactive path both fire, or the sweep): nothing more
    before = len(fake.log)
    assert inventory.take_for_order("recORDER1")["status"] == "done"
    assert fake.writes() == [("Orders", "update"), ("Lots", "batch_update"), ("Orders", "update")]
    assert len(fake.log) == before + 1                 # one read of the order, and stop


def test_a_lot_counted_to_zero_is_sold_out_and_off_sale_at_once(counting):
    its = [item("recI1", "BC10", kits=1, lots="L1")]
    fake = counting(lots=[lot("rL1", "L1", "BC10", left=10), lot("rL2", "L2", "RT10", left=50)],
                    orders=[order(items=["recI1"])], items=its)
    assert stock.available_skus("us") == {"BC10", "RT10"}
    reads = fake.lot_reads()
    inventory.take_for_order("recORDER1")
    f = fake.lots.rows["rL1"]["fields"]
    assert (f["vials_remaining"], f["status"]) == (0, "sold out")
    # This process stops selling it now — the take's own Lots read refreshed the gate,
    # so there is no extra read and no 5-minute wait.
    assert fake.lot_reads() == reads + 1
    assert stock.available_skus("us") == {"RT10"}
    from core import web_stock
    assert "BC10" not in web_stock.us_on_sale()["skus"]
    assert fake.lot_reads() == reads + 1


def test_china_orders_cost_no_api_call(counting):
    fake = counting()
    res = inventory.take_for_order("recX", fields={"warehouse": "china"})
    assert res["status"] == "skipped" and fake.log == []


@pytest.mark.parametrize("kw,why", [
    ({"status": "awaiting"}, "not paid"),
    ({"wh": "china"}, "not a US order"),
    ({"created": "2026-11-20T00:00:00.000Z"}, "placed before counting began"),
])
def test_unpaid_china_and_older_orders_are_never_counted(counting, kw, why):
    fake = counting(lots=[lot("rL1", "L1", "RT10", left=10)],
                    orders=[order(items=["recI1"], **kw)], items=[item("recI1", "RT10", kits=1)])
    assert inventory.take_for_order("recORDER1") == {"status": "skipped", "why": why}
    assert fake.writes() == []


def test_counting_off_does_nothing(counting, monkeypatch):
    fake = counting(lots=[lot("rL1", "L1", "RT10", left=10)], orders=[order(items=["recI1"])],
                    items=[item("recI1", "RT10", kits=1)])
    monkeypatch.setattr(inventory, "enabled", lambda: False)
    assert inventory.take_for_order("recORDER1")["status"] == "off"
    assert inventory.sweep()["status"] == "off"
    assert fake.log == []


def test_an_uncounted_order_is_recorded_so_the_sweep_does_not_revisit_it(counting):
    fake = counting(lots=[lot("rT", "TEST-CHECKOUT-20261129-RT10", "RT10")],
                    orders=[order(items=["recI1"])],
                    items=[item("recI1", "RT10", kits=1, lots="TEST-CHECKOUT-20261129-RT10")])
    assert inventory.take_for_order("recORDER1")["status"] == "taken"
    assert fake.writes() == [("Orders", "update")]           # no claim, no lot write
    assert "not counted" in fake.marker() and not fake.marker().startswith("PENDING")
    assert fake.sent == []


def test_a_failing_airtable_never_breaks_the_payment_flow(counting):
    fake = counting()
    fake.orders.get = mock.Mock(side_effect=RuntimeError("429 Too Many Requests"))
    assert inventory.take_for_order("recX")["status"] == "error"


# ── Email, never WhatsApp ────────────────────────────────────────────────────

def test_low_stock_is_emailed_once_when_it_crosses_the_line(counting):
    fake = counting(lots=[lot("rL1", "L1", "RT10", left=30)],
                    orders=[order("recA", "NL-A", ["recI1"]), order("recB", "NL-B", ["recI2"])],
                    items=[item("recI1", "RT10", kits=1, lots="L1"),
                           item("recI2", "RT10", kits=1, lots="L1")])
    inventory.take_for_order("recA")     # 30 → 20: crosses the line
    inventory.take_for_order("recB")     # 20 → 10: already under it — no second email
    assert len(fake.sent) == 1
    s = fake.sent[0]
    assert s["subject"] == "Low stock: RT10 20 vials left"
    assert s["to"] == ["ops@example.test"]
    assert "2 full kits" in s["body"] and "Retatrutide 10mg" in s["body"]


def test_sold_out_and_oversold_go_by_email_only(counting):
    import agents.messaging_agent as ma
    fake = counting(lots=[lot("rL1", "L1", "BC10", left=15)], orders=[order(items=["recI1"])],
                    items=[item("recI1", "BC10", kits=2, lots="L1")])
    with mock.patch.object(ma, "twilio_client") as tw:
        inventory.take_for_order("recORDER1")
    tw.messages.create.assert_not_called()
    assert len(fake.sent) == 1
    s = fake.sent[0]
    assert s["subject"] == "⚠️ OVERSOLD — NL-T1: BC10 5 vials short"
    assert "OVERSOLD" in s["body"] and "SOLD OUT" in s["body"] and "OFF SALE" in s["body"]
    assert "SHORT 5" in fake.marker()
    assert fake.lots.rows["rL1"]["fields"]["vials_remaining"] == 0     # never negative


def test_sold_out_email_says_when_an_uncounted_lot_keeps_it_on_sale(counting):
    fake = counting(lots=[lot("rL1", "L1", "RT10", left=10), lot("rT", "TEST-RT10", "RT10")],
                    orders=[order(items=["recI1"])], items=[item("recI1", "RT10", kits=1, lots="L1")])
    inventory.take_for_order("recORDER1")
    assert fake.sent[0]["subject"].startswith("Sold out: RT10")
    assert "STILL ON SALE" in fake.sent[0]["body"]


# ── An interrupted count is finished, never repeated ────────────────────────

def _pending(at, lots, text="RT10 −10 vials: L1 30→20", alert=None):
    return (f"{inventory.PENDING} {at} — stock count started\n"
            + json.dumps({"v": 1, "at": at, "lots": lots, "text": text, "alert": alert}))


@pytest.mark.parametrize("count_now,lot_written", [(20, False), (30, True)])
def test_an_interrupted_count_is_finished_not_repeated(counting, count_now, lot_written):
    fake = counting(lots=[lot("rL1", "L1", "RT10", left=count_now)],
                    orders=[order(items=["recI1"], taken=_pending(TEN_MIN_AGO, {"rL1": [30, 20, "L1"]}))],
                    items=[item("recI1", "RT10", kits=1, lots="L1")])
    res = inventory.take_for_order("recORDER1")
    assert res["status"] == "taken" and res["resumed"]
    assert fake.lots.rows["rL1"]["fields"]["vials_remaining"] == 20      # never 10
    assert (("Lots", "batch_update") in fake.writes()) is lot_written
    assert fake.marker().startswith("RT10 −10 vials: L1 30→20\ncounted ")


def test_an_interrupted_count_whose_lot_moved_goes_to_a_human(counting):
    fake = counting(lots=[lot("rL1", "L1", "RT10", left=25)],
                    orders=[order(items=["recI1"], taken=_pending(TEN_MIN_AGO, {"rL1": [30, 20, "L1"]}))],
                    items=[item("recI1", "RT10", kits=1, lots="L1")])
    assert inventory.take_for_order("recORDER1")["status"] == "conflict"
    assert fake.lots.rows["rL1"]["fields"]["vials_remaining"] == 25      # untouched
    assert fake.marker().startswith(inventory.CHECK)
    assert "found 25" in fake.sent[0]["body"]
    assert inventory.take_for_order("recORDER1")["status"] == "done"     # asked once, not hourly


def test_a_count_still_in_flight_is_left_alone(counting):
    just_now = NOW.strftime("%Y-%m-%dT%H:%M:%SZ")
    fake = counting(lots=[lot("rL1", "L1", "RT10", left=30)],
                    orders=[order(items=["recI1"], taken=_pending(just_now, {"rL1": [30, 20, "L1"]}))],
                    items=[item("recI1", "RT10", kits=1, lots="L1")])
    assert inventory.take_for_order("recORDER1")["status"] == "busy"
    assert fake.writes() == []


def test_a_failed_lot_write_is_finished_by_the_sweep(counting, monkeypatch):
    fake = counting(lots=[lot("rL1", "L1", "RT10", left=30)], orders=[order(items=["recI1"])],
                    items=[item("recI1", "RT10", kits=1, lots="L1")])
    fake.lots.fail_batch = RuntimeError("503 Service Unavailable")
    assert inventory.take_for_order("recORDER1")["status"] == "error"
    assert fake.marker().startswith("PENDING")
    assert fake.lots.rows["rL1"]["fields"]["vials_remaining"] == 30
    fake.lots.fail_batch = None
    monkeypatch.setattr(inventory, "RESOLVE_AFTER_SECONDS", 0)          # an hour later
    assert inventory.sweep() == {"found": 1, "taken": 1, "other": 0}
    assert fake.lots.rows["rL1"]["fields"]["vials_remaining"] == 20
    assert fake.marker().startswith("RT10 −10 vials: L1 30→20")


def test_the_sweep_is_one_read_when_there_is_nothing_to_do(counting):
    fake = counting()
    assert inventory.sweep() == {"found": 0, "taken": 0, "other": 0}
    assert fake.log == [("Orders", "all", inventory.SWEEP_FORMULA)]
    for clause in ("{payment_status}='paid'", "LOWER({warehouse})='us'", "NOT({stock_taken})",
                   "LEFT({stock_taken}, 7)='PENDING'", inventory.COUNTING_SINCE):
        assert clause in inventory.SWEEP_FORMULA


# ── Switches ─────────────────────────────────────────────────────────────────

_REAL_MISSING_FIELDS = inventory._missing_fields     # conftest stubs it for every test


def test_the_field_check_is_a_one_record_read_per_field(monkeypatch):
    fake = FakeAirtable([], [], [])
    asked = []

    def all_(table):
        def run(fields=None, max_records=None, **_):
            asked.append((table, fields, max_records))
            if table == "Orders":
                raise RuntimeError('422 Client Error: UNKNOWN_FIELD_NAME "stock_taken"')
            return []
        return run
    fake.lots.all, fake.orders.all = all_("Lots"), all_("Orders")
    monkeypatch.setattr(inventory, "_airtable", lambda: fake)
    assert _REAL_MISSING_FIELDS() == ["Orders.stock_taken"]
    assert asked == [("Lots", ["vials_remaining"], 1), ("Orders", ["stock_taken"], 1)]
    assert fake.writes() == []                                  # a read; never a probe write
    fake.orders.all = mock.Mock(side_effect=RuntimeError("503"))
    with pytest.raises(RuntimeError):                           # unknown is not "missing"
        _REAL_MISSING_FIELDS()


def test_counting_waits_for_both_fields(monkeypatch):
    calls = []
    missing = ["Lots.vials_remaining", "Orders.stock_taken"]
    monkeypatch.setattr(inventory, "_missing_fields", lambda: calls.append(1) or list(missing))
    assert not inventory.schema_ready()
    assert inventory.status()["missing"] == ["Lots.vials_remaining", "Orders.stock_taken"]
    assert not inventory.schema_ready() and len(calls) == 1      # not re-asked within the hour
    missing.clear()                                              # Jordan creates them
    assert inventory.schema_ready(force=True)
    assert inventory.schema_ready() and len(calls) == 2          # once true, never re-asked
    inventory._note_error(Exception('422 UNKNOWN_FIELD_NAME: "stock_taken"'))
    assert not inventory.schema_ready()                          # a vanished field: off again


def test_an_unreadable_airtable_keeps_counting_off(monkeypatch):
    monkeypatch.setattr(inventory, "_missing_fields", mock.Mock(side_effect=RuntimeError("down")))
    assert not inventory.schema_ready()
    assert "could not check" in inventory.status()["missing"][0]


def test_stock_count_off_is_an_escape_hatch(monkeypatch):
    from config import settings
    monkeypatch.setattr(inventory, "_missing_fields", lambda: [])
    monkeypatch.setattr(settings, "stock_count", False)
    assert _REAL_ENABLED() is False
    monkeypatch.setattr(settings, "stock_count", True)
    assert _REAL_ENABLED() is True


# ── Wired into both ways an order becomes paid ───────────────────────────────

def _awaiting_us():
    return {"id": "recA", "createdTime": NOW.isoformat(),
            "fields": {"order_ref": "NL-A", "coin": "USDT", "expected_amount": 95.01,
                       "warehouse": "us"}}


def test_the_watcher_counts_an_order_it_marks_paid():
    import agents.payment_watcher as pw
    import agents.messaging_agent as ma
    o = _awaiting_us()
    with mock.patch.object(pw, "airtable") as at, \
         mock.patch.object(pw.crypto_verify, "verify_payment",
                           return_value={"tx_hash": "0xabc", "amount": 95.01}), \
         mock.patch.object(ma, "_wallet_address", return_value="0x0"), \
         mock.patch.object(ma, "notify_factory_for_order"), \
         mock.patch.object(pw, "_notify_paid"), \
         mock.patch.object(inventory, "take_for_order", return_value={"status": "taken"}) as take:
        at.get_awaiting_orders.return_value = [o]
        at.get_lead_phone_for_order.return_value = ""
        out = pw.check_awaiting_payments()
    take.assert_called_once_with("recA", fields=o["fields"])
    assert out["paid"] == 1 and out["counted"] == 1


def test_the_watcher_counts_nothing_when_the_payment_was_not_recorded():
    import agents.payment_watcher as pw
    import agents.messaging_agent as ma
    from core.airtable_client import TxAlreadyUsed
    with mock.patch.object(pw, "airtable") as at, \
         mock.patch.object(pw.crypto_verify, "verify_payment",
                           return_value={"tx_hash": "0xabc", "amount": 95.01}), \
         mock.patch.object(ma, "_wallet_address", return_value="0x0"), \
         mock.patch.object(pw, "_flag_tx_taken"), \
         mock.patch.object(inventory, "take_for_order") as take:
        at.get_awaiting_orders.return_value = [_awaiting_us()]
        at.mark_order_paid.side_effect = TxAlreadyUsed("tx already settles NL-B")
        pw.check_awaiting_payments()
    take.assert_not_called()


class _SyncThread:
    def __init__(self, target=None, daemon=None, **_):
        self.target = target

    def start(self):
        self.target()


def test_the_reactive_payment_check_counts_after_the_customer_is_told():
    import agents.messaging_agent as ma
    phone = "whatsapp:+15550007777"
    events = []
    ma._conversations[phone] = [{"role": "user", "content": "2 kits please"},
                                {"role": "assistant", "content": "Send 95.01 USDT, dear"}]
    ma._lead_stage[phone] = "awaiting_payment"
    ma._pending_payments[phone] = {"order_id": "recP", "coin": "USDT", "expected": 95.01,
                                   "since": 0.0, "charge_usd": 95.01, "ref": "NL-P"}
    try:
        with mock.patch.object(ma, "airtable") as at, \
             mock.patch.object(ma, "_is_operator", return_value=False), \
             mock.patch.object(ma, "_is_payment_ping", return_value=True), \
             mock.patch.object(ma.crypto_verify, "verify_payment",
                               return_value={"tx_hash": "0xabc", "amount": 95.01}), \
             mock.patch.object(ma, "_wallet_address", return_value="0x0"), \
             mock.patch.object(ma, "notify_factory_for_order"), \
             mock.patch.object(ma, "_send_to_prospect",
                               side_effect=lambda p, m: events.append(("told", m))), \
             mock.patch.object(ma.time, "sleep"), \
             mock.patch("threading.Thread", _SyncThread), \
             mock.patch.object(inventory, "take_for_order",
                               side_effect=lambda oid, **k: events.append(("counted", oid))
                               or {"status": "taken"}):
            at.get_awaiting_orders.return_value = []
            ma.handle_inbound(phone, "I paid")
    finally:
        for d in (ma._conversations, ma._lead_stage, ma._pending_payments):
            d.pop(phone, None)
    assert [e[0] for e in events] == ["told", "counted"]
    assert "payment received" in events[0][1] and events[1] == ("counted", "recP")


# ── The daily health email and the tools ─────────────────────────────────────

def test_daily_check_flags_uncounted_us_lots_and_missing_fields(monkeypatch):
    from agents import health_monitor as hm
    sent = []
    monkeypatch.setattr(hm, "_email", lambda s, b: sent.append((s, b)))
    monkeypatch.setattr(stock, "gate_enabled", lambda: True)
    monkeypatch.setattr(stock, "_read_airtable", lambda: [
        lot("r1", "L-REAL", "BC10"), lot("r2", "TEST-CHECKOUT-20261129-RT10", "RT10"),
        lot("r3", "L-COUNTED", "TR10", left=40)])
    monkeypatch.setattr(inventory, "_missing_fields", lambda: ["Orders.stock_taken"])
    hm.check_stock()
    body = sent[0][1]
    assert "lot L-REAL / BC10" in body and "NOT counted" in body
    assert "TEST-CHECKOUT" not in body          # documented test lots are not nagged about
    assert "L-COUNTED" not in body
    assert "Stock counting is OFF" in body and "Orders.stock_taken" in body


def _schema(lots_fields, order_fields):
    return {"tables": [
        {"id": "tL", "name": "Lots", "fields": [{"name": n, "type": "x"} for n in lots_fields]},
        {"id": "tO", "name": "Orders", "fields": [{"name": n, "type": "x"} for n in order_fields]}]}


def test_the_field_tool_check_is_read_only(monkeypatch, capsys):
    import tools.add_stock_count_fields as tool
    calls = []
    monkeypatch.setattr(tool, "_req", lambda m, p, b=None: calls.append(m)
                        or _schema(["lot"], ["stock_taken"]))
    assert tool.main(["--check"]) == 2
    assert calls == ["GET"]
    out = capsys.readouterr().out
    assert "Lots.vials_remaining: MISSING" in out and "Orders.stock_taken: exists" in out


def test_the_field_tool_creates_only_what_is_missing(monkeypatch):
    import tools.add_stock_count_fields as tool
    calls = []
    monkeypatch.setattr(tool, "_req", lambda m, p, b=None: calls.append((m, p, b))
                        or _schema(["lot"], ["stock_taken"]))
    assert tool.main([]) == 0
    posts = [c for c in calls if c[0] == "POST"]
    assert posts == [("POST", "/tables/tL/fields", tool.FIELDS["Lots"])]
    assert tool.FIELDS["Lots"]["name"] == stock.COUNT_FIELD
    assert tool.FIELDS["Orders"]["name"] == inventory.TAKEN_FIELD


def test_restart_audit_shows_what_each_us_lot_has_left(capsys):
    import tools.restart_audit as ra
    with mock.patch("core.airtable_client.airtable") as at:
        at.table.return_value.all.return_value = [lot("r1", "L1", "RT10", left=37),
                                                  lot("r2", "L2", "RT20")]
        at.get_awaiting_orders.return_value = []
        at.orders.all.return_value = []
        assert ra.main() == 0
    out = capsys.readouterr().out
    assert "US lot L1 / RT10: 37 vials left" in out
    assert "US lot L2 / RT20: NOT counted" in out


def test_test_lots_can_be_given_a_count(monkeypatch, capsys):
    import tools.checkout_test_lots as tl
    calls = []
    rows = [{"id": f"recT{i}", "fields": {"lot": f"{tl.TAG}-{s}", "sku": s}}
            for i, s in enumerate(tl.SKUS)]

    def fake_call(method, url, body=None):
        calls.append((method, body))
        return {"records": rows} if method == "GET" else {}
    monkeypatch.setattr(tl, "_call", fake_call)
    assert tl.main(["--count", "10"]) == 0
    patches = [b for m, b in calls if m == "PATCH"]
    assert patches == [{"records": [{"id": r["id"], "fields": {"vials_remaining": 10}}
                                    for r in rows]}]
    assert "set 4 test lot(s) to 10 vials" in capsys.readouterr().out
    assert tl.main(["--count"]) == 1                     # no number: nothing written
    assert len([m for m, _ in calls if m == "PATCH"]) == 1
