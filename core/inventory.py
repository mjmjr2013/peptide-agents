from __future__ import annotations
"""Automatic stock counting for the US warehouse (HANDOFF §46, 2026-11-29).

WHY. The lot gate (core/stock.py, §39) only knew WHETHER a lot was on sale —
a released lot with a report meant "in stock", with no quantity. Selling out was
someone remembering to set the lot `sold out` in Airtable, so the website and
Lily kept selling a product after the last vial had gone. This module keeps a
real count:

    Lots.vials_remaining   vials left to sell in a US lot. Blank: the lot
                           starts at kits_received x 10. Both blank: the lot is
                           not counted and sells until a human sets it sold out,
                           exactly as before.
    Orders.stock_taken     what was taken off which lot, written once per order.
                           Non-empty means "already counted" — the idempotency
                           record.

THE UNIT IS THE VIAL. The US warehouse sells single vials and kits of ten; a kit
is ten vials off the shelf. Lily's orders are whole kits (Order Items.kits); a
future website order line may carry `vials` directly, and that wins.

WHEN. Once per order, when payment is confirmed: the payment watcher and the
reactive "I paid" check both call take_for_order() after mark_order_paid. An
order marked paid BY HAND in Airtable (the §27 near-miss review) runs no code, so
an hourly sweep() picks up paid US orders that carry no stock_taken yet.

WHICH LOT. The lots recorded on the order item when it was sold (stock.
released_lots → Order Items.lot) first, then any other released, counted lot of
that SKU at the US warehouse, oldest first. A lot that reaches zero is set to
`sold out` in the same write, and the gate stops selling it at once in this
process (stock.apply_read) and everywhere else within the normal refresh.
More vials paid for than any counted lot holds is OVERSOLD: the count stops at
zero and ops are emailed — the payment is real, so a human decides.

EXACTLY ONCE, IN THREE WRITES. 1) the order is claimed: stock_taken = "PENDING
<time>" plus the planned before→after of every lot, 2) the lots are written in
one batch, as absolute numbers, 3) stock_taken is rewritten as the plain record.
A crash or an Airtable error between 1 and 3 leaves PENDING behind; the sweep
then compares each lot with the plan — at `after`, the write landed; at
`before`, it did not, so it is applied now; anything else means the lot moved
for another reason, and a human is asked to check (CHECK BY HAND), never a guess.
All takes in this process run one at a time (`_lock`): the count is
read-modify-write, and Airtable has no atomic decrement.

EMAIL ONLY. Low stock (a product's counted vials crossing LOW_STOCK_VIALS), sold
out and oversold go to settings.operator_emails. Never WhatsApp: a business-
initiated WhatsApp outside the 24h window is silently dropped (CLAUDE.md).

QUOTA. Per paid US order: the order, its items (one call), the Lots table (one
call, which also refreshes the gate), and three writes. China orders cost
nothing — the watcher passes the fields it already has. The sweep is one read an
hour. A missing field turns counting off (checked once per process by asking
for it on one record) rather than failing every write; STOCK_COUNT=off is the
escape hatch.

BEFORE THE SALE (HANDOFF §47, 2026-11-29). Counting at payment can only notice
an oversell after the money has arrived. shortfalls() asks the same question at
quote time — "if this order were paid now, would any line be SHORT?" — by
running the very same plan() on the gate's current read of Lots. Lily (at
confirm/place) and the card checkout refuse such an order and say what is left.
Unpaid quotes hold nothing (Jordan's call, first to pay gets it), so the
payment-time OVERSOLD email stays for the rare two-buyers-one-kit race.
"""
import json
import re
import threading
import time
from datetime import datetime, timezone

from config import settings
from core import stock

TAKEN_FIELD = "stock_taken"
PENDING = "PENDING"
CHECK = "CHECK BY HAND"
# Orders created before counting existed are never counted: their vials were
# already gone when someone first typed a lot's count in. No US order had ever
# been paid when this shipped (checked 2026-11-29), so this is belt and braces.
COUNTING_SINCE = "2026-11-29T00:00:00Z"
RESOLVE_AFTER_SECONDS = 120     # an interrupted count younger than this may still be running
LOCK_WAIT_SECONDS = 90
SCHEMA_RECHECK_SECONDS = 3600

