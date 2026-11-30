"""
/coa/ — lab results, the QR target printed on every vial (HANDOFF §50, 2026-11-30).

Until §50 the page was a one-file export of the pre-redesign site, copied in from static/.
Now:

  * it is a built page of the new site (a vite input, the shared header and footer, dark
    like the shop), and the old export is gone from static/ so nothing is copied over it;
  * it keeps its address (/coa/; /coa and /coa.html reach it) and, as before, no age gate;
  * its list is the shop's catalog (catalog.json), never a second hardcoded copy;
  * it shows no lab figures: every compound reads "COA pending" until a real report exists
    (the old template's placeholder purities and dates were never shown, and stay out);
  * the §39 wording is kept.

Run:  python3 -m pytest tests/test_site_coa.py -q
"""
from __future__ import annotations

import json
import re
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent / "website"
PAGE = (SITE / "coa" / "index.html").read_text()
JS = (SITE / "src" / "js" / "pages" / "coa.js").read_text()
CATALOG = json.loads((SITE / "src" / "data" / "catalog.json").read_text())


def test_the_lab_page_is_a_built_page_of_the_new_site():
    assert "coa: 'coa/index.html'," in (SITE / "vite.config.js").read_text()
    assert '<script type="module" src="/src/js/pages/coa.js"></script>' in PAGE
    assert "<!-- @include header -->" in PAGE and "<!-- @include footer -->" in PAGE
    assert 'data-page="coa"' in PAGE and "is-dark-page" in PAGE
    assert "import { boot } from '../lib/boot.js';" in JS and "\nboot();" in JS
    assert "import '../../styles/coa.css';" in JS
    # the old export is gone: a static/coa/index.html would be copied over the built page
    assert not (SITE / "static" / "coa").exists()
    assert "__bundler" not in PAGE


def test_it_keeps_its_address_and_stays_ungated():
    redirects = (SITE / "static" / "_redirects").read_text()
    assert re.search(r"^/coa\.html\s+/coa/\s+301$", redirects, re.M)
    assert "'https://northlinesupplies.com/coa'" in (SITE / "src" / "js" / "vial" / "label.js").read_text()
    assert "const OPEN_PAGES = new Set(['legal', 'coa']);" in (SITE / "src" / "js" / "lib" / "gate.js").read_text()
    assert '<a href="/coa/" data-nav="coa">Lab results</a>' in (SITE / "src" / "partials" / "header.html").read_text()
    assert '[ -f "$OUT/coa/index.html" ]' in (SITE / "deploy.sh").read_text()


def test_the_list_is_the_shop_catalog():
    assert "import { products, categories, searchText } from '../lib/catalog.js';" in JS
    assert "${esc(p.name)}" in JS                                  # catalog text is escaped
    source = PAGE + JS
    for p in CATALOG["products"]:                                   # no second hardcoded catalog
        assert p["name"] not in source, p["name"]
        for v in p["variants"]:
            assert not re.search(rf"\b{re.escape(v['sku'])}\b", source), v["sku"]


def test_no_lab_figures_until_real_reports_exist():
    text = re.sub(r"<[^>]+>", " ", PAGE + JS)
    assert not re.search(r"\d\s?%", text)                           # no purities
    assert not re.search(r"EU/m[gL]|\[M\+H\]|\bDa\b", text)         # no endotoxin or mass results
    assert not re.search(r"\b20\d\d-\d\d-\d\d\b", text)             # no test dates
    assert "COA pending" in JS and "<b>Pending</b>" in JS
    for check in ("Purity by HPLC", "Identity by mass spec", "Sterility · endotoxin", "Full COA (PDF)"):
        assert check in JS
    assert "Request the report" in JS and "mailto:${REPORT_EMAIL}?subject=" in JS


def test_the_section_39_wording_is_kept():
    assert "Independently tested,<br>on a rolling basis." in PAGE
    assert "Tested on a rolling basis" in PAGE
    assert "Reports publishing soon" in PAGE
    assert "scan the code on your vial again any time" in PAGE
    assert "laboratory research use only" in PAGE
    low = (PAGE + JS).lower()
    assert "every 3 months" not in low and "retested" not in low and "every lot" not in low


def test_the_built_site_has_the_new_lab_page():
    built = (SITE / "public" / "coa" / "index.html").read_text()
    assert 'data-page="coa"' in built and "Independently tested" in built
    assert 'class="site-header"' in built                           # the shared header, at build time
    assert "__bundler" not in built                                 # not the old export
