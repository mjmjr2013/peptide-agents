"""Shared test setup.

The lot gate (core.stock, HANDOFF §39) reads the Airtable `Lots` table. Tests
never reach Airtable, so with the gate on every product would be out of stock
and every ordering test would be testing the gate instead of what it is about.
The gate is therefore OFF by default under test; tests/test_stock.py turns it
on explicitly with a fake Lots table.
"""
import os

os.environ.setdefault("ANTHROPIC_API_KEY", "test-key-not-real")

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _lot_gate_off_by_default(monkeypatch):
    from core import stock
    monkeypatch.setattr(stock, "gate_enabled", lambda: False)
    stock._reset_for_tests()
    yield
    stock._reset_for_tests()


@pytest.fixture(autouse=True)
def _stock_counting_off_by_default(monkeypatch):
    """Stock counting (core.inventory, HANDOFF §46) asks live Airtable whether its
    fields exist before it does anything. Off under test, so a paid order in any
    other test never reaches Airtable; tests/test_inventory.py turns it on with fakes."""
    from core import inventory
    calls = []
    monkeypatch.setattr(inventory, "enabled", lambda: False)
    monkeypatch.setattr(inventory, "_missing_fields", lambda: calls.append(1) or [])
    inventory._schema.update(ok=False, checked_at=0.0, missing=[])
    yield
    inventory._schema.update(ok=False, checked_at=0.0, missing=[])
    assert not calls, "a test reached live Airtable (core.inventory._missing_fields)"