SWEEP_FORMULA = (
    "AND({payment_status}='paid', LOWER({warehouse})='us', "
    "OR(NOT({stock_taken}), LEFT({stock_taken}, 7)='PENDING'), "
    f"IS_AFTER(CREATED_TIME(), DATETIME_PARSE('{COUNTING_SINCE}')))"
)

_lock = threading.Lock()
_schema: dict = {"ok": False, "checked_at": 0.0, "missing": []}
_RECORD_ID = re.compile(r"^rec[A-Za-z0-9]+$")     # nothing else goes into a formula


# ── Switches ─────────────────────────────────────────────────────────────────

def enabled() -> bool:
    return bool(getattr(settings, "stock_count", True)) and schema_ready()


NEEDED_FIELDS = (("Lots", stock.COUNT_FIELD), ("Orders", TAKEN_FIELD))


def _missing_fields() -> list[str]:
    """Which of the two fields counting needs do not exist, as "Table.field".

    Asks for exactly that field on one record: Airtable 422s with
    UNKNOWN_FIELD_NAME for a field that is not there. A pure read, through the
    data API — NOT the schema API, whose `schema.bases:read` scope the app's
    token may not have (the same reasoning as airtable.payout_fields_missing).
    Any other failure raises: unknown is not the same as missing."""
    at = _airtable()
    missing = []
    for table, name in NEEDED_FIELDS:
        try:
            at.table(table).all(fields=[name], max_records=1)
        except Exception as e:  # noqa: BLE001
            if "UNKNOWN_FIELD_NAME" in str(e) or "Unknown field name" in str(e):
                missing.append(f"{table}.{name}")
            else:
                raise
    return missing


def schema_ready(force: bool = False) -> bool:
    """True once Lots.vials_remaining and Orders.stock_taken exist. Checked once
    per process when they do (two one-record reads); re-checked at most hourly
    while they do not, so the app can be deployed before the fields are created
    and starts counting by itself within the hour after they are."""
    if _schema["ok"] and not force:
        return True
    now = time.monotonic()
    if _schema["checked_at"] and not force and now - _schema["checked_at"] < SCHEMA_RECHECK_SECONDS:
        return False
    _schema["checked_at"] = now
    try:
        missing = _missing_fields()
    except Exception as e:  # noqa: BLE001 — unknown is not ready
        print(f"[Stock] could not check the Airtable fields: {e!r} — counting stays off for now")
        _schema.update(ok=False, missing=[f"(could not check: {repr(e)[:120]})"])
        return False
    _schema.update(ok=not missing, missing=missing)
    if missing:
        print(f"[Stock] counting is OFF until these Airtable fields exist: {', '.join(missing)} "
              f"(python3 tools/add_stock_count_fields.py)")
    return not missing


def _note_error(e: Exception) -> None:
    """A field vanished under us: stop counting and re-check the schema later."""
    if "UNKNOWN_FIELD_NAME" in str(e):
        _schema.update(ok=False, checked_at=time.monotonic())


def status() -> dict:
    return {"enabled": bool(getattr(settings, "stock_count", True)),
            "schema_ok": _schema["ok"], "missing": list(_schema["missing"])}


def is_test_lot(lot: str) -> bool:
    """A checkout-test lot (tools/checkout_test_lots.py names them TEST-…). They are
    documented as tests, so the daily email does not nag about them being uncounted."""
    return str(lot or "").strip().upper().startswith("TEST-")


# ── Pure parts: rows, lines, the plan ────────────────────────────────────────

