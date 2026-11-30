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

QUANTITY (HANDOFF §47). The card checkout refuses a cart that asks for more vials
than a product has left, before any charge (Jordan, 2026-11-29: block at card
checkout, show no stock numbers on the shop). `cart_shortfall` is that check and
the sentence the checkout shows. It names a count only for the product that is
short, at the moment someone asks for more than exists. The stock endpoint
above still returns no levels.
"""
from core import inventory, stock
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


def cart_shortfall(lines: list[dict], display) -> str:
    """'' when the cart fits what is left; otherwise the sentence the checkout shows.

    `lines` are [{"sku", "vials"}]. A kit is 10 vials, and a label run's kits are
    vials off the shelf too, so pass them as well. `display` turns a SKU into the
    name THE SHOP uses (web_orders._display). It is required on purpose: the shop
    names products differently from the price sheet (RT10 is "GLP-3 RT 10 mg" on
    the site, "Retatrutide 10mg" on the sheet), and the site must not show a
    name it never uses. The card endpoint raises the sentence as a 409, followed
    by "You have not been charged." Run it AFTER the restocking check: like
    Lily's, it leaves "no lot on sale" to the gate.
    """
    short = inventory.shortfalls(lines, WAREHOUSE)
    if not short:
        return ""
    each = "; ".join(f"{display(s['sku'])}: only {inventory.left_text(s['left'])} left"
                     for s in short)
    lower = "the quantity" if len(short) == 1 else "the quantities"
    return f"Not enough stock — {each}. Please lower {lower} in your cart to check out."
