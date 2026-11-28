"""All figures here are illustrative, not real market data."""

from datetime import date, timedelta
from decimal import Decimal

from financelab.core.beta import blume, regression_beta, simple_returns
from financelab.core.values import Provenance

D = Decimal


def closes_from_returns(returns: list[str], start=date(2026, 1, 2)) -> dict[date, Decimal]:
    """Weekly closes starting at 100 that produce exactly these returns."""
    prices, p = {start: D(100)}, D(100)
    for i, r in enumerate(returns, start=1):
        p = p * (1 + D(r))
        prices[start + timedelta(weeks=i)] = p
    return prices


def test_simple_returns():
    assert simple_returns([D(100), D(110), D(99)]) == [D("0.10"), D("-0.10")]


def test_beta_hand_example():
    market = closes_from_returns(["0.01", "-0.01", "0.01", "-0.01"])
    stock = closes_from_returns(["0.03", "-0.01", "0.01", "-0.03"])
    # means are 0; cov = (3+1+1+3)/4 x 1e-4 = 2e-4; var_m = 1e-4; var_s = 5e-4
    r = regression_beta(stock, market, min_obs=4)
    assert r.provenance is Provenance.CALCULATED
    assert (r.value.beta, r.value.r_squared, r.value.observations) == (D(2), D("0.8"), 4)


def test_only_common_dates_used():
    market = closes_from_returns(["0.01", "-0.01", "0.01", "-0.01"])
    stock = closes_from_returns(["0.03", "-0.01", "0.01", "-0.03"])
    stock[date(2030, 1, 1)] = D(500)  # a date the market doesn't have is ignored
    assert regression_beta(stock, market, min_obs=4).value.beta == D(2)


def test_too_few_observations():
    market = closes_from_returns(["0.01", "-0.01"])
    r = regression_beta(market, market)
    assert r.value is None and "52" in r.missing_reason


def test_flat_market_missing():
    flat = closes_from_returns(["0"] * 4)
    r = regression_beta(closes_from_returns(["0.01", "-0.01", "0.01", "-0.01"]), flat, min_obs=4)
    assert r.value is None and "market" in r.missing_reason


def test_blume():
    assert blume(D(2)) == D("1.67")
