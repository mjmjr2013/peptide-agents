"""Checkout-flow test stock: put Retatrutide 10/20/30/60 mg on sale at the US warehouse,
and take it off again (HANDOFF §43).

The lot gate (HANDOFF §39) sells a SKU only while the Airtable `Lots` table holds a
`released` lot of it with a test report. These rows are TEST lots — named, labelled and
noted as such — and their `coa_url` is the lab-results page standing in for a report,
which the notes say plainly. While they are released, Retatrutide is on sale to
EVERYONE, on the website and through Lily.

    python3 tools/checkout_test_lots.py --check   # read-only: list the test lots
    python3 tools/checkout_test_lots.py           # create any that are missing (released)
    python3 tools/checkout_test_lots.py --end     # set every test lot to `sold out`
    python3 tools/checkout_test_lots.py --count 10  # give every test lot 10 vials (HANDOFF §46)

With a count, a test order is counted down like a real one and the lot goes `sold out`
by itself at zero (needs Lots.vials_remaining — tools/add_stock_count_fields.py).
The site and Lily see a change within about five minutes. Prints lot names and statuses only.
"""
from __future__ import annotations

import json
import sys
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config import settings  # noqa: E402

SKUS = ["RT10", "RT20", "RT30", "RT60"]
TAG = "TEST-CHECKOUT-20261129"
NOTE = ("Checkout-flow TEST (Jordan, 2026-11-29). Not a real lot, and coa_url is a placeholder "
        "(the lab results page), not a test report. Set status to 'sold out' when the test is done.")


def _call(method: str, url: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(
        url, method=method, data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {settings.airtable_api_key}",
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def _url() -> str:
    return f"https://api.airtable.com/v0/{settings.airtable_base_id}/Lots"


def test_lots() -> list[dict]:
    q = urllib.parse.urlencode({"filterByFormula": f"FIND('{TAG}', {{lot}})"})
    return _call("GET", f"{_url()}?{q}").get("records", [])


def main(argv: list[str]) -> int:
    rows = test_lots()
    if "--check" in argv:
        for r in rows:
            f = r["fields"]
            print(f.get("lot"), f.get("sku"), f.get("warehouse"), f.get("status"))
        print(f"{len(rows)} test lot(s)")
        return 0
    if "--end" in argv:
        recs = [{"id": r["id"], "fields": {"status": "sold out"}} for r in rows]
        if recs:
            _call("PATCH", _url(), {"records": recs})
        print(f"set {len(recs)} test lot(s) to sold out")
        return 0
    if "--count" in argv:
        try:
            n = int(argv[argv.index("--count") + 1])
        except (IndexError, ValueError):
            print("usage: --count <vials>, e.g. --count 10")
            return 1
        recs = [{"id": r["id"], "fields": {"vials_remaining": max(n, 0)}} for r in rows]
        for i in range(0, len(recs), 10):                 # Airtable: 10 records per request
            _call("PATCH", _url(), {"records": recs[i:i + 10]})
        print(f"set {len(recs)} test lot(s) to {max(n, 0)} vials")
        return 0
    have = {r["fields"].get("sku") for r in rows}
    new = [{"fields": {"lot": f"{TAG}-{sku}", "sku": sku, "warehouse": "US", "status": "released",
                       "coa_url": "https://northlinesupplies.com/coa/", "lab": "TEST",
                       "received": date.today().isoformat(), "notes": NOTE}}
           for sku in SKUS if sku not in have]
    if new:
        for r in _call("POST", _url(), {"records": new}).get("records", []):
            print("created", r["fields"].get("lot"), r["fields"].get("status"))
    print(f"{len(have)} already existed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
