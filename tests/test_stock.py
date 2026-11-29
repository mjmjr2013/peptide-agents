"""HANDOFF §39 — the lot release gate and the other restart safeguards.

A replacement lab's shipment tested fake in autumn 2026. Nothing in the system
knew what was in stock, so nothing would have stopped Lily selling it. These
tests pin the rule that replaced that: a SKU is sellable at a warehouse only
while a RELEASED lot of it, with a test report, is on the Airtable `Lots` table.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import stock  # noqa: E402

COA = [{"url": "https://dl.airtable.com/coa.pdf", "filename": "coa.pdf"}]


def _lot(lot, sku, wh="China", status="released", coa=COA, coa_url=None, rid="rec1"):
    f = {"lot": lot, "sku": sku, "warehouse": wh, "status": status}
    if coa is not None:
        f["coa"] = coa
    if coa_url is not None:
        f["coa_url"] = coa_url
    return {"id": rid, "fields": f}


@pytest.fixture
def gate_on(monkeypatch):
    """Gate ON with a fake Lots table; returns a setter for its rows."""
    rows: list[dict] = []
    monkeypatch.setattr(stock, "gate_enabled", lambda: True)
    monkeypatch.setattr(stock, "_read_airtable", lambda: list(rows))
    stock._reset_for_tests()

    def set_rows(new):
        rows[:] = new
        stock.refresh(force=True)
    return set_rows


# ── The rule itself ──────────────────────────────────────────────────────────

def test_only_released_lots_with_a_report_count():
    lots, rejected = stock.parse_lots([
        _lot("A1", "RT10"),
        _lot("A2", "RT20", status="testing"),            # not released → ignored silently
        _lot("A3", "BC10", coa=None),                    # released, no report → rejected
        _lot("A4", "TR10", wh="Mars"),                   # unknown warehouse → rejected
        _lot("A5", "SM10", coa=None, coa_url="https://lab.example/r.pdf"),  # link is enough
        _lot("A6", "", rid="rec6"),                      # no SKU → rejected
        _lot("", "KPV10"),                               # no lot number → rejected
        _lot("U1", "rt10", wh="USA"),                    # US alias, lowercase SKU
    ])
    assert lots["china"] == {"RT10": ["A1"], "SM10": ["A5"]}
    assert lots["us"] == {"RT10": ["U1"]}
    assert {r["reason"] for r in rejected} == {
        "no test report (coa / coa_url)", "warehouse is not China or US", "no SKU", "no lot number"}


def test_a_coa_url_must_be_a_link():
    assert not stock.has_report({"coa_url": "pending"})
    assert stock.has_report({"coa_url": "https://x.example/r.pdf"})
    assert not stock.has_report({"coa": []})


def test_gate_off_means_everything_is_sellable():
    # conftest turns the gate off by default
    assert stock.available_skus("china") is None
    assert stock.is_available("ANYTHING", "us")


def test_gate_on_sells_only_released_skus_per_warehouse(gate_on):
    gate_on([_lot("A1", "RT10"), _lot("U1", "BC10", wh="US")])
    assert stock.available_skus("china") == {"RT10"}
    assert stock.available_skus("us") == {"BC10"}
    assert stock.is_available("rt10", "china")
    assert not stock.is_available("RT10", "us")
    assert stock.released_lots("RT10", "china") == ["A1"]


def test_gate_fails_closed_when_lots_were_never_read(monkeypatch):
    monkeypatch.setattr(stock, "gate_enabled", lambda: True)
    monkeypatch.setattr(stock, "_read_airtable", mock.Mock(side_effect=RuntimeError("down")))
    stock._reset_for_tests()
    assert stock.available_skus("china") == set()
    assert "down" in stock.status()["error"]


def test_a_read_failure_keeps_the_last_good_read(gate_on, monkeypatch):
    gate_on([_lot("A1", "RT10")])
    monkeypatch.setattr(stock, "_read_airtable", mock.Mock(side_effect=RuntimeError("blip")))
    stock.refresh(force=True)
    assert stock.available_skus("china") == {"RT10"}


def test_a_last_good_read_does_not_live_forever(gate_on, monkeypatch):
    gate_on([_lot("A1", "RT10")])
    monkeypatch.setattr(stock, "_read_airtable", mock.Mock(side_effect=RuntimeError("down")))
    stock._state["loaded_at"] -= stock.STALE_OK_SECONDS + 1
    stock._state["tried_at"] = 0
    assert stock.available_skus("china") == set()


# ── What Lily is shown and sends ─────────────────────────────────────────────

def test_catalog_text_lists_only_in_stock_rows():
    from core.pricing import get_catalog_text
    full = get_catalog_text("china")
    some = get_catalog_text("china", available={"RT10"})
    assert "Retatrutide | 10mg" in some
    assert "Retatrutide | 20mg" not in some and "Retatrutide | 20mg" in full
    assert "OUT OF STOCK" in some
    none = get_catalog_text("china", available=set())
    assert "NOTHING IS IN STOCK" in none and "Retatrutide" not in none


def test_default_catalog_text_is_unchanged():
    from core.pricing import get_catalog_text
    assert get_catalog_text("china") == get_catalog_text("china", available=None)
    assert "STOCK" not in get_catalog_text("us").splitlines()[0]


def test_text_price_list_lists_only_in_stock_rows():
    from core.pricing import build_price_list_messages
    text = "\n".join(build_price_list_messages("china", available={"RT10"}))
    assert "In stock now" in text and "Retatrutide" in text and "BPC-157" not in text


def test_prompt_is_built_from_stock(gate_on):
    import agents.messaging_agent as ma
    gate_on([_lot("A1", "RT10")])
    prompt = ma._build_order_prompt("china")
    assert "Retatrutide | 10mg" in prompt and "Retatrutide | 20mg" not in prompt


def _response(text):
    return SimpleNamespace(content=[SimpleNamespace(text=text)])


def _order_json(action, product, spec):
    return json.dumps({"action": action, "reply_message": "",
                       "line_items": [{"product": product, "spec": spec, "quantity_kits": 2}],
                       "shipping": "standard", "coin": "USDT"})


@pytest.mark.parametrize("action", ["confirm", "place"])
def test_out_of_stock_line_is_refused_not_ordered(gate_on, action):
    import agents.messaging_agent as ma
    gate_on([_lot("A1", "RT10")])
    phone = "+15550009991"
    ma._pending_payments.pop(phone, None)
    with mock.patch.object(ma.claude, "create",
                           return_value=_response(_order_json(action, "Retatrutide", "20mg"))), \
         mock.patch.object(ma, "airtable") as at, \
         mock.patch.object(ma, "_enter_manual_mode") as manual:
        reply = ma._handle_ordering(phone, [{"role": "user", "content": "2 kits reta 20"}], None)
    assert "out of stock" in reply
    at.create_pending_order.assert_not_called()
    manual.assert_not_called()          # stock is not a pricing question for the boss


def test_nothing_released_means_restocking_reply(gate_on):
    import agents.messaging_agent as ma
    gate_on([])
    with mock.patch.object(ma.claude, "create",
                           return_value=_response(_order_json("place", "Retatrutide", "10mg"))), \
         mock.patch.object(ma, "airtable") as at:
        reply = ma._handle_ordering("+15550009992", [{"role": "user", "content": "x"}], None)
    assert "restocking" in reply
    at.create_pending_order.assert_not_called()


def test_partial_stock_sends_the_text_list_not_the_spreadsheet(gate_on):
    import agents.messaging_agent as ma
    gate_on([_lot("A1", "RT10")])
    with mock.patch.object(ma, "twilio_client") as tw, \
         mock.patch.object(ma, "_send_to_prospect"):
        ma._send_price_list("whatsapp:+15550009993", "china")
    sent = [c.kwargs for c in tw.messages.create.call_args_list]
    assert sent and all("media_url" not in k for k in sent)
    assert "Retatrutide" in "".join(k.get("body", "") for k in sent)


def test_full_stock_still_sends_the_spreadsheet(gate_on):
    import agents.messaging_agent as ma
    from core.pricing import CATALOG
    gate_on([_lot(f"L{i}", it["sku"], rid=f"r{i}") for i, it in enumerate(CATALOG)])
    with mock.patch.object(ma, "twilio_client") as tw:
        ma._send_price_list("whatsapp:+15550009994", "china")
    assert "media_url" in tw.messages.create.call_args.kwargs


# ── Lot traceability ─────────────────────────────────────────────────────────

def _client_with_fake_tables():
    from core.airtable_client import AirtableClient
    c = AirtableClient.__new__(AirtableClient)
    c.api = mock.Mock()
    orders, items = mock.Mock(), mock.Mock()
    orders.create.return_value = {"id": "recORDER"}
    c.table = lambda name: {"Orders": orders, "Order Items": items}[name]
    c._lot_field_ok = True
    return c, orders, items


def test_order_items_record_the_released_lot(gate_on):
    gate_on([_lot("A1", "RT10"), _lot("A2", "RT10", rid="r2")])
    c, _, items = _client_with_fake_tables()
    c.create_pending_order("recLEAD", "+1", [{"product": "Retatrutide", "spec": "10mg", "kits": 2,
                                              "sku": "RT10", "line_total": 190}],
                           190.01, "USDT", 190.01, "NL-1", "2026-W47", "china")
    assert items.create.call_args.args[0]["lot"] == "A1, A2"


def test_missing_lot_field_never_loses_the_order(gate_on):
    gate_on([_lot("A1", "RT10")])
    c, _, items = _client_with_fake_tables()
    items.create.side_effect = [Exception("422 UNKNOWN_FIELD_NAME lot"), {"id": "recITEM"}]
    c.create_pending_order("recLEAD", "+1", [{"product": "Retatrutide", "spec": "10mg", "kits": 1,
                                              "sku": "RT10", "line_total": 95}],
                           95.01, "USDT", 95.01, "NL-2", "2026-W47", "china")
    assert "lot" not in items.create.call_args.args[0]
    assert c._lot_field_ok is False


def test_manifest_rows_carry_the_lot():
    from core.manifest import order_view
    order = {"id": "recO", "createdTime": "2026-11-19T00:00:00.000Z",
             "fields": {"order_ref": "NL-3"}}
    fetch = lambda o: [{"fields": {"supplier_sku": "RT10", "product": "Retatrutide",
                                   "spec": "10mg", "kits": 2, "lot": "A1"}}]
    rows = [r for p in order_view(order, fetch)["packages"] for r in p["rows"]]
    assert rows and rows[0]["lot"] == "A1"
    from core.manifest_page import _sku_rows
    assert "Lot A1" in _sku_rows({"rows": rows})


# ── One payment, one order ───────────────────────────────────────────────────

def test_a_transaction_cannot_settle_two_orders():
    from core.airtable_client import TxAlreadyUsed
    c, orders, _ = _client_with_fake_tables()
    orders.all.return_value = [{"id": "recOTHER", "fields": {"order_ref": "NL-OLD"}}]
    with pytest.raises(TxAlreadyUsed):
        c.mark_order_paid("recNEW", "0xabc", "2026-11-19T00:00:00Z")
    orders.update.assert_not_called()


def test_the_same_order_can_be_marked_again():
    c, orders, _ = _client_with_fake_tables()
    orders.all.return_value = [{"id": "recSAME", "fields": {"order_ref": "NL-1"}}]
    c.mark_order_paid("recSAME", "0xabc", "2026-11-19T00:00:00Z")
    orders.update.assert_called_once()


def test_watcher_does_not_mark_paid_with_a_taken_transaction():
    import agents.payment_watcher as pw
    from core.airtable_client import TxAlreadyUsed
    order = {"id": "recA", "createdTime": datetime.now(timezone.utc).isoformat(),
             "fields": {"order_ref": "NL-A", "coin": "USDT", "expected_amount": 95.01}}
    with mock.patch.object(pw, "airtable") as at, \
         mock.patch.object(pw.crypto_verify, "verify_payment",
                           return_value={"tx_hash": "0xabc", "amount": 95.01}), \
         mock.patch("agents.messaging_agent._wallet_address", return_value="0x0"), \
         mock.patch.object(pw, "_flag_tx_taken") as flag:
        at.get_awaiting_orders.return_value = [order]
        at.mark_order_paid.side_effect = TxAlreadyUsed("tx already settles NL-B")
        out = pw.check_awaiting_payments()
    assert out["paid"] == 0
    flag.assert_called_once()


# ── Stale quotes ─────────────────────────────────────────────────────────────

def _awaiting(days_old, **extra):
    made = datetime.now(timezone.utc) - timedelta(days=days_old)
    return {"id": f"rec{days_old}", "createdTime": made.isoformat().replace("+00:00", "Z"),
            "fields": {"order_ref": f"NL-{days_old}", "coin": "USDT",
                       "expected_amount": 95.01, **extra}}


def test_should_expire_rules():
    import agents.payment_watcher as pw
    assert pw.should_expire(_awaiting(15), 14)
    assert not pw.should_expire(_awaiting(13), 14)
    assert not pw.should_expire(_awaiting(60, payment_flagged=True), 14)
    assert not pw.should_expire(_awaiting(60), 0)            # 0 disables expiry
    assert not pw.should_expire({"id": "x", "fields": {}}, 14)  # unknown age: keep


def _run_watcher(orders, covers=True, fresh_status="awaiting"):
    import agents.payment_watcher as pw
    with mock.patch.object(pw, "airtable") as at, \
         mock.patch.object(pw.crypto_verify, "verify_payment", return_value=None), \
         mock.patch.object(pw.crypto_verify, "scan_covers", return_value=covers), \
         mock.patch("agents.messaging_agent._wallet_address", return_value="0x0"):
        at.get_awaiting_orders.return_value = orders
        at.orders.get.side_effect = lambda rid: {"id": rid, "fields": {"payment_status": fresh_status}}
        out = pw.check_awaiting_payments()
    return out, at


def test_watcher_expires_old_unpaid_quotes_only():
    out, at = _run_watcher([_awaiting(40), _awaiting(2)])
    assert out["expired"] == 1
    at.orders.update.assert_called_once_with("rec40", {"payment_status": "failed"})


def test_no_expiry_unless_the_chain_scan_reaches_back():
    # None from the verifier may be an outage or a payment older than the latest
    # page of transfers — silence is not proof of non-payment.
    out, at = _run_watcher([_awaiting(40)], covers=False)
    assert out["expired"] == 0
    at.orders.update.assert_not_called()


def test_no_expiry_if_the_order_was_paid_meanwhile():
    out, at = _run_watcher([_awaiting(40)], fresh_status="paid")
    assert out["expired"] == 0
    at.orders.update.assert_not_called()


@pytest.mark.parametrize("payload,covers", [
    ({"status": "0", "message": "No transactions found", "result": []}, True),
    ({"status": "1", "result": [{"timeStamp": "1700000000"}] * 3}, True),        # whole history
    ({"status": "1", "result": [{"timeStamp": str(2_000_000_000)}] * 25}, False),  # page too recent
    ({"status": "1", "result": [{"timeStamp": "1600000000"}] * 25}, True),       # page reaches back
    ({"status": "0", "message": "NOTOK", "result": "Max rate limit reached"}, False),
    (None, False),                                                               # fetch failed
])
def test_scan_covers_usdt(monkeypatch, payload, covers):
    from core import crypto_verify as cv
    from config import settings
    monkeypatch.setattr(settings, "etherscan_api_key", "k", raising=False)
    monkeypatch.setattr(cv, "_get", lambda url, timeout=12: payload)
    assert cv.scan_covers("USDT", "0xabc", 1_700_000_000 + 7200) is covers


def test_restored_update_order_writes_the_flag():
    c, orders, _ = _client_with_fake_tables()
    c.update_order("recX", payment_flagged=True)
    orders.update.assert_called_once_with("recX", {"payment_flagged": True})


# ── Payout trigger ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("trigger,expect_clause", [("paid", False), ("shipped", True)])
def test_payout_trigger(monkeypatch, trigger, expect_clause):
    from config import settings
    monkeypatch.setattr(settings, "payout_trigger", trigger)
    c, orders, _ = _client_with_fake_tables()
    orders.all.return_value = []
    c.get_orders_awaiting_warehouse_fee()
    formula = orders.all.call_args.kwargs["formula"]
    assert ("{tracking_sent}" in formula) is expect_clause


# ── What Lily says about us ──────────────────────────────────────────────────

def test_lily_no_longer_claims_to_be_the_manufacturer_or_a_human():
    import agents.messaging_agent as ma
    prompt = ma._build_order_prompt("china")
    assert "We are the lab — the manufacturer" not in prompt
    assert "REAL PERSON" not in prompt and "it is just me, Lily" not in prompt
    assert "Never claim to be human" in prompt
    assert "Chinese research-peptide lab" not in ma._RELAY_PROMPT


def test_proof_media_makes_no_live_lab_claim():
    from core.proof_media import MANIFEST_PATH
    entries = json.loads(MANIFEST_PATH.read_text())
    assert "lab_paper" not in {e["key"] for e in entries}
    text = " ".join(e["description"] for e in entries).lower()
    for claim in ("today's", "currently-operating", "we make the product in-house", "real inventory"):
        assert claim not in text


# ── Restart audit (read-only) ────────────────────────────────────────────────

def test_restart_audit_runs_and_writes_nothing(capsys):
    import tools.restart_audit as ra
    old = _awaiting(40)
    paid = {"id": "recP", "createdTime": "2026-09-01T00:00:00.000Z",
            "fields": {"order_ref": "NL-P", "payment_status": "paid", "total_price": 300,
                       "product": "2x Retatrutide 10mg", "paid_at": "2026-09-01T00:00:00Z"}}
    with mock.patch("core.airtable_client.airtable") as at:
        at.table.return_value.all.return_value = [_lot("A1", "RT10")]
        at.get_awaiting_orders.return_value = [old]
        at.orders.all.return_value = [paid]
        assert ra.main() == 0
    out = capsys.readouterr().out
    assert "WILL EXPIRE" in out and "NL-P" in out and "RT10" in out
    at.orders.update.assert_not_called()
    at.orders.create.assert_not_called()


# ── Twilio webhook signature ─────────────────────────────────────────────────

def test_twilio_signature_accepts_the_public_url_and_rejects_forgeries(monkeypatch):
    from twilio.request_validator import RequestValidator
    from core import twilio_signature as ts
    token = "test-auth-token"
    form = {"From": "whatsapp:+15550001111", "Body": "hi"}
    public = "https://peptide-agents-production.up.railway.app"
    good = RequestValidator(token).compute_signature(public + "/sms", form)
    # Railway hands Flask an http:// URL on an internal host; the public base still matches.
    urls = ts.candidate_urls("http://10.0.0.5:8080/sms", "/sms?", "10.0.0.5:8080", "http", public)
    assert ts.is_valid(urls, form, good, token)
    assert not ts.is_valid(urls, {**form, "Body": "forged"}, good, token)
    assert not ts.is_valid(urls, form, "", token)


def test_twilio_log_mode_never_refuses(monkeypatch):
    from config import settings
    from core import twilio_signature as ts
    req = SimpleNamespace(url="http://h/sms", full_path="/sms?", path="/sms",
                          headers={"Host": "h"}, form=SimpleNamespace(to_dict=lambda: {}))
    monkeypatch.setattr(settings, "twilio_signature_mode", "log")
    assert ts.allow(req)
    monkeypatch.setattr(settings, "twilio_signature_mode", "enforce")
    assert not ts.allow(req)


# Testing is on a ROLLING basis (Jordan, 2026-11-29). The §39 promise — every
# lot tested, nothing on sale until its report is in — is not true, so it is gone
# whether the gate is on or off; tests/test_us_shipping.py scans the rest.
_OLD_TESTING_PROMISES = ("nothing goes on sale until its test report",
                         "Every lot is sent for third-party testing",
                         "only sell stock whose lot has passed",
                         "new stock is being tested")


def test_lily_says_rolling_testing_with_the_gate_on(gate_on):
    import agents.messaging_agent as ma
    gate_on([])
    p = ma._build_order_prompt("china")
    assert "third-party testing on a rolling basis" in p
    assert not [s for s in _OLD_TESTING_PROMISES if s in p]
    gate_on([_lot("A1", "RT10")])
    p = ma._build_order_prompt("china")
    assert not [s for s in _OLD_TESTING_PROMISES if s in p]


def test_lily_says_rolling_testing_with_the_gate_off():
    import agents.messaging_agent as ma
    p = ma._build_order_prompt("china")
    assert "third-party testing on a rolling basis" in p
    assert not [s for s in _OLD_TESTING_PROMISES if s in p]


# ── Review fixes ─────────────────────────────────────────────────────────────

def test_deal_codes_are_gated_too(gate_on):
    import agents.messaging_agent as ma
    gate_on([])
    with mock.patch.object(ma, "airtable") as at, mock.patch.object(ma, "_notify_operators"):
        at.is_promo_redeemed.return_value = False
        reply = ma._start_deal("+15550009995", "DIEGO26", [], None)
    assert "out of stock" in reply
    assert "+15550009995" not in ma._pending_deals


def test_reactive_path_never_announces_an_unrecorded_payment():
    import inspect
    import agents.messaging_agent as ma
    src = inspect.getsource(ma)
    block = src[src.index("except TxAlreadyUsed as e:"):]
    block = block[:block.index("if res:")]
    assert "res = None" in block.split("except Exception as e:")[1]


def test_unknown_released_sku_puts_nothing_on_sale(gate_on):
    gate_on([_lot("A1", "RT10X"), _lot("U1", "RT20", wh="US", rid="r2")])  # typo; China-only under US
    assert stock.available_skus("china") == set()
    assert ("china", "RT10X") in stock.unknown_skus()


def test_extra_lot_rows_do_not_stop_the_spreadsheet(gate_on):
    import agents.messaging_agent as ma
    from core.pricing import CATALOG
    gate_on([_lot(f"L{i}", it["sku"], rid=f"r{i}") for i, it in enumerate(CATALOG)]
            + [_lot("X", "NOTASKU", rid="rx")])
    with mock.patch.object(ma, "twilio_client") as tw:
        ma._send_price_list("whatsapp:+15550009996", "china")
    assert "media_url" in tw.messages.create.call_args.kwargs


def test_cold_callers_wait_for_the_first_read(monkeypatch):
    import threading
    monkeypatch.setattr(stock, "gate_enabled", lambda: True)
    stock._reset_for_tests()
    started, release = threading.Event(), threading.Event()

    def slow_reader():
        started.set()
        release.wait(2)
        return [_lot("A1", "RT10")]
    monkeypatch.setattr(stock, "_read_airtable", slow_reader)
    first = threading.Thread(target=stock.available_skus, args=("china",))
    first.start()
    started.wait(2)
    result = {}
    second = threading.Thread(target=lambda: result.setdefault("v", stock.available_skus("china")))
    second.start()
    release.set()
    first.join(3)
    second.join(3)
    assert result["v"] == {"RT10"}


def test_tx_hash_lookup_is_case_insensitive_and_injection_safe():
    c, orders, _ = _client_with_fake_tables()
    orders.all.return_value = []
    c.tx_hash_used_elsewhere("0xABCdef", "rec1")
    assert orders.all.call_args.kwargs["formula"] == "LOWER({tx_hash})='0xabcdef'"
    orders.all.reset_mock()
    assert c.tx_hash_used_elsewhere("abc\\' OR 1", "rec1") == ""
    orders.all.assert_not_called()
