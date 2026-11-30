from __future__ import annotations
"""
Build the website's catalog — website/src/data/catalog.json — from the system's own
price data, so the site never carries a hand-typed price.

WHY (2026-11-29). The redesigned northlinesupplies.com sells the US-warehouse list by
card. HANDOFF §29/§30 traced a whole class of revenue bug to product facts copied into
more than one place; website/coa.html was already a "third copy". So the shop does not
get a fourth: prices come from core/price_sheets.py (US_ROWS — one price per vial and
per 10-vial kit, any quantity), the label rate card (TIERS) from core/white_label.py and
the two US shipping speeds from core/shipping.py (US_STANDARD_USD / US_OVERNIGHT_USD —
the same on card checkout and on WhatsApp). Only the website COPY (display name,
category, one-line descriptor) is hand-edited, in website/src/data/product-copy.json.

The build FAILS when the two disagree — a US SKU with no copy, copy for a SKU the US
warehouse does not sell, a SKU listed twice — rather than publishing a partial shop.
tests/test_site_catalog.py fails when catalog.json is stale, so changing a price means
regenerating this file in the same commit, exactly like the price-sheet images.

The server must still re-price every order from core/price_sheets.py; these numbers are
for display only.

Usage (from the repo root):
    python3 tools/build_site_catalog.py              # write catalog.json + label images
    python3 tools/build_site_catalog.py --check      # exit 1 if catalog.json is stale
    python3 tools/build_site_catalog.py --labels-from ~/peptide-agents/static/labels/base
"""
import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# core/__init__ pulls in config.settings, which requires this key at import time even
# though nothing here talks to Anthropic. A real .env, when present, still wins.
os.environ.setdefault("ANTHROPIC_API_KEY", "unused-by-build-site-catalog")

from core import catalog, shipping, white_label          # noqa: E402
from core.price_sheets import US_ROWS                    # noqa: E402

SITE = ROOT / "website"
COPY_FILE = SITE / "src" / "data" / "product-copy.json"
OUT_FILE = SITE / "src" / "data" / "catalog.json"
LABEL_OUT = SITE / "static" / "labels"

KIT_VIALS = 10
# Mirrors the vial-size rule HANDOFF §38 put in core/catalog.py (liquids and the
# gram-dose powders ship in 10 ml vials, everything else in 3 ml). Prefer the
# catalog's own answer when this checkout has it.
_LARGE_VIAL_PRODUCTS = {"nad", "glutathione"}


class SiteCatalogError(ValueError):
    pass


def _vial_ml(item) -> int:
    fn = getattr(catalog, "vial_ml", None)
    if callable(fn):
        ml = fn(item.sku)
        if ml:
            return int(ml)
    if item.form == catalog.LIQUID or item.product.strip().lower() in _LARGE_VIAL_PRODUCTS:
        return 10
    return 3


def _strength(item) -> str:
    dose = float(item.dose)
    num = str(int(dose)) if dose.is_integer() else f"{dose:g}"
    unit = {"ml": "mL"}.get((item.unit or "").lower(), item.unit or "")
    return f"{num} {unit}".strip()


def _labels_source(override: str | None) -> Path:
    if override:
        return Path(override).expanduser()
    base = ROOT / "static" / "labels" / "base"      # clean art, no batch/lot (HANDOFF §36)
    return base if base.is_dir() else ROOT / "static" / "labels"


