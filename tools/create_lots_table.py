"""One-time (idempotent): the Airtable schema the lot gate needs (HANDOFF §39).

Creates the `Lots` table if it is missing, and adds a `lot` text field to
`Order Items` if that is missing. Safe to re-run: anything that already exists
is listed and left alone. Uses the same PAT as the app, through the Meta API,
exactly like tools/create_qa_table.py.

    python3 tools/create_lots_table.py           # create what is missing
    python3 tools/create_lots_table.py --check   # read-only: say what is missing

HOW THE TEAM USES THE TABLE — one row per lot of one SKU at one warehouse:
    lot        the lab's lot / batch number, exactly as on the lab's paperwork
    sku        our SKU (RT10, BC10, …) — the price sheet's SKU column
    warehouse  China | US — where this lot physically is
    status     received → testing → released (or failed) → sold out
    lab        which lab made it
    coa        the third-party test report (attach the PDF), or put a link in coa_url
    kits_received / vials_remaining   (US) how many came in / how many vials are left
A lot is ON SALE only while status = released AND a report is attached or
linked. Everything else is out of stock to Lily, whatever the price sheet says.
A US lot with a count is counted down by paid orders and goes `sold out` at zero
by itself (HANDOFF §46; tools/add_stock_count_fields.py adds the two fields to an
existing base).
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config import settings  # noqa: E402

LOTS = "Lots"
ORDER_ITEMS = "Order Items"
STATUSES = ["received", "testing", "released", "failed", "sold out"]

LOTS_FIELDS = [
    {"name": "lot", "type": "singleLineText"},           # first field = primary
    {"name": "sku", "type": "singleLineText"},
    {"name": "warehouse", "type": "singleSelect",
     "options": {"choices": [{"name": "China"}, {"name": "US"}]}},
    {"name": "status", "type": "singleSelect",
     "options": {"choices": [{"name": s} for s in STATUSES]}},
    {"name": "lab", "type": "singleLineText"},
    {"name": "coa", "type": "multipleAttachments"},
    {"name": "coa_url", "type": "url"},
    {"name": "tested_by", "type": "singleLineText"},
    {"name": "received", "type": "date", "options": {"dateFormat": {"name": "iso"}}},
    {"name": "kits_received", "type": "number", "options": {"precision": 0}},
    {"name": "vials_remaining", "type": "number", "options": {"precision": 0}},   # §46
    {"name": "notes", "type": "multilineText"},
]


def _req(method: str, path: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(
        f"https://api.airtable.com/v0/meta/bases/{settings.airtable_base_id}{path}",
        data=json.dumps(body).encode() if body is not None else None, method=method,
        headers={"Authorization": f"Bearer {settings.airtable_api_key}",
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def main(argv: list[str]) -> int:
    check = "--check" in argv
    tables = {t["name"]: t for t in _req("GET", "/tables")["tables"]}
    missing = []

    if LOTS in tables:
        have = {f["name"] for f in tables[LOTS]["fields"]}
        need = {"lot", "sku", "warehouse", "status", "coa", "coa_url"}
        print(f"{LOTS}: exists ({tables[LOTS]['id']}); fields {sorted(have)}")
        if need - have:
            print(f"  ⚠ missing fields the gate reads: {sorted(need - have)} — add them by hand")
            missing.append(f"{LOTS} fields {sorted(need - have)}")
    elif check:
        print(f"{LOTS}: MISSING")
        missing.append(LOTS)
    else:
        t = _req("POST", "/tables", {"name": LOTS, "fields": LOTS_FIELDS,
                                     "description": "Lot release gate — HANDOFF §39. A SKU is on "
                                                    "sale only while a released lot with a test "
                                                    "report is here."})
        print(f"{LOTS}: created ({t['id']})")

    items = tables.get(ORDER_ITEMS)
    if not items:
        print(f"{ORDER_ITEMS}: table not found?!")
        return 1
    if any(f["name"] == "lot" for f in items["fields"]):
        print(f"{ORDER_ITEMS}.lot: exists")
    elif check:
        print(f"{ORDER_ITEMS}.lot: MISSING")
        missing.append(f"{ORDER_ITEMS}.lot")
    else:
        _req("POST", f"/tables/{items['id']}/fields",
             {"name": "lot", "type": "singleLineText",
              "description": "Released lot(s) on sale when the order was taken (HANDOFF §39)"})
        print(f"{ORDER_ITEMS}.lot: created")

    if check and missing:
        print("missing: " + ", ".join(missing))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
