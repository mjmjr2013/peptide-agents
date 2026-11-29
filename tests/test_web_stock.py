"""
GET /api/web/stock — the website sells only what the §39 lot gate allows (HANDOFF §40).

Run:  python3 -m pytest tests/test_web_stock.py -q
"""
from __future__ import annotations
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import stock, web_stock          # noqa: E402
from core.price_sheets import US_ROWS      # noqa: E402

COA = [{"url": "https://dl.airtable.com/coa.pdf", "filename": "coa.pdf"}]
US = [row[0] for row in US_ROWS]


def _lot(lot, sku, wh="US", status="released", coa=COA):
    f = {"lot": lot, "sku": sku, "warehouse": wh, "status": status}
    if coa is not None:
        f["coa"] = coa
    return {"id": f"rec-{lot}", "fields": f}


@pytest.fixture
def gate_on(monkeypatch):
    rows: list[dict] = []
    monkeypatch.setattr(stock, "gate_enabled", lambda: True)
    monkeypatch.setattr(stock, "_read_airtable", lambda: list(rows))
    stock._reset_for_tests()

    def set_rows(new):
        rows[:] = new
        stock.refresh(force=True)
    return set_rows


def test_nothing_released_means_nothing_on_the_site(gate_on):
    gate_on([])
    assert web_stock.us_on_sale() == {"ok": True, "warehouse": "us", "gate": True, "skus": []}


def test_only_released_us_lots_with_a_report_go_on_sale(gate_on):
    gate_on([
        _lot("A", "RT10"),                        # on sale
        _lot("B", "BC10", status="testing"),      # not released
        _lot("C", "TR10", coa=None),              # released but no report
        _lot("D", "SM10", wh="China"),            # released at the OTHER warehouse
        _lot("E", "CU50"),                        # on sale
    ])
    assert web_stock.us_on_sale()["skus"] == ["RT10", "CU50"]


def test_fails_closed_when_lots_cannot_be_read(monkeypatch):
    def broken():
        raise RuntimeError("Airtable down")
    monkeypatch.setattr(stock, "gate_enabled", lambda: True)
    monkeypatch.setattr(stock, "_read_airtable", broken)
    stock._reset_for_tests()
    assert web_stock.us_on_sale()["skus"] == []


def test_gate_off_escape_hatch_puts_the_whole_us_sheet_on_sale():
    # tests/conftest.py turns the gate off by default
    out = web_stock.us_on_sale()
    assert out["gate"] is False and out["skus"] == US


def test_the_route_is_registered_in_main():
    src = (Path(__file__).resolve().parent.parent / "main.py").read_text()
    assert '@app.route("/api/web/stock")' in src and "web_stock.us_on_sale()" in src
