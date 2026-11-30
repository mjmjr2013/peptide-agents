"""Lot release gate — what Lily may sell right now (HANDOFF §39, 2026-11-19).

WHY THIS EXISTS. In autumn 2026 the usual lab closed for a while and a
replacement lab's shipment tested fake. It was caught only because someone sent
it for testing; nothing in this system knew what was physically in stock, so
Lily would have sold it the moment it was on a shelf. The rule now:

    A SKU can be ordered from a warehouse only while the Airtable `Lots` table
    holds a lot of it, AT that warehouse, whose status is `released` and which
    has a test report (COA) attached or linked.

Everything else is out of stock, whatever the price sheet says. Releasing a lot
is a deliberate human act in Airtable (tick it to `released`, attach the
report); selling out is the same act in reverse (`sold out`).

FAILURE MODES, chosen on purpose:
- Airtable unreadable after a good read: keep using the last good read for up
  to STALE_OK_SECONDS. A blip must not take the catalog away mid-conversation.
- Never read successfully, or the last good read is too old: NOTHING is
  sellable. The gate fails closed; an outage of the system of record is not a
  reason to start selling untested stock.
- `LOT_GATE=off`: the gate is bypassed and every priced SKU is sellable, as
  before §39. Escape hatch only.

A released row missing its SKU, warehouse or report is IGNORED, never
half-trusted, and reported by `status()` so the restart audit shows it.

COUNTS (HANDOFF §46, 2026-11-29). A US lot can also carry how many vials are
left (`vials_remaining`; blank means "start from kits_received x 10"). Paid
orders count it down (core/inventory.py) and set the lot `sold out` at zero.
The gate's share of that is one rule: a counted US lot at zero or below is
never on sale, whatever its status says — so even a status write that failed
cannot keep an empty lot selling. A lot with no count at all sells exactly as
before, until a human sets it sold out.

QUANTITY (HANDOFF §47, 2026-11-29). The gate also keeps the rows of its last
good read (`lot_records`), so core.inventory.shortfalls can check an order's
QUANTITY against the counts at quote time, using the same read and no extra API call.
"""
from __future__ import annotations

import threading
import time

from config import settings

LOTS_TABLE = "Lots"
RELEASED = "released"
SOLD_OUT = "sold out"
COUNT_FIELD = "vials_remaining"   # live count of a lot, in vials (HANDOFF §46)
KIT_VIALS = 10                    # a kit is ten vials, at both warehouses
COUNTED_WAREHOUSES = ("us",)      # where lots are counted; China lots keep the §39 rule
CACHE_SECONDS = 300            # re-read Airtable at most every 5 minutes
RETRY_SECONDS = 30             # ...but retry sooner while there is no good read at all
STALE_OK_SECONDS = 6 * 3600    # how long a last-good read outlives failures

_WAREHOUSE_ALIASES = {
    "china": "china", "cn": "china", "chn": "china", "china warehouse": "china",
    "us": "us", "usa": "us", "united states": "us", "us warehouse": "us",
}

_lock = threading.Lock()        # guards _state
_read_lock = threading.Lock()   # one Airtable read at a time
READ_WAIT_SECONDS = 20
_state: dict = {
    "loaded_at": 0.0,      # monotonic time of the last SUCCESSFUL read
    "tried_at": 0.0,       # monotonic time of the last attempt
    "lots": {},            # {"china": {"RT10": ["LOT-A", ...]}, "us": {...}}
    "rejected": [],        # released rows we refused to trust, with the reason
    "uncounted": [],       # released US lots on sale with no count (§46) — never sell out alone
    "records": [],         # the raw Lots rows of the last good read — quantities (§47)
    "error": "",           # last read error, "" when the last read worked
}


def gate_enabled() -> bool:
    return bool(getattr(settings, "lot_gate", True))


def normalize_warehouse(value) -> str:
    """'China' / 'US' / 'USA' / a single-select dict → 'china' | 'us' | ''."""
    if isinstance(value, dict):
        value = value.get("name", "")
    if isinstance(value, list):
        value = value[0] if value else ""
    return _WAREHOUSE_ALIASES.get(str(value or "").strip().lower(), "")


def _text(value) -> str:
    if isinstance(value, dict):
        value = value.get("name", "")
    if isinstance(value, list):
        value = value[0] if value else ""
    return str(value or "").strip()