def lot_rows(records: list[dict]) -> list[dict]:
    """Airtable Lots records → the facts a count needs, one dict per row."""
    rows = []
    for rec in records:
        f = rec.get("fields", {})
        rows.append({
            "id": rec.get("id", ""),
            "lot": stock._text(f.get("lot")),
            "sku": stock._text(f.get("sku")).upper(),
            "warehouse": stock.normalize_warehouse(f.get("warehouse")),
            "status": stock._text(f.get("status")).lower(),
            "report": stock.has_report(f),
            "count": stock.lot_count(f),
            "received": stock._text(f.get("received")),
        })
    return rows


def vials_for_item(fields: dict) -> int:
    """Vials an order line takes off the shelf: kits x 10 PLUS its single `vials`.

    A kit line is {kits: n, vials: 0 or blank}. A single-vial line is {kits: 0,
    vials: n}. WhatsApp's validated lines carry vials 0 on a kit line. Stored
    Order Items carry `vials` only on single-vial lines. Adding the two reads
    every shape right. Until §47 (2026-11-29) this returned `vials` whenever
    that field held any number, so a kit line with vials 0 counted as NO vials
    and would have walked past the quote-time check. Had one been stored that
    way, it would also never have come off its lot when paid. The quote check
    and the payment count both use this one function, so they always agree."""
    kits = max(stock._number(fields.get("kits")) or 0.0, 0.0)
    vials = max(stock._number(fields.get("vials")) or 0.0, 0.0)
    return int(round(kits * stock.KIT_VIALS + vials))


def order_lines(items: list[dict]) -> list[dict]:
    """Order Items records → [{sku, vials, lots}] for the plan."""
    out = []
    for it in items:
        f = it.get("fields", {})
        vials = vials_for_item(f)
        if vials <= 0:
            continue
        lots = [x.strip() for x in str(f.get("lot") or "").split(",") if x.strip()]
        out.append({"sku": stock._text(f.get("supplier_sku")).upper(), "vials": vials, "lots": lots})
    return out


def _on_sale(r: dict) -> bool:
    return r["status"] == stock.RELEASED and r["report"] and bool(r["lot"]) and bool(r["sku"])


def plan(lines: list[dict], rows: list[dict]) -> dict:
    """Which counted US lots an order's vials come off, and what each is left with.

    Returns {"changes": {lot record id: {lot, sku, before, after}},
             "lines":   one per order line — draws, short, uncounted, not_counted,
             "skus":    {sku: {before, after, open_uncounted}} for counted SKUs}.
    Pure: no Airtable, no clock.
    """
    us = [r for r in rows if r["warehouse"] in stock.COUNTED_WAREHOUSES]
    left = {r["id"]: r["count"] for r in us if r["count"] is not None}
    changes: dict[str, dict] = {}
    out: list[dict] = []
    skus: dict[str, dict] = {}

    def drawable(sku: str) -> list[dict]:
        return [r for r in us if r["sku"] == sku and _on_sale(r) and r["count"] is not None]

    for ln in lines:
        sku, need = ln["sku"], ln["vials"]
        mine = [r for r in us if sku and r["sku"] == sku]
        counted = any(r["count"] is not None for r in mine)
        uncounted = [r["lot"] for r in mine if _on_sale(r) and r["count"] is None]
        pool = drawable(sku) if sku else []
        if counted and sku not in skus:
            skus[sku] = {"before": sum(max(left[r["id"]], 0) for r in pool),
                         "after": 0, "open_uncounted": uncounted}
        # The lots this line was sold against first (as recorded), then oldest first.
        rank = {name: i for i, name in enumerate(ln.get("lots") or [])}
        pool.sort(key=lambda r: (rank.get(r["lot"], len(rank)), r["received"] or "9999", r["lot"]))
        rest, draws = need, []
        for r in pool:
            if rest <= 0:
                break
            have = left[r["id"]]
            take = min(max(have, 0), rest)
            if take <= 0:
                continue
            left[r["id"]] = have - take
            rest -= take
            changes.setdefault(r["id"], {"lot": r["lot"], "sku": sku, "before": r["count"]})
            changes[r["id"]]["after"] = left[r["id"]]
            draws.append({"lot": r["lot"], "vials": take, "before": have, "after": have - take})
        out.append({
            "sku": sku, "vials": need, "draws": draws,
            "uncounted": rest if rest > 0 and uncounted else 0,
            "uncounted_lots": uncounted,
            "short": rest if rest > 0 and not uncounted and counted else 0,
            "not_counted": rest if rest > 0 and not uncounted and not counted else 0,
        })
    for sku, s in skus.items():
        s["after"] = sum(max(left[r["id"]], 0) for r in drawable(sku))
    return {"changes": changes, "lines": out, "skus": skus}


