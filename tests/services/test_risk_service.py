"""Figures are illustrative, not market data."""

from datetime import date, timedelta
from decimal import Decimal as D

import pytest
from sqlalchemy import update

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


# --- minimum variance (illustrative) ---
from financelab.services.risk import minimum_variance  # noqa: E402


def seed_pair(session):
    """A: +3%, -1% alternating; B: +1%, +1%, -1%, -1% repeating; 8 weekly returns each.

    Deviations from the means (1% and 0%) are A +/-2 points, B +/-1 point, and their products 2, -2, -2, 2 repeat,
    so cov(A, B) = 0. var(A) = 8 x 4 / 7 and var(B) = 8 x 1 / 7 (in points squared), so
    w_A = var(B) / (var(A) + var(B)) = 1 / 5 = 0.2 and w_B = 0.8.
    A also has a close the week before B starts: it falls outside the shared weeks and is ignored.
    """
    moves = {"AAA": [D("0.03"), D("-0.01")] * 4, "BBB": [D("0.01"), D("0.01"), D("-0.01"), D("-0.01")] * 2}
    session.add(Price(symbol="AAA", price_date=START - timedelta(weeks=1), close=D(50), currency="USD",
                      provenance="SOURCED", source=ADJUSTED_SOURCE))
    for symbol, rs in moves.items():
        p = D(100)
        for week in range(9):
            session.add(Price(symbol=symbol, price_date=START + timedelta(weeks=week), close=round(p, 6),
                              currency="USD", provenance="SOURCED", source=ADJUSTED_SOURCE))
            if week < 8:
                p *= 1 + rs[week]
    session.flush()


def test_minimum_variance_hand_example(session):
    seed_pair(session)
    r = minimum_variance(session, ["aaa", "BBB", "aaa"], START + timedelta(weeks=8))
    assert (r.start_date, r.observations) == (START, 8)
    assert [a.symbol for a in r.assets] == ["AAA", "BBB"]
    assert r.assets[0].weight.value == pytest.approx(D("0.2"), abs=D("1e-4"))  # closes stored to 6 dp
    assert r.assets[1].weight.value == pytest.approx(D("0.8"), abs=D("1e-4"))
    assert r.portfolio_volatility.value < min(a.volatility.value for a in r.assets)


def test_minimum_variance_inputs(session):
    seed_pair(session)
    with pytest.raises(ValueError, match="between 2"):
        minimum_variance(session, ["AAA", "aaa"], TODAY)
    with pytest.raises(LookupError, match="no stored prices for NONE"):
        minimum_variance(session, ["AAA", "NONE"], TODAY)
    session.add(Price(symbol="GGG", price_date=START, close=D(10), currency="GBP", provenance="SOURCED", source=ADJUSTED_SOURCE))
    session.flush()
    with pytest.raises(ValueError, match="only a EUR and USD mix"):
        minimum_variance(session, ["AAA", "GGG"], START + timedelta(weeks=8))


def test_a_dollar_and_euro_mix_is_measured_in_euros(session):
    """BBB re-stored as a euro ticker. With the dollar flat at 1.25 per euro, AAA's euro returns equal its dollar
    returns, so the hand example's weights (0.2 / 0.8) come back, now with the conversion stated."""
    seed_pair(session)
    session.execute(update(Price).where(Price.symbol == "BBB").values(currency="EUR"))
    days = [START + timedelta(days=k) for k in range(8 * 7 + 5)]
    fx = lambda key, start: "TIME_PERIOD,OBS_VALUE\n" + "".join(f"{d},1.25\n" for d in days)  # noqa: E731
    r = minimum_variance(session, ["AAA", "BBB"], START + timedelta(weeks=8), fx=fx)
    assert r.currency == "EUR" and "ECB euro reference rate" in r.conversion
    assert r.assets[0].weight.value == pytest.approx(D("0.2"), abs=D("1e-4"))