def has_report(fields: dict) -> bool:
    """A COA is a non-empty `coa` attachment or a `coa_url` that looks like a link."""
    att = fields.get("coa")
    if isinstance(att, list) and any(isinstance(a, dict) and a.get("url") for a in att):
        return True
    url = _text(fields.get("coa_url"))
    return url.lower().startswith(("http://", "https://"))


def _number(value) -> float | None:
    """An Airtable number cell, or None for blank / anything that is not a number."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def lot_count(fields: dict) -> int | None:
    """Vials left in a lot, or None when the lot is not counted (HANDOFF §46).

    `vials_remaining` is the live count. Blank means nobody has counted the lot
    down yet, so it starts at `kits_received` x 10. Both blank: not counted — the
    lot sells until a human sets it sold out, exactly as before counting existed.
    """
    left = _number(fields.get(COUNT_FIELD))
    if left is not None:
        return int(left)
    kits = _number(fields.get("kits_received"))
    if kits is not None:
        return int(round(kits * KIT_VIALS))
    return None


def parse_lots(records: list[dict]) -> tuple[dict, list[dict]]:
    """Airtable `Lots` rows → ({warehouse: {sku: [lot, ...]}}, rejected).

    Pure, so the rules are testable without Airtable. Only rows whose status is
    `released` are considered at all.
    """
    lots: dict[str, dict[str, list[str]]] = {"china": {}, "us": {}}
    rejected: list[dict] = []
    for rec in records:
        f = rec.get("fields", {})
        if _text(f.get("status")).lower() != RELEASED:
            continue
        lot = _text(f.get("lot"))
        sku = _text(f.get("sku")).upper()
        wh = normalize_warehouse(f.get("warehouse"))
        left = lot_count(f) if wh in COUNTED_WAREHOUSES else None
        why = ("no lot number" if not lot else "no SKU" if not sku
               else "warehouse is not China or US" if not wh
               else "no test report (coa / coa_url)" if not has_report(f)
               else "count is 0 (vials_remaining) — set it to sold out, or correct the count"
               if left is not None and left <= 0 else "")
        if why:
            rejected.append({"id": rec.get("id", ""), "lot": lot, "sku": sku, "reason": why})
            continue
        lots[wh].setdefault(sku, [])
        if lot not in lots[wh][sku]:
            lots[wh][sku].append(lot)
    return lots, rejected


def uncounted_lots(records: list[dict]) -> list[dict]:
    """Lots on sale at a counted warehouse that carry no count at all (§46).

    They sell exactly as before counting existed — until a human sets them sold
    out — so the daily health email lists them: a real lot released without
    kits_received or vials_remaining would never sell out by itself."""
    lots, _ = parse_lots(records)
    on_sale = {(wh, sku, lot) for wh, skus in lots.items()
               for sku, names in skus.items() for lot in names}
    out = []
    for rec in records:
        f = rec.get("fields", {})
        wh = normalize_warehouse(f.get("warehouse"))
        lot, sku = _text(f.get("lot")), _text(f.get("sku")).upper()
        if wh in COUNTED_WAREHOUSES and (wh, sku, lot) in on_sale and lot_count(f) is None:
            out.append({"lot": lot, "sku": sku, "warehouse": wh})
    return out


def _read_airtable() -> list[dict]:
    from core.airtable_client import airtable
    return airtable.table(LOTS_TABLE).all()


def refresh(force: bool = False, reader=None) -> None:
    """Re-read the Lots table if the cache is older than CACHE_SECONDS.

    One read at a time. A caller with nothing cached WAITS for a read already in
    flight (up to READ_WAIT_SECONDS) rather than deciding on an empty map — that
    would tell a buyer "restocking" in the first second after every deploy. A
    caller with a cache never waits; it keeps using the cache.
    """
    def due() -> bool:
        wait = CACHE_SECONDS if _state["loaded_at"] else RETRY_SECONDS
        return force or not _state["tried_at"] or time.monotonic() - _state["tried_at"] >= wait

    with _lock:
        cold = not _state["loaded_at"]
        if not cold and not due():
            return
    if cold:
        # Nothing cached: wait for any read already in flight, then read ourselves
        # only if that one did not succeed and a retry is due.
        if not _read_lock.acquire(timeout=READ_WAIT_SECONDS):
            return
    elif not _read_lock.acquire(blocking=False):
        return                              # someone is refreshing; keep the cache
    try:
        with _lock:
            if cold and _state["loaded_at"] and not force:
                return
            if not due():
                return
            _state["tried_at"] = time.monotonic()
        _do_read(reader)
    finally:
        _read_lock.release()


def _do_read(reader) -> None:
    now = time.monotonic()
    try:
        records = (reader or _read_airtable)()
        lots, rejected = parse_lots(records)
        uncounted = uncounted_lots(records)
    except Exception as e:  # noqa: BLE001 — any failure is a failed read
        with _lock:
            _state["error"] = repr(e)[:300]
        print(f"[Stock] Lots table read FAILED: {e!r}")
        return
    with _lock:
        _state.update(loaded_at=now, lots=lots, rejected=rejected, uncounted=uncounted,
                      records=list(records), error="")
    if rejected:
        print(f"[Stock] {len(rejected)} released lot row(s) ignored: "
              + "; ".join(f"{r['lot'] or '?'} ({r['reason']})" for r in rejected[:5]))


def apply_read(records: list[dict]) -> None:
    """Treat Lots rows another caller has just read (and updated) as a fresh read.

    core/inventory.py reads the whole Lots table to count an order down; handing
    the result here costs no API call and makes this process stop selling a lot
    it just emptied at once, instead of at the next 5-minute refresh.
    """
    if not _read_lock.acquire(timeout=READ_WAIT_SECONDS):
        return                      # a read is stuck in flight; the next refresh catches up
    try:
        with _lock:
            _state["tried_at"] = time.monotonic()
        _do_read(lambda: records)
    finally:
        _read_lock.release()


def _current(key: str = "lots"):
    """The lot map to decide with (or, with key="records", the rows it came
    from), or None when the gate must fail closed."""
    refresh()
    with _lock:
        if not _state["loaded_at"]:
            return None
        if time.monotonic() - _state["loaded_at"] > STALE_OK_SECONDS:
            return None
        return _state[key]


def lot_records() -> list[dict] | None:
    """The Lots rows behind the gate's current decision (HANDOFF §47).

    For core.inventory.shortfalls, which checks an order's QUANTITY by dry-running
    the payment-time count against them. It uses the same read as the yes/no
    decision, so a quote costs no API call, and it is refreshed by every paid
    order's count (apply_read). None when the gate is off or has no usable read.
    The gate then decides alone: everything is sellable, or nothing is."""
    if not gate_enabled():
        return None
    rows = _current("records")
    return None if rows is None else list(rows)


def available_skus(warehouse: str) -> set[str] | None:
    """SKUs sellable at a warehouse now. None means the gate is OFF (all sellable);
    an empty set means nothing is."""
    if not gate_enabled():
        return None
    lots = _current()
    if lots is None:
        return set()
    wh = normalize_warehouse(warehouse) or warehouse
    # A released row for a SKU this warehouse does not sell (a typo, a China-only
    # SKU put under US) puts nothing on sale. unknown_skus() reports it.
    from core.pricing import sells_at
    return {sku for sku in lots.get(wh, {}) if sells_at(sku, wh)}


def unknown_skus(lots: dict | None = None) -> list[tuple[str, str]]:
    """(warehouse, sku) for released lots whose SKU that warehouse does not sell."""
    from core.pricing import sells_at
    if lots is None:
        with _lock:
            lots = dict(_state["lots"])
    return [(wh, sku) for wh, skus in lots.items() for sku in skus if not sells_at(sku, wh)]


def is_available(sku: str, warehouse: str) -> bool:
    avail = available_skus(warehouse)
    return True if avail is None else (sku or "").strip().upper() in avail


def released_lots(sku: str, warehouse: str) -> list[str]:
    """Released lot numbers for a SKU at a warehouse — what an order is filled from.
    Recorded on the order item so a bad lot can be traced to the orders it reached."""
    lots = _current() if gate_enabled() else (_state["lots"] or None)
    if not lots:
        return []
    return list(lots.get(normalize_warehouse(warehouse) or warehouse, {})
                .get((sku or "").strip().upper(), []))


def status() -> dict:
    """For the health monitor and the restart audit."""
    with _lock:
        age = (time.monotonic() - _state["loaded_at"]) if _state["loaded_at"] else None
        return {
            "gate": gate_enabled(),
            "loaded": bool(_state["loaded_at"]),
            "age_seconds": round(age) if age is not None else None,
            "error": _state["error"],
            "released": {wh: len(skus) for wh, skus in _state["lots"].items()},
            "rejected": list(_state["rejected"]),
            "uncounted": list(_state["uncounted"]),
        }


def _reset_for_tests() -> None:
    with _lock:
        _state.update(loaded_at=0.0, tried_at=0.0, lots={}, rejected=[], uncounted=[],
                      records=[], error="")
