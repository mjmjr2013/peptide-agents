"""One-time (idempotent): the Orders `shipping` field (2026-11-29).

Since 2026-11-29 a US order ships $15 standard (2-5 business days) OR $30
overnight, and the customer picks. Until then nothing recorded the speed at all —
the US had one service and China's expedited was never written down — so the
warehouse could not tell an overnight order from a standard one. The order now
carries the speed (`core.shipping.shipping_option`: US standard/overnight, China
standard/expedited) and the manifest page shows it on every order.

Plain single-line text on purpose: a single select would reject a value it does
not list, and Airtable turns that into a failed order create.

    python3 tools/add_order_shipping_field.py           # create it if missing
    python3 tools/add_order_shipping_field.py --check   # read-only: say if missing

Without the field the order is still written (core/airtable_client.py drops it
and logs once), so this can run before or after a deploy — but every order taken
before it runs has no speed on the manifest.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config import settings  # noqa: E402

ORDERS = "Orders"
FIELD = {"name": "shipping", "type": "singleLineText",
         "description": "Shipping speed the customer paid for — US: standard ($15) or "
                        "overnight ($30); China: standard or expedited. Shown on the "
                        "warehouse manifest. Written by the order flow (2026-11-29)."}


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
    orders = tables.get(ORDERS)
    if not orders:
        print(f"{ORDERS}: table not found?!")
        return 1
    have = {f["name"]: f["type"] for f in orders["fields"]}
    if FIELD["name"] in have:
        print(f"{ORDERS}.{FIELD['name']}: exists ({have[FIELD['name']]})")
        return 0
    if check:
        print(f"{ORDERS}.{FIELD['name']}: MISSING")
        return 2
    _req("POST", f"/tables/{orders['id']}/fields", FIELD)
    print(f"{ORDERS}.{FIELD['name']}: created")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
