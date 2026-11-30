"""Restart audit — READ-ONLY (HANDOFF §39).

Run before switching sales back on after a pause. Changes nothing; prints what
the system will do with what is already in Airtable the moment it is live:

  1. The lot gate: is the Lots table there, what is on sale at each warehouse,
     and which "released" rows are being ignored (no report, bad warehouse).
  2. Awaiting-payment orders, oldest first — and which ones the payment watcher
     will EXPIRE on its first cycle (unpaid on-chain, older than
     AWAITING_ORDER_MAX_AGE_DAYS, not flagged for review).
  3. Paid orders with no tracking sent — these are on Jason's manifest as
     orders to pack. Any that will never ship need refunding or marking
     `legacy_warehouse` before the next manifest goes out.
  4. The payout and safety settings in force.

    python3 tools/restart_audit.py
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import settings  # noqa: E402


def _age(rec: dict, now: datetime) -> float | None:
    f = rec.get("fields", {})
    stamp = f.get("paid_at") or rec.get("createdTime") or ""
    try:
        return (now - datetime.fromisoformat(stamp.replace("Z", "+00:00"))).total_seconds() / 86400
    except Exception:
        return None


def _fmt_age(d: float | None) -> str:
    return "  ?" if d is None else f"{d:5.0f}d"


def main() -> int:
    from core import stock
    from core.airtable_client import airtable
    from agents.payment_watcher import should_expire

    now = datetime.now(timezone.utc)
    print("=" * 72)
    print(f"RESTART AUDIT — {now:%Y-%m-%d %H:%M} UTC  (read-only, nothing changed)")
    print("=" * 72)

    # 1. Lot gate
    print("\n1. LOT GATE")
    print(f"   LOT_GATE = {'on' if settings.lot_gate else 'OFF (everything priced is sellable)'}")
    try:
        rows = airtable.table(stock.LOTS_TABLE).all()
        lots, rejected = stock.parse_lots(rows)
        print(f"   Lots table: {len(rows)} row(s)")
        for wh in ("china", "us"):
            skus = sorted(lots[wh])
            from core.pricing import sells_at
            skus = [x for x in skus if sells_at(x, wh)]
            print(f"   On sale at {wh.upper():5s}: {len(skus)} SKU(s)" + (f" — {', '.join(skus)}" if skus else ""))
        # US counts (HANDOFF §46): what each released lot has left to sell.
        from core.inventory import lot_rows
        for r in lot_rows(rows):
            if r["warehouse"] == "us" and r["status"] == stock.RELEASED:
                left = (f"{r['count']} vials left" if r["count"] is not None
                        else "NOT counted — sells until set sold out by hand")
                print(f"   US lot {r['lot'] or '?'} / {r['sku'] or '?'}: {left}")
        for r in rejected:
            print(f"   ⚠ IGNORED lot {r['lot'] or '?'} / {r['sku'] or '?'}: {r['reason']}")
        for wh, sku in stock.unknown_skus(lots):
            print(f"   ⚠ IGNORED {sku} at {wh.upper()}: that warehouse's price sheet has no such SKU")
        if settings.lot_gate and not any(lots.values()):
            print("   → Nothing is released, so Lily will tell every buyer we are restocking.")
    except Exception as e:
        print(f"   ✗ Lots table unreadable: {e!r}")
        print("     → run: python3 tools/create_lots_table.py")

    # 2. Awaiting orders
    print("\n2. AWAITING PAYMENT")
    awaiting = sorted(airtable.get_awaiting_orders(), key=lambda r: r.get("createdTime", ""))
    limit = settings.awaiting_order_max_age_days
    print(f"   {len(awaiting)} order(s); expiry limit {limit:g} days")
    will_expire = 0
    for o in awaiting:
        f = o["fields"]
        exp = should_expire(o, limit, now)
        will_expire += exp
        tag = ("WILL EXPIRE if still unpaid and the chain scan reaches back to it" if exp
               else "flagged for payment review" if f.get("payment_flagged") else "")
        print(f"   {_fmt_age(_age(o, now))}  {f.get('order_ref', o['id']):24s} "
              f"{f.get('expected_amount', '')!s:>12} {f.get('coin', ''):4s}  {tag}")
    if will_expire:
        print(f"   → {will_expire} stale quote(s) will be set to failed by the first watcher cycle.")

    # 3. Paid, not shipped
    print("\n3. PAID BUT NO TRACKING SENT")
    paid = airtable.orders.all(formula="AND({payment_status}='paid',NOT({tracking_sent}))")
    paid.sort(key=lambda r: r["fields"].get("paid_at") or r.get("createdTime", ""))
    print(f"   {len(paid)} order(s)")
    for o in paid:
        f = o["fields"]
        flags = [t for t, on in (("legacy", f.get("legacy_warehouse")),
                                 ("fee-paid", f.get("warehouse_fee_paid")),
                                 ("manifested", f.get("manifested"))) if on]
        print(f"   {_fmt_age(_age(o, now))}  {f.get('order_ref', o['id']):24s} "
              f"${float(f.get('total_price') or 0):>9.2f}  {f.get('product', '')[:40]:40s} "
              f"{' '.join(flags)}")
    live = [o for o in paid if not o["fields"].get("legacy_warehouse")]
    if live:
        print(f"   → {len(live)} of these are on Jason's manifest to pack. Any that will not ship:")
        print("     refund the customer, then tick legacy_warehouse so they leave the manifest.")

    # 4. Settings
    print("\n4. SETTINGS IN FORCE")
    print(f"   Payout dry run: {settings.payout_dry_run}   start date: "
          f"{settings.warehouse_fee_start_date or '(unset — payouts fail closed)'}   "
          f"trigger: {settings.payout_trigger}")
    print(f"   Twilio signature check: {settings.twilio_signature_mode}")
    print(f"   Claude model: {settings.claude_model}")
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