def test_euro_ticker_uses_the_euro_risk_free_rate(session):
    """A EUR stock's Sharpe is measured against the ECB euro 10y yield, not the US Treasury (illustrative rates)."""
    from financelab.ingestion.ecb import EUR_RATE_SERIES

    p = D(100)
    for week in range(11):
        session.add(Price(symbol="EURO", price_date=START + timedelta(weeks=week), close=round(p, 6),
                          currency="EUR", provenance="SOURCED", source=ADJUSTED_SOURCE))
        p *= D("1.03") if week % 2 == 0 else D("0.99")
    session.add(Rate(series="UST10Y", rate_date=START, value=D("0.04"), provenance="SOURCED", source="illustrative"))
    # ECB curve rates are continuously compounded: 2% continuous = e^0.02 - 1 = 2.0201% a year
    session.add(Rate(series=EUR_RATE_SERIES, rate_date=START, value=D("0.02"), provenance="SOURCED", source="illustrative"))
    session.flush()
    r = risk_metrics(session, "EURO", TODAY)
    assert r.risk_free.value == pytest.approx(D("0.020201"), abs=D("1e-6"))
    assert "continuously compounded" in r.risk_free.source


def test_in_euros_converts_dollar_closes_and_uses_the_euro_risk_free_rate(session):
    """Flat at 1.25 dollars per euro: the euro returns equal the dollar ones, so volatility is unchanged; the
    Sharpe ratio now uses the euro rate (2% continuous = 2.0201% a year), and the conversion is stated."""
    from financelab.ingestion.ecb import EUR_RATE_SERIES

    seed(session)
    session.add(Rate(series=EUR_RATE_SERIES, rate_date=START, value=D("0.02"), provenance="SOURCED", source="illustrative"))
    session.flush()
    days = [START + timedelta(days=k) for k in range(10 * 7 + 5)]
    fx = lambda key, start: "TIME_PERIOD,OBS_VALUE\n" + "".join(f"{d},1.25\n" for d in days)  # noqa: E731
    usd, eur = risk_metrics(session, "TEST", TODAY), risk_metrics(session, "TEST", TODAY, in_eur=True, fx=fx)
    assert (usd.currency, eur.currency) == ("USD", "EUR") and usd.conversion is None
    assert "ECB euro reference rate" in eur.conversion
    assert eur.volatility.value == pytest.approx(usd.volatility.value, abs=D("1e-6"))
    assert eur.risk_free.value == pytest.approx(D("0.020201"), abs=D("1e-6"))


def test_rolling_risk_hand_example(session):
    # Guide 8.4b with a 3-month window, illustrative: monthly returns A 1%, 2%, 3% and B 1%, 3%, 2% ->
    # corr 0.5; vol A = sd(1, 2, 3)% x sqrt(12) = 1% x 3.4641 = 3.4641%. Two closes in January: the later one counts.
    from financelab.services.risk import rolling_risk
    days = [date(2000, 1, 7), date(2000, 1, 28), date(2000, 2, 25), date(2000, 3, 31), date(2000, 4, 28)]
    for symbol, rs in {"AAA": [D("0.01"), D("0.02"), D("0.03")], "BBB": [D("0.01"), D("0.03"), D("0.02")]}.items():
        closes = [D(90), D(100)]
        for r in rs:
            closes.append(closes[-1] * (1 + r))
        for day, close in zip(days, closes):
            session.add(Price(symbol=symbol, price_date=day, close=close, currency="USD", provenance="SOURCED", source=ADJUSTED_SOURCE))
    session.flush()
    r = rolling_risk(session, ["AAA", "bbb"], date(2000, 5, 2), window=3)
    assert [(p.month, p.correlation) for p in r.correlation] == [(date(2000, 4, 1), D("0.5"))]
    assert r.volatility["AAA"][0].volatility == pytest.approx(D("0.034641"), abs=D("1e-6"))
    with pytest.raises(LookupError, match="consecutive months"):
        rolling_risk(session, ["AAA", "BBB"], date(2000, 5, 2), window=4)


def test_frontier_starts_at_the_minimum_variance_portfolio(session):
    # the seed_pair hand example: A and B uncorrelated, min-variance weights 0.2 / 0.8 (illustrative prices)
    from financelab.services.risk import frontier
    seed_pair(session)
    f = frontier(session, ["AAA", "BBB"], START + timedelta(weeks=8), points=3)
    first, last = f.points.value[0], f.points.value[-1]
    assert [round(w.value, 4) for w in first.weights] == [D("0.2"), D("0.8")]
    assert last.target_return == max(a.mean_return.value for a in f.assets)
    assert first.volatility < min(a.volatility.value for a in f.assets)