# ── Before the sale: is there enough? (HANDOFF §47) ──────────────────────────

def cap_enabled() -> bool:
    return bool(getattr(settings, "stock_cap", True))


def shortfalls(lines: list[dict], warehouse: str) -> list[dict]:
    """The SKUs on an order that would be OVERSOLD if it were paid right now.

    `lines` are [{"sku", "vials"}], any number per SKU. Lines of one SKU are
    added up first, so two lines of RT10 cannot each pass against the same last
    kit. The answer is a dry run of plan(), the same function the payment-time
    count runs, against the gate's current read of Lots (stock.lot_records, so no
    API call): a SKU is short when its released, counted US lots hold fewer vials
    than the order wants. A released lot of it with NO count means no limit, as
    at payment time.

    Returns [{"sku", "wanted", "left"}] in vials, in order of first appearance.
    Empty when nothing is short, and also for China (not counted), with
    LOT_GATE=off (everything sells), with STOCK_CAP=off, and with no usable
    read of Lots. The gate's yes/no check refuses everything in that last case,
    so run the out-of-stock check FIRST.

    Unpaid orders hold nothing (Jordan, 2026-11-29: first to pay gets it).
    """
    if stock.normalize_warehouse(warehouse) not in stock.COUNTED_WAREHOUSES or not cap_enabled():
        return []
    wanted: dict[str, int] = {}
    for ln in lines or []:
        sku = stock._text((ln or {}).get("sku")).upper()
        vials = stock._number((ln or {}).get("vials"))
        if sku and vials is not None and vials > 0:
            wanted[sku] = wanted.get(sku, 0) + int(round(vials))
    if not wanted:
        return []
    records = stock.lot_records()
    if records is None:
        return []
    p = plan([{"sku": sku, "vials": n, "lots": []} for sku, n in wanted.items()],
             lot_rows(records))
    return [{"sku": ln["sku"], "wanted": ln["vials"], "left": ln["vials"] - ln["short"]}
            for ln in p["lines"] if ln["short"] > 0]


def left_text(vials: int) -> str:
    """What is left, said the way a customer buys it: "3 kits", "1 kit",
    "2 kits and 5 single vials", "5 single vials". Shared by Lily and the card
    checkout so both say the same thing."""
    kits, single = divmod(max(int(vials), 0), stock.KIT_VIALS)
    parts = []
    if kits:
        parts.append(f"{kits} kit{'s' if kits != 1 else ''}")
    if single:
        parts.append(f"{single} single vial{'s' if single != 1 else ''}")
    return " and ".join(parts) or "none"


# ── What is written and said ─────────────────────────────────────────────────

def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _line_text(ln: dict) -> str:
    parts = [f"{d['lot']} {d['before']}→{d['after']}" + (" (sold out)" if d["after"] <= 0 else "")
             for d in ln["draws"]]
    if ln["uncounted"]:
        parts.append(f"{ln['uncounted']} from {', '.join(ln['uncounted_lots'])} (not counted)")
    if ln["not_counted"]:
        parts.append("not counted (no lot of it at the US warehouse has a count)")
    if ln["short"]:
        parts.append(f"SHORT {ln['short']} — oversold, ops emailed")
    return f"{ln['sku'] or '(no SKU)'} −{ln['vials']} vials: " + ", ".join(parts)


def record_text(p: dict) -> str:
    """The plain record left on the order (no timestamp)."""
    return "\n".join(_line_text(ln) for ln in p["lines"]) or "nothing to count (no vials on this order)"


