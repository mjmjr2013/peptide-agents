"""HANDOFF §34 QA-3: a customer sent a payment screenshot for a $189.17 order,
Lily said "checking with finance", and while that on-chain check was still in
flight (pend["verifying"] is True — HANDOFF §5/§27's per-order unique-amount
matching relies on a single order being live at a time) the customer sent their
shipping address early. That message wasn't a payment ping, so it was routed
into the ordinary ordering flow, which decided to "place" the same order again:
it superseded the order actually being verified and issued a NEW, different
payment amount ($190.11 instead of $190.01) seconds after the real payment had
already gone out. The original payment was confirmed a couple of minutes later
(the background check wasn't affected), but a second, orphaned unpaid order was
left behind, and the address-collection pointer no longer pointed at the right
order, so the customer's already-given address had to be asked for again.

Fix: `_handle_ordering`'s "place" action now refuses to create a new order for
a phone whose pending payment is currently `verifying` — it asks the customer
to wait for the in-flight confirmation instead of superseding it. This only
gates the narrow window while an on-chain check is actually running; once it
resolves (paid or not), "place" behaves exactly as before.
"""
from __future__ import annotations
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def _response(text: str):
    return SimpleNamespace(content=[SimpleNamespace(text=text)])


def _place_json(product="Retatrutide", spec="10mg"):
    return json.dumps({
        "action": "place",
        "reply_message": "",
        "line_items": [{"product": product, "spec": spec, "quantity_kits": 1}],
        "shipping": "standard",
        "coin": "USDT",
    })


def test_place_is_blocked_while_this_phones_payment_is_verifying():
    import agents.messaging_agent as ma
    phone = "+15550001111"
    ma._pending_payments[phone] = {"order_id": "recOLD", "coin": "USDT",
                                   "expected": 0.1, "verifying": True}
    try:
        with mock.patch.object(ma.claude, "create", return_value=_response(_place_json())), \
             mock.patch.object(ma, "airtable") as at:
            reply = ma._handle_ordering(
                phone, [{"role": "user", "content": "Address: 123 Main St, City, ST 00000, USA"}], None)
        assert "still confirming your last payment" in reply
        at.get_awaiting_order_for_phone.assert_not_called()
        at.create_pending_order.assert_not_called()
    finally:
        ma._pending_payments.pop(phone, None)


def test_place_proceeds_normally_with_no_payment_in_flight():
    """Guard must not fire for an ordinary new order — no pending payment at all."""
    import agents.messaging_agent as ma
    phone = "+15550002222"
    ma._pending_payments.pop(phone, None)
    with mock.patch.object(ma.claude, "create",
                           return_value=_response(_place_json(product="Not A Real Product", spec="99mg"))), \
         mock.patch.object(ma, "_enter_manual_mode") as enter_manual:
        reply = ma._handle_ordering(phone, [{"role": "user", "content": "..."}], None)
    enter_manual.assert_called_once()
    assert "still confirming your last payment" not in reply


def test_place_proceeds_normally_once_verification_has_resolved():
    """Guard must not fire once the in-flight check is done (verifying flips back
    to False in the background thread's `finally`) — renegotiation afterwards is
    unaffected."""
    import agents.messaging_agent as ma
    phone = "+15550003333"
    ma._pending_payments[phone] = {"order_id": "recOLD", "coin": "USDT",
                                   "expected": 0.1, "verifying": False}
    try:
        with mock.patch.object(ma.claude, "create",
                               return_value=_response(_place_json(product="Not A Real Product", spec="99mg"))), \
             mock.patch.object(ma, "_enter_manual_mode") as enter_manual:
            reply = ma._handle_ordering(phone, [{"role": "user", "content": "..."}], None)
        enter_manual.assert_called_once()
        assert "still confirming your last payment" not in reply
    finally:
        ma._pending_payments.pop(phone, None)
