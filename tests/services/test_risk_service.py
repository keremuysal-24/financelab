"""Figures are illustrative, not market data."""

from datetime import date, timedelta
from decimal import Decimal as D

import pytest

from financelab.core.risk import sharpe, volatility
from financelab.core.values import Provenance
from financelab.db.models import Price, Rate
from financelab.ingestion.market import ADJUSTED_SOURCE
from financelab.services.risk import risk_metrics
from tests.conftest import needs_db

pytestmark = needs_db

START = date(2000, 1, 3)
TODAY = START + timedelta(weeks=10)


def seed(session, *, rate=True):
    """11 weekly closes, 100 then +3% / -1% alternating: 10 returns."""
    p = D(100)
    for week in range(11):
        session.add(Price(symbol="TEST", price_date=START + timedelta(weeks=week), close=round(p, 6),
                          currency="USD", provenance="SOURCED", source=ADJUSTED_SOURCE))
        p *= D("1.03") if week % 2 == 0 else D("0.99")
    if rate:
        session.add(Rate(series="UST10Y", rate_date=START, value=D("0.04"), provenance="SOURCED", source="illustrative"))
    session.flush()


def test_matches_core_on_stored_closes(session):
    seed(session)
    r = risk_metrics(session, "test", TODAY)
    returns = [D("0.03"), D("-0.01")] * 5
    assert (r.start_date, r.end_date, r.observations) == (START, TODAY, 10)
    assert r.volatility.value == pytest.approx(volatility(returns, 52).value, abs=D("1e-6"))  # closes stored to 6 dp
    assert r.risk_free.provenance is Provenance.SOURCED
    assert r.sharpe.value == pytest.approx(sharpe(returns, D("0.04"), 52).value, abs=D("1e-4"))
    # every fall is one -1% week, and the +3% week after it makes a new peak, so the worst fall is -1%
    assert r.max_drawdown.value.depth == pytest.approx(D("-0.01"), abs=D("1e-6"))
    # 10 returns at 95%: tail of ceil(0.5) = 1, the worst week, -1%
    assert r.tail.value.tail_observations == 1
    assert r.tail.value.var == pytest.approx(D("0.01"), abs=D("1e-6"))


def test_risk_free_override_and_missing(session):
    seed(session, rate=False)
    assert "enter the risk-free rate" in risk_metrics(session, "TEST", TODAY).sharpe.missing_reason
    r = risk_metrics(session, "TEST", TODAY, risk_free=D(0))
    assert r.risk_free.provenance is Provenance.ASSUMPTION and r.sharpe.value > 0


def test_window_and_staleness(session):
    seed(session)
    assert risk_metrics(session, "TEST", TODAY, years=1).observations == 10  # history shorter than the window
    with pytest.raises(LookupError, match="fetch prices again"):
        risk_metrics(session, "TEST", TODAY + timedelta(days=30))
    with pytest.raises(LookupError, match="no stored prices"):
        risk_metrics(session, "NONE", TODAY)
