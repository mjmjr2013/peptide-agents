"""
The website's shop catalog (website/src/data/catalog.json) — 2026-11-29.

The redesigned northlinesupplies.com takes card payments for the US-warehouse list.
Its prices are GENERATED from core/price_sheets.py by tools/build_site_catalog.py,
never typed in. These tests make sure that stays true:

  * catalog.json is current — a price edited in the sheet without regenerating the
    site fails here, the same way a stale price-sheet image does (HANDOFF §30b);
  * every US SKU is on the site, once, at the sheet's vial and kit prices;
  * every SKU on the site has label art to render its vial with.

Run:  python3 -m pytest tests/test_site_catalog.py -q
"""
from __future__ import annotations
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("ANTHROPIC_API_KEY", "unused-by-site-catalog-tests")

from core.price_sheets import US_ROWS                      # noqa: E402
from core import shipping, white_label                    # noqa: E402
from tools import build_site_catalog as site               # noqa: E402

SITE = ROOT / "website"


def _committed() -> dict:
    return json.loads(site.OUT_FILE.read_text())


def test_catalog_json_is_current():
    assert site.OUT_FILE.read_text() == site.render(site.build()), (
        "website/src/data/catalog.json is stale — run python3 tools/build_site_catalog.py "
        "and commit the result with the price change")


def test_every_us_sku_is_on_the_site_once_at_sheet_prices():
    data = _committed()
    on_site = {}
    for p in data["products"]:
        for v in p["variants"]:
            assert v["sku"] not in on_site, f"{v['sku']} appears twice"
            on_site[v["sku"]] = v
    sheet = {sku: (vial, kit) for sku, _label, vial, kit in US_ROWS}
    assert set(on_site) == set(sheet)
    for sku, (vial, kit) in sheet.items():
        assert on_site[sku]["vialPrice"] == float(vial), sku
        assert on_site[sku]["kitPrice"] == float(kit), sku


def test_label_rates_and_shipping_come_from_the_code():
    data = _committed()
    rates = data["labelRates"]
    assert [(t["min"], t["max"], t["rate"]) for t in rates["tiers"]] == list(white_label.TIERS)
    # two US speeds, the same on card checkout and on WhatsApp (2026-11-29)
    ship = data["shipping"]
    assert ship["default"] == "standard"
    opts = {o["id"]: o for o in ship["options"]}
    assert list(opts) == ["standard", "overnight"]
    assert opts["standard"]["usd"] == float(shipping.US_STANDARD_USD)
    assert opts["overnight"]["usd"] == float(shipping.US_OVERNIGHT_USD)
    assert opts["standard"]["detail"] == shipping.US_STANDARD_DAYS.replace("-", "–")


def _source_pages():
    pages = sorted(SITE.glob("*.html")) + sorted(SITE.glob("*/index.html"))
    return [p for p in pages if p.parent.name not in {"public", "static", "node_modules", ".preview-dist"}]


def test_shipping_amounts_in_page_copy_match_the_code():
    """Page copy carries shipping amounts only inside <span data-ship> (standard) or
    <span data-ship="overnight">, and the standard delivery time inside
    <span data-ship-days>. The script fills them from the catalog, but their text is
    what search engines and no-JS visitors see, so it must match too — and a bare
    "$NN flat" anywhere else would be a copy nobody updates."""
    data = _committed()
    opts = {o["id"]: o for o in data["shipping"]["options"]}
    spans = re.compile(r'<span data-ship(?:="(\w+)")?>\$(\d+)</span>')
    days = re.compile(r'<span data-ship-days>([^<]*)</span>')
    checked = 0
    for page in _source_pages():
        html = page.read_text()
        assert "data-ship-wa" not in html, f"{page.name}: the WhatsApp-only rate is gone"
        for m in spans.finditer(html):
            speed = m.group(1) or "standard"
            assert speed in opts, f"{page.name}: unknown speed {m.group(0)}"
            assert int(m.group(2)) == int(opts[speed]["usd"]), f"{page.name}: {m.group(0)}"
            checked += 1
        for m in days.finditer(html):
            assert m.group(1) == opts["standard"]["detail"], f"{page.name}: {m.group(0)}"
        bare = re.findall(r'\$\d+(?=\s*flat)|flat \$\d+', spans.sub("", html))
        assert bare == [], f"{page.relative_to(SITE)} has a hardcoded shipping amount: {bare}"
    assert checked >= 5, "expected the shipping amounts in the page copy to be data-ship spans"


def test_every_site_sku_has_label_art():
    data = _committed()
    missing = [v["sku"] for p in data["products"] for v in p["variants"]
               if not (SITE / "static" / v["label"].lstrip("/")).is_file()]
    assert missing == [], f"no label image in website/static/labels for {missing}"


def test_unknown_or_duplicate_copy_fails_the_build(tmp_path, monkeypatch):
    copy = json.loads(site.COPY_FILE.read_text())
    copy["products"][0]["skus"].append(copy["products"][1]["skus"][0])   # listed twice
    bad = tmp_path / "product-copy.json"
    bad.write_text(json.dumps(copy))
    monkeypatch.setattr(site, "COPY_FILE", bad)
    try:
        site.build()
    except site.SiteCatalogError as e:
        assert "listed under both" in str(e)
    else:
        raise AssertionError("a SKU listed twice must fail the build")


# ── the label card on the site (the card itself is pinned in test_white_label.py) ──
def test_site_catalog_carries_the_label_card():
    rates = _committed()["labelRates"]
    assert rates["basis"] == "order"
    assert rates["labelsPerKit"] == white_label.LABELS_PER_KIT
    assert rates["labelsOnlyMultiplier"] == white_label.LABELS_ONLY_MULTIPLIER
    assert [(t["min"], t["max"], t["rate"]) for t in rates["tiers"]] == white_label.TIERS


def test_the_site_sells_labels_on_their_own_but_pushes_the_peptides_deal():
    """Jordan, 2026-11-29: an option to order just the labels, shipped to the
    customer — while making it obvious that we label vials bought from us."""
    home = (SITE / "index.html").read_text()
    assert "custom labels come with the peptides you order from us" not in home
    assert "Can I buy labels on their own?</summary>\n            <p>Yes" in home
    studio = (SITE / "studio" / "index.html").read_text()
    assert 'data-mode="applied"' in studio and 'data-mode="loose"' in studio
    assert "Best value" in studio
    # the "we label your vials" strip on the home teaser and the shop
    for page in (home, (SITE / "shop" / "index.html").read_text()):
        assert "Your brand on every vial you buy here." in page and "data-label-fan" in page