def _pending_text(at: str, p: dict, alert: dict | None) -> str:
    data = {"v": 1, "at": at,
            "lots": {rid: [c["before"], c["after"], c["lot"]] for rid, c in p["changes"].items()},
            "text": record_text(p), "alert": alert}
    return (f"{PENDING} {at} — stock count started, not yet confirmed. The hourly stock "
            f"sweep finishes it; please do not edit.\n" + json.dumps(data, ensure_ascii=False))


def _names() -> dict[str, str]:
    from core.pricing import US_CATALOG
    return {r["sku"]: r["sheet_label"] for r in US_CATALOG}


def _vials(n: int) -> str:
    kits, single = divmod(max(n, 0), stock.KIT_VIALS)
    if not kits:
        return f"{n} vials (less than a kit)"
    return (f"{n} vials ({kits} full kit{'s' if kits != 1 else ''}"
            + (f" and {single} single vial{'s' if single != 1 else ''})" if single else ")"))


_RELEASE_HOWTO = ("To restock: Airtable → Lots → a new row with the lot number, SKU, warehouse US "
                  "and kits_received (or vials_remaining), attach or link the report, status "
                  "released. It goes on sale within about 5 minutes.")


def alert_for(p: dict, ref: str) -> dict | None:
    """The one ops email this order calls for, or None: oversold, sold out, or a
    product's counted vials crossing LOW_STOCK_VIALS (so it is sent once per
    crossing, not on every later sale)."""
    low_at = int(getattr(settings, "low_stock_vials", 20))
    names = _names()
    short = [ln for ln in p["lines"] if ln["short"]]
    gone = [(k, s) for k, s in p["skus"].items() if s["before"] > 0 and s["after"] <= 0]
    low = [(k, s) for k, s in p["skus"].items() if s["before"] > low_at >= s["after"] > 0]
    if not (short or gone or low):
        return None
    label = lambda sku: f"{sku} ({names.get(sku, 'not on the US list')})"  # noqa: E731
    sections = []
    if short:
        sections.append(
            f"OVERSOLD. Order {ref} is PAID for more vials than any counted lot holds:\n"
            + "\n".join(f"  - {label(ln['sku'])}: paid for {ln['vials']} vials, "
                        f"{ln['short']} short" for ln in short)
            + "\n\nCheck the shelf. If the count was wrong, correct vials_remaining on the lot. "
              "If we really are out, contact the customer — ship when new stock arrives, or "
              "refund. The order's stock_taken field says what was taken from which lot.")
    if gone:
        rows = []
        for sku, s in gone:
            if s["open_uncounted"]:
                rows.append(f"  - {label(sku)}: its counted lots are empty, but lot "
                            f"{', '.join(s['open_uncounted'])} (not counted) is still released, so "
                            f"it is STILL ON SALE")
            else:
                rows.append(f"  - {label(sku)}: sold out — now OFF SALE on the website, on "
                            f"WhatsApp and in the website chat (within about 5 minutes)")
        sections.append(f"SOLD OUT after order {ref}:\n" + "\n".join(rows) + "\n\n" + _RELEASE_HOWTO)
    if low:
        sections.append(
            f"LOW STOCK (at or under {low_at} vials) after order {ref}:\n"
            + "\n".join(f"  - {label(sku)}: {_vials(s['after'])} left" for sku, s in low)
            + "\n\n" + _RELEASE_HOWTO)
    if short:
        subject = f"⚠️ OVERSOLD — {ref}: " + ", ".join(f"{ln['sku']} {ln['short']} vials short"
                                                    for ln in short)
    elif gone:
        subject = "Sold out: " + ", ".join(sku for sku, _ in gone) + f" (order {ref})"
    else:
        subject = "Low stock: " + ", ".join(f"{sku} {s['after']} vials left" for sku, s in low)
    body = ("\n\n".join(sections)
            + "\n\nCounted automatically when the order was paid (HANDOFF §46). The lot's "
              "vials_remaining in Airtable is the count; edit it there if the shelf disagrees.\n")
    return {"subject": subject, "body": body}


