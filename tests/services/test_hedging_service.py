"""Illustrative prices and rates, built so the answer is known."""

from datetime import date
from decimal import Decimal as D

import pytest

from financelab.services.hedging import hedge_report
from tests.conftest import needs_db

pytestmark = needs_db
TODAY = date(2026, 12, 10)
MONTHS = [date(2023 + i // 12, i % 12 + 1, 1) for i in range(25)]  # Jan 2023 to Jan 2025: 24 returns
FRENCH = ",Mkt-RF,SMB,HML,RF\n" + "".join(f"{m:%Y%m},0,0,0,0.30\n" for m in MONTHS)


def prices(currency="USD"):
    closes = [D(100) * D("1.01") ** i for i in range(25)]  # +1% every month
    return lambda symbol, years: (list(zip(MONTHS, closes)), currency)


def flat_fx(key, start):
    return "TIME_PERIOD,OBS_VALUE\n" + "".join(f"{m},1.10\n" for m in MONTHS)


def test_flat_dollar_leaves_the_unhedged_return_equal_to_the_local_one(session):
    r = hedge_report(session, "zzhedge", TODAY, prices=prices(), factors=lambda region: FRENCH, fx=flat_fx)
    c = r.comparison.value
    assert (r.symbol, c.months, c.start, c.end) == ("ZZHEDGE", 24, date(2023, 2, 1), date(2025, 1, 1))
    assert round(c.local.cumulative, 6) == round(D("1.01") ** 24 - 1, 6)
    assert c.unhedged == c.local and c.currency_effect == 0
    # hedged = local + the monthly rate gap (1 + i_EUR) / (1 + i_USD) - 1, with i_USD = 0.30% a month
    assert c.hedged.cumulative != c.local.cumulative and "deposit facility" in r.notes[0]


def test_a_euro_share_is_refused(session):
    with pytest.raises(ValueError, match="EUR"):
        hedge_report(session, "zzhedge", TODAY, prices=prices("EUR"), factors=lambda region: FRENCH, fx=flat_fx)



def test_api_maps_errors_to_status_codes(monkeypatch):
    from fastapi.testclient import TestClient

    from financelab.api import app as api

    def refuse(session, symbol, today):
        raise ValueError("ZZ trades in EUR")

    monkeypatch.setattr(api, "hedge_report", refuse)
    monkeypatch.setitem(api.app.dependency_overrides, api.get_session, lambda: None)
    r = TestClient(api.app).post("/api/portfolio/hedging", json={"symbol": "zz"})
    assert r.status_code == 422 and "EUR" in r.json()["detail"]
