"""Figures are illustrative, not market data."""

from datetime import date, timedelta
from decimal import Decimal as D

import pytest

from financelab.db.models import Price
from financelab.services.data_quality import price_quality_report
from tests.conftest import needs_db

pytestmark = needs_db

START = date(2000, 1, 3)  # a Monday


def add(session, week: int, close: str, currency: str = "USD", source: str = "illustrative"):
    session.add(Price(symbol="QTEST", price_date=START + timedelta(weeks=week), close=D(close), currency=currency,
                      provenance="SOURCED", source=source))


def test_flags_a_gap_and_mixed_currencies(session):
    for week, close in [(0, "10"), (1, "11"), (2, "12"), (4, "13")]:  # week 3 missing
        add(session, week, close)
    add(session, 5, "14", currency="EUR")
    session.flush()
    [row] = price_quality_report(session, START + timedelta(weeks=5), "qtest")
    assert row.currencies == ["EUR", "USD"]
    assert [g.resumes for g in row.quality.gaps] == [START + timedelta(weeks=4)]
    assert row.issues == 2  # the gap and the mixed currencies


def test_unknown_symbol_is_a_lookup_error(session):
    with pytest.raises(LookupError):
        price_quality_report(session, START, "NO-SUCH-SYMBOL")


def test_api_shows_moves_as_percent(session, monkeypatch):
    from fastapi.testclient import TestClient

    from financelab.api.app import app, get_session
    # 20 quiet weeks of +-1% and one +50% jump: the jump is the one outlier (see tests/core/test_quality.py)
    p = D(100)
    for week in range(22):
        add(session, week, f"{p:.6f}")
        p *= D("1.5") if week == 20 else (D("1.01") if week % 2 == 0 else D("0.99"))
    session.flush()
    monkeypatch.setitem(app.dependency_overrides, get_session, lambda: session)
    [row] = TestClient(app).get("/api/data/quality", params={"symbol": "QTEST", "today": "2000-06-05"}).json()
    [o] = row["quality"]["outliers"]["value"]
    assert o["move"]["display"] == "50.00%" and o["day"] == "2000-05-29"


def test_inventory_counts_and_dates_per_series(session):
    from financelab.db.models import Rate
    from financelab.services.data_quality import data_inventory
    for day, src in ((date(1990, 1, 1), "a.csv"), (date(1990, 2, 1), "b.csv")):
        session.add(Rate(series="QTEST_RATE", rate_date=day, value=D("0.01"), provenance="SOURCED", source=src))
    session.flush()
    [row] = [r for r in data_inventory(session, date(1990, 3, 1)) if r.series == "QTEST_RATE"]
    assert (row.table, row.observations, row.first, row.last, row.sources) == (
        "rates", 2, date(1990, 1, 1), date(1990, 2, 1), ["a.csv", "b.csv"])
    assert row.overdue_days.value is None and "need 3" in row.overdue_days.missing_reason


def test_inventory_flags_an_overdue_series(session):
    # illustrative monthly series Jan-Mar 1990 (median spacing 29.5 days): due 95.5 days after Mar 1;
    # June 15 is 106 days after it, 10.5 days late
    from financelab.db.models import Rate
    from financelab.services.data_quality import data_inventory
    for m in (1, 2, 3):
        session.add(Rate(series="QTEST_LATE", rate_date=date(1990, m, 1), value=D("0.01"), provenance="SOURCED", source="x"))
    session.flush()
    [row] = [r for r in data_inventory(session, date(1990, 6, 15)) if r.series == "QTEST_LATE"]
    assert row.overdue_days.value == 10


@needs_db
def test_recent_imports_newest_first(session):
    from financelab.ingestion.audit import attempt
    from financelab.services.data_quality import recent_imports
    attempt(session, "illustrative first", lambda: 1)
    attempt(session, "illustrative second", lambda: 2)
    names = [r.dataset for r in recent_imports(session)][:2]
    assert names == ["illustrative second", "illustrative first"]