def _email(alert: dict | None) -> None:
    if not alert:
        return
    try:
        from agents.weekly_report import _send_email
        _send_email(alert["subject"], alert["body"], [], recipients=settings.operator_emails)
    except Exception as e:  # noqa: BLE001 — never let an email break the count
        print(f"[Stock] alert email failed: {e!r}")


# ── Airtable ─────────────────────────────────────────────────────────────────

def _airtable():
    from core.airtable_client import airtable
    return airtable


def _read_lots() -> list[dict]:
    return _airtable().table(stock.LOTS_TABLE).all()


def _read_items(order_fields: dict) -> list[dict]:
    ids = [i for i in (order_fields.get("Order Items") or []) if _RECORD_ID.match(str(i))]
    if not ids:
        return []
    formula = "OR(" + ",".join(f"RECORD_ID()='{i}'" for i in ids) + ")"
    return _airtable().order_items.all(formula=formula)


def _write_lots(records: list[dict], new_counts: dict[str, int]) -> None:
    """One batch write: each lot's absolute new count, and `sold out` at zero.
    Applied to `records` too, so the gate can be refreshed from them."""
    if not new_counts:
        return
    updates = []
    for rid, after in new_counts.items():
        f = {stock.COUNT_FIELD: max(int(after), 0)}
        if after <= 0:
            f["status"] = stock.SOLD_OUT
        updates.append({"id": rid, "fields": f})
    _airtable().table(stock.LOTS_TABLE).batch_update(updates)
    by_id = {r.get("id"): r for r in records}
    for u in updates:
        if u["id"] in by_id:
            by_id[u["id"]].setdefault("fields", {}).update(u["fields"])


def _set_marker(order_id: str, text: str) -> None:
    _airtable().orders.update(order_id, {TAKEN_FIELD: text})


# ── The take ─────────────────────────────────────────────────────────────────

def _is_us(fields: dict) -> bool:
    return stock.normalize_warehouse(fields.get("warehouse")) in stock.COUNTED_WAREHOUSES


def _after_counting_began(order: dict) -> bool:
    try:
        made = datetime.fromisoformat(str(order.get("createdTime", "")).replace("Z", "+00:00"))
        since = datetime.fromisoformat(COUNTING_SINCE.replace("Z", "+00:00"))
    except ValueError:
        return False                    # unknown age: never count it
    return made >= since


def take_for_order(order_id: str, fields: dict | None = None) -> dict:
    """Count one paid order off the US lots — once. Never raises.

    `fields` are the order's fields if the caller already has them; a China order
    is then skipped without a single API call. Returns {"status": ...}: taken,
    done (already counted), skipped, off, busy, conflict or error."""
    if fields is not None and not _is_us(fields):
        return {"status": "skipped", "why": "not a US order"}
    try:
        if not enabled():
            return {"status": "off"}
    except Exception as e:  # noqa: BLE001
        print(f"[Stock] counting switch failed: {e!r}")
        return {"status": "off"}
    if not _lock.acquire(timeout=LOCK_WAIT_SECONDS):
        return {"status": "busy"}
    try:
        return _take(order_id)
    except Exception as e:  # noqa: BLE001 — the sweep retries; never break a payment flow
        _note_error(e)
        print(f"[Stock] count for order {order_id} FAILED: {e!r}")
        return {"status": "error", "error": repr(e)[:300]}
    finally:
        _lock.release()


