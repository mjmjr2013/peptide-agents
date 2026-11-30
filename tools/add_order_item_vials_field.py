"""One-time (idempotent): the Airtable field single-vial orders need (HANDOFF §49).

    Order Items.vials   number   single vials on this line. A single-vial line is
                                 written as kits 0 + vials n; blank = whole kits only.
                                 Read by the manifest, the payout (which lists a vial
                                 order for a human), the weekly emails and the stock
                                 count (core/inventory).

    python3 tools/add_order_item_vials_field.py           # create it if missing
    python3 tools/add_order_item_vials_field.py --check   # read-only: say if it is missing

The same field as the website card checkout's (tools/add_web_order_fields.py on that
branch, §48 there) — same name, type and precision — so whichever runs first creates it
and the other finds it. Until it exists WhatsApp Lily sends every single-vial order to a
human (agents/messaging_agent._vials_column_ok, re-checked every 10 minutes), so this can
run before or after a deploy. A production schema change: run it only on Jordan's OK.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config import settings  # noqa: E402

TABLE = "Order Items"
FIELD = {"name": "vials", "type": "number", "options": {"precision": 0},
         "description": "Single vials on this line (website and WhatsApp orders, HANDOFF "
                        "§48/§49). kits is 0 on such a line. Blank = whole kits only."}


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
    t = tables.get(TABLE)
    if not t:
        print(f"{TABLE}: table not found?!")
        return 1
    have = {f["name"]: f["type"] for f in t["fields"]}
    name = f"{TABLE}.{FIELD['name']}"
    if FIELD["name"] in have:
        print(f"{name}: exists ({have[FIELD['name']]})")
        return 0
    if check:
        print(f"{name}: MISSING")
        return 2
    _req("POST", f"/tables/{t['id']}/fields", FIELD)
    print(f"{name}: created")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
