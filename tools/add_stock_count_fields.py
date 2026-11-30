"""One-time (idempotent): the two Airtable fields stock counting needs (HANDOFF §46).

    Lots.vials_remaining   number   vials left to sell in a lot. Paid orders count
                                    it down; the lot goes `sold out` at zero. Blank:
                                    the lot starts at kits_received x 10.
    Orders.stock_taken     long text  what each paid US order took off which lot.
                                    Non-empty = already counted (never counted twice).

    python3 tools/add_stock_count_fields.py           # create whichever is missing
    python3 tools/add_stock_count_fields.py --check   # read-only: say what is missing

Until BOTH exist the app does not count at all (core/inventory.py checks the schema),
so this can run before or after a deploy. Once they exist, counting starts within the
hour without a redeploy. A production schema change: run it only on Jordan's OK.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config import settings  # noqa: E402

FIELDS = {
    "Lots": {"name": "vials_remaining", "type": "number", "options": {"precision": 0},
             "description": "Vials left to sell (HANDOFF §46). Counted down automatically "
                            "when an order is paid; the lot is set to sold out at 0. Blank = "
                            "start from kits_received x 10. Correct it here if the shelf "
                            "disagrees."},
    "Orders": {"name": "stock_taken", "type": "multilineText",
               "description": "What this paid US order took off which lot (HANDOFF §46). "
                              "Written once by the app; non-empty means already counted. "
                              "PENDING = a count in progress; CHECK BY HAND = see the text."},
}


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
    missing = 0
    for table, field in FIELDS.items():
        t = tables.get(table)
        if not t:
            print(f"{table}: table not found?!")
            return 1
        have = {f["name"]: f["type"] for f in t["fields"]}
        name = f"{table}.{field['name']}"
        if field["name"] in have:
            print(f"{name}: exists ({have[field['name']]})")
            continue
        if check:
            print(f"{name}: MISSING")
            missing += 1
            continue
        _req("POST", f"/tables/{t['id']}/fields", field)
        print(f"{name}: created")
    return 2 if check and missing else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