def build() -> dict:
    copy = json.loads(COPY_FILE.read_text())
    us = {sku: (label, float(vial), float(kit)) for sku, label, vial, kit in US_ROWS}
    cats = {c["id"] for c in copy["categories"]}

    seen: dict[str, str] = {}
    problems: list[str] = []
    products = []
    for p in copy["products"]:
        if p["category"] not in cats:
            problems.append(f"{p['id']}: unknown category {p['category']!r}")
        variants = []
        for sku in p["skus"]:
            if sku in seen:
                problems.append(f"{sku} listed under both {seen[sku]} and {p['id']}")
                continue
            seen[sku] = p["id"]
            if sku not in us:
                problems.append(f"{sku} ({p['id']}) is not on the US price sheet")
                continue
            item = catalog.get(sku)
            if item is None:
                problems.append(f"{sku} ({p['id']}) is not in core/catalog.py")
                continue
            _, vial, kit = us[sku]
            variants.append({
                "sku": sku,
                "strength": _strength(item),
                "vialPrice": vial,
                "kitPrice": kit,
                "vialMl": _vial_ml(item),
                "form": item.form,
                "label": f"/labels/{sku}.png",
            })
        products.append({
            "id": p["id"],
            "name": p["name"],
            "aka": p.get("aka", []),
            "category": p["category"],
            "descriptor": p["descriptor"],
            "featured": bool(p.get("featured", False)),
            "variants": variants,
        })

    missing = sorted(set(us) - set(seen))
    if missing:
        problems.append("US SKUs with no website copy (add them to product-copy.json): "
                        + ", ".join(missing))
    if problems:
        raise SiteCatalogError("site catalog does not match the US price sheet:\n  - "
                               + "\n  - ".join(problems))

    tiers = [{"min": lo, "max": hi, "rate": rate} for lo, hi, rate in white_label.TIERS]
    return {
        "_generated": "by tools/build_site_catalog.py from core/price_sheets.py — do not edit by hand",
        "currency": "USD",
        "warehouse": "us",
        "kitVials": KIT_VIALS,
        # US shipping, two speeds — the same on card checkout and on WhatsApp,
        # where Lily charges exactly these (core/shipping.py, 2026-11-29)
        "shipping": {
            "default": "standard",
            "options": [
                {"id": "standard", "name": "Standard", "usd": float(shipping.US_STANDARD_USD),
                 "detail": shipping.US_STANDARD_DAYS.replace("-", "–")},
                {"id": "overnight", "name": "Overnight", "usd": float(shipping.US_OVERNIGHT_USD),
                 "detail": "Fastest option"},
            ],
            # custom labels are printed to order; labels on their own ship separately
            "labelOrderDays": shipping.LABEL_ORDER_DAYS,
            "labelsOnlyUsd": float(shipping.LABELS_ONLY_SHIPPING_USD),
        },
        # the label card Lily quotes too: one rate for the whole order by its total
        # label count, no minimum, labels applied free (core/white_label.TIERS)
        "labelRates": {
            "basis": "order",
            "labelsPerKit": white_label.LABELS_PER_KIT,
            # labels bought without the peptides: this many times the tier's rate
            "labelsOnlyMultiplier": white_label.LABELS_ONLY_MULTIPLIER,
            "tiers": tiers,
        },
        "categories": copy["categories"],
        "products": products,
    }


def render(data: dict) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def copy_labels(data: dict, source: Path) -> list[str]:
    LABEL_OUT.mkdir(parents=True, exist_ok=True)
    missing = []
    for p in data["products"]:
        for v in p["variants"]:
            src = source / f"{v['sku']}.png"
            if not src.is_file():
                missing.append(v["sku"])
                continue
            shutil.copyfile(src, LABEL_OUT / src.name)
    return missing


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build website/src/data/catalog.json from the US price sheet.")
    ap.add_argument("--check", action="store_true", help="exit 1 if catalog.json is stale")
    ap.add_argument("--labels-from", help="folder of <SKU>.png label art to copy into the site")
    args = ap.parse_args(argv)

    data = build()
    text = render(data)
    if args.check:
        current = OUT_FILE.read_text() if OUT_FILE.is_file() else ""
        if current != text:
            print(f"STALE: {OUT_FILE.relative_to(ROOT)} — run python3 tools/build_site_catalog.py")
            return 1
        print("site catalog is current")
        return 0

    OUT_FILE.write_text(text)
    missing = copy_labels(data, _labels_source(args.labels_from))
    n = sum(len(p["variants"]) for p in data["products"])
    print(f"wrote {OUT_FILE.relative_to(ROOT)}: {len(data['products'])} products, {n} SKUs")
    if missing:
        print("NO LABEL ART for: " + ", ".join(missing))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
