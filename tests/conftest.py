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
