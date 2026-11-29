from __future__ import annotations
"""What the website may sell right now — the §39 lot gate, as data for the browser.

northlinesupplies.com sells only from the US warehouse, and it must never offer
anything Lily would refuse: a SKU is on sale only while the Airtable `Lots`
table holds a `released` lot of it AT the US warehouse with a test report
(core/stock.py, HANDOFF §39). This module turns that into the small payload the
site reads from GET /api/web/stock (main.py).

Fails closed exactly like the gate: no good read of `Lots` means an empty list,
so the site shows everything as restocking. `LOT_GATE=off` (the escape hatch)
puts every US-sheet SKU on sale, as it does for Lily.

It exposes only which SKUs are on sale — no lot numbers, no stock levels.
"""
from core import stock
from core.price_sheets import US_ROWS

WAREHOUSE = "us"


def us_on_sale() -> dict:
    us_skus = [row[0] for row in US_ROWS]
    available = stock.available_skus(WAREHOUSE)
    if available is None:                       # gate off: everything priced is sellable
        skus = us_skus
    else:
        on_sale = {s.upper() for s in available}
        skus = [s for s in us_skus if s in on_sale]
    return {"ok": True, "warehouse": WAREHOUSE, "gate": available is not None, "skus": skus}