def _take(order_id: str) -> dict:
    order = _airtable().orders.get(order_id)
    f = order.get("fields", {})
    ref = f.get("order_ref") or order_id
    if (f.get("payment_status") or "") != "paid":
        return {"status": "skipped", "why": "not paid"}
    if not _is_us(f):
        return {"status": "skipped", "why": "not a US order"}
    if not _after_counting_began(order):
        return {"status": "skipped", "why": "placed before counting began"}
    marker = str(f.get(TAKEN_FIELD) or "").strip()
    if marker and not marker.startswith(PENDING):
        return {"status": "done"}
    records = _read_lots()
    if marker:
        return _resume(order_id, ref, marker, records)

    p = plan(order_lines(_read_items(f)), lot_rows(records))
    alert = alert_for(p, ref)
    if p["changes"]:
        _set_marker(order_id, _pending_text(_now_iso(), p, alert))      # 1. claim
        _write_lots(records, {rid: c["after"] for rid, c in p["changes"].items()})  # 2. lots
    _email(alert)
    _set_marker(order_id, record_text(p) + f"\ncounted {_now_iso()}")   # 3. the record
    stock.apply_read(records)       # a fresh Lots read, with our writes in it: free gate refresh
    print(f"[Stock] {ref} counted: " + record_text(p).replace("\n", " | "))
    return {"status": "taken", "changes": len(p["changes"]),
            "short": sum(ln["short"] for ln in p["lines"])}


def _resume(order_id: str, ref: str, marker: str, records: list[dict]) -> dict:
    """Finish a count that was interrupted between its claim and its record."""
    head, _, rest = marker.partition("\n")
    m = re.match(rf"{PENDING} (\S+)", head)
    try:
        at = datetime.fromisoformat(m.group(1).replace("Z", "+00:00")) if m else None
        data = json.loads(rest)
    except (ValueError, TypeError):
        at, data = None, None
    if at and (datetime.now(timezone.utc) - at).total_seconds() < RESOLVE_AFTER_SECONDS:
        return {"status": "busy"}       # it may still be running somewhere (a deploy overlap)
    counts = {r["id"]: r["count"] for r in lot_rows(records)}
    todo, conflicts = {}, []
    for rid, (before, after, lot) in ((data or {}).get("lots") or {}).items():
        now = counts.get(rid, "gone")
        if now == after:
            continue                    # that write landed
        if now == before:
            todo[rid] = after           # it did not: apply it now
        else:
            conflicts.append(f"lot {lot}: expected {before} (not taken) or {after} (taken), "
                             f"found {'no such row' if now == 'gone' else now}")
    if data is None or conflicts:
        why = "; ".join(conflicts) or "the pending record could not be read"
        _set_marker(order_id, f"{CHECK} — a stock count for this order was interrupted and "
                              f"cannot be finished safely: {why}. Nothing more was written. Check "
                              f"vials_remaining on the lot(s), then replace this text with a note.")
        _email({"subject": f"⚠️ Stock count needs a human — {ref}",
                "body": f"The stock count for order {ref} was interrupted, and the lots have "
                        f"changed since, so it was NOT finished automatically:\n\n  {why}\n\n"
                        f"Open the order and its lot(s) in Airtable, set vials_remaining to "
                        f"what is really on the shelf, and replace the order's stock_taken text "
                        f"with a short note so it is not counted again (HANDOFF §46).\n"})
        print(f"[Stock] {ref}: interrupted count NOT finished — {why}")
        return {"status": "conflict", "why": why}
    _write_lots(records, todo)
    _email(data.get("alert"))
    _set_marker(order_id, f"{data.get('text') or ''}\ncounted {_now_iso()} (resumed)")
    stock.apply_read(records)
    print(f"[Stock] {ref}: interrupted count finished ({len(todo)} lot write(s) re-applied)")
    return {"status": "taken", "resumed": True, "changes": len(todo)}


def sweep() -> dict:
    """Hourly: count paid US orders that have no stock record yet (marked paid by
    hand, or an earlier count failed) and finish interrupted ones. One read when
    there is nothing to do. Never raises."""
    try:
        if not enabled():
            return {"status": "off"}
        orders = _airtable().orders.all(formula=SWEEP_FORMULA, fields=["order_ref"])
    except Exception as e:  # noqa: BLE001
        _note_error(e)
        print(f"[Stock] sweep read failed: {e!r}")
        return {"status": "error"}
    out = {"found": len(orders), "taken": 0, "other": 0}
    for o in orders:
        res = take_for_order(o["id"])
        out["taken" if res.get("status") == "taken" else "other"] += 1
    return out
