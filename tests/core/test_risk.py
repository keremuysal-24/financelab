from datetime import date, timedelta
from decimal import Decimal

from financelab.core.risk import (
    historical_tail_risk, max_drawdown, minimum_variance_weights, portfolio_variance, sample_covariance, sharpe, volatility,
)

# Hand example (illustrative, quarterly so sqrt(4) = 2): returns 3%, -1%, 3%, -1%, 1%.
# mean = 5% / 5 = 1%; deviations +2, -2, +2, -2, 0 points; squares sum to 4 x 0.0004 = 0.0016;
# sample variance = 0.0016 / (5 - 1) = 0.0004; sd = 2% a quarter; yearly = 2% x 2 = 4%.
R = [Decimal(x) for x in ("0.03", "-0.01", "0.03", "-0.01", "0.01")]


def test_volatility_hand_example():
    assert volatility(R, 4).value == Decimal("0.04")


def test_sharpe_hand_example():
    # (1% - 0% per quarter) / 2% x 2 = 1.0
    assert sharpe(R, Decimal(0), 4).value == Decimal(1)
    # risk-free 4% a year = 1% a quarter, which is the whole mean return: no excess, Sharpe 0
    assert sharpe(R, Decimal("0.04"), 4).value == 0


def test_too_few_returns():
    assert volatility([Decimal("0.01")], 52).value is None
    assert "need at least 2" in sharpe([], Decimal(0), 52).missing_reason


def test_flat_returns_have_no_sharpe():
    flat = [Decimal("0.01")] * 3
    assert volatility(flat, 52).value == 0
    assert sharpe(flat, Decimal(0), 52).value is None


def _weekly(*prices):
    return {date(2000, 1, 3) + timedelta(weeks=i): Decimal(p) for i, p in enumerate(prices)}


def test_max_drawdown_hand_example():
    # running peak 100, 120, 120, 120, 130, 130; falls 0, 0, -25%, -8.3%, 0, -20%: the worst is 120 -> 90
    d = max_drawdown(_weekly(100, 120, 90, 110, 130, 104)).value
    assert d.depth == Decimal("-0.25")
    assert (d.peak_date, d.trough_date, d.recovery_date) == (date(2000, 1, 10), date(2000, 1, 17), date(2000, 1, 31))


def test_drawdown_not_recovered_and_never_fell():
    assert max_drawdown(_weekly(100, 80, 90)).value.recovery_date is None
    flat = max_drawdown(_weekly(100, 110, 120)).value
    assert flat.depth == 0 and flat.peak_date is None
    assert max_drawdown(_weekly(100)).value is None


def test_tail_risk_hand_example():
    # 20 weekly returns: -5%, -3% and eighteen of +1%. At 90% the tail is ceil(20 x 0.10) = 2 returns.
    # VaR = 3% (the 2nd worst), ES = (5% + 3%) / 2 = 4%
    returns = [Decimal("-0.05"), Decimal("-0.03")] + [Decimal("0.01")] * 18
    t = historical_tail_risk(returns, Decimal("0.9")).value
    assert (t.var, t.expected_shortfall, t.tail_observations) == (Decimal("0.03"), Decimal("0.04"), 2)
    # at 95% the tail is ceil(1) = 1 return: VaR = ES = the worst week
    t = historical_tail_risk(returns, Decimal("0.95")).value
    assert (t.var, t.expected_shortfall, t.tail_observations) == (Decimal("0.05"), Decimal("0.05"), 1)


def test_tail_risk_bad_inputs():
    assert historical_tail_risk([Decimal("0.01")], Decimal(1)).value is None
    assert historical_tail_risk([], Decimal("0.95")).missing_reason == "no returns"


# --- Minimum-variance portfolio (illustrative numbers, not market data) ---


def test_sample_covariance_hand_example():
    # A: +10%, -10% (mean 0); B: +20%, 0% (mean 10%). Deviations are +/-0.1 for both.
    # var = (0.01 + 0.01) / (2 - 1) = 0.02 each; cov = (0.1 x 0.1 + -0.1 x -0.1) / 1 = 0.02
    a = [Decimal("0.1"), Decimal("-0.1")]
    b = [Decimal("0.2"), Decimal("0")]
    assert sample_covariance([a, b]).value == [[Decimal("0.02"), Decimal("0.02")], [Decimal("0.02"), Decimal("0.02")]]


def test_min_variance_uncorrelated_two_assets():
    # sd 10% and 20%, correlation 0: w1 = var2 / (var1 + var2) = 0.04 / 0.05 = 0.8, w2 = 0.2.
    # Portfolio variance = 0.8^2 x 0.01 + 0.2^2 x 0.04 = 0.0064 + 0.0016 = 0.008 (sd ~8.9%), below either asset.
    cov = [[Decimal("0.01"), Decimal(0)], [Decimal(0), Decimal("0.04")]]
    w = minimum_variance_weights(cov).value
    assert w == [Decimal("0.8"), Decimal("0.2")]
    assert portfolio_variance(w, cov) == Decimal("0.008")


def test_min_variance_correlated_two_assets():
    # Sigma = [[0.04, 0.01], [0.01, 0.09]]. Sigma^-1 is proportional to [[0.09, -0.01], [-0.01, 0.04]];
    # its row sums are 0.08 and 0.03, so w = (8/11, 3/11) after scaling to sum to 1.
    cov = [[Decimal("0.04"), Decimal("0.01")], [Decimal("0.01"), Decimal("0.09")]]
    w = minimum_variance_weights(cov).value
    assert abs(w[0] - Decimal(8) / 11) < Decimal("1e-20")
    assert abs(w[1] - Decimal(3) / 11) < Decimal("1e-20")
    assert sum(w) == 1


def test_min_variance_can_short():
    # Two assets 90% correlated, sd 10% and 20%: hold more than 100% of the calm one and short the other.
    # Sigma = [[0.01, 0.018], [0.018, 0.04]]; row sums of the adjugate: 0.04 - 0.018 = 0.022, 0.01 - 0.018 = -0.008
    # w = (0.022, -0.008) / 0.014 = (11/7, -4/7)
    cov = [[Decimal("0.01"), Decimal("0.018")], [Decimal("0.018"), Decimal("0.04")]]
    w = minimum_variance_weights(cov).value
    assert abs(w[0] - Decimal(11) / 7) < Decimal("1e-20") and w[1] < 0


def test_min_variance_singular_matrix_is_missing():
    # Two identical assets: Sigma has no inverse, any split gives the same variance.
    cov = [[Decimal("0.01"), Decimal("0.01")], [Decimal("0.01"), Decimal("0.01")]]
    r = minimum_variance_weights(cov)
    assert r.value is None and "singular" in r.missing_reason


def test_covariance_needs_aligned_series():
    assert "same number" in sample_covariance([[Decimal(1), Decimal(2)], [Decimal(1)]]).missing_reason


def test_rolling_volatility_and_correlation_hand_examples():
    D = Decimal
    # Guide 8.4b, illustrative: 1%, -1%, 1% -> sd 1.1547% x sqrt(12) = 4.00%; corr((1,2,3), (1,3,2)) = 0.5
    from datetime import date as d_

    from financelab.core.risk import correlation, month_end_closes, rolling, volatility
    pct = lambda *xs: [D(x) / 100 for x in xs]  # noqa: E731
    months = {d_(2001, m, 1): r for m, r in zip((1, 2, 3, 5), pct(1, -1, 1, 1))}  # April missing
    out = rolling(months, 3, lambda w: volatility(w, 12))
    assert len(out) == 1 and out[0][0] == d_(2001, 3, 1) and round(out[0][1], 6) == D("0.04")
    assert correlation(pct(1, 2, 3), pct(1, 3, 2)).value == D("0.5")
    assert correlation(pct(1, 1), pct(1, 2)).value is None
    assert month_end_closes({d_(2001, 1, 5): D(1), d_(2001, 1, 26): D(2), d_(2001, 2, 2): D(3)}) == {d_(2001, 1, 1): D(2), d_(2001, 2, 1): D(3)}


def test_efficient_frontier_hand_example():
    # Guide 8.5b, illustrative: uncorrelated, mu 10% / 5%, variances 0.04 / 0.01 -> min variance at 6%, vol sqrt(0.008);
    # at 10% all in asset 1 with vol 20%; above 10% asset 2 is shorted.
    from financelab.core.risk import efficient_frontier
    D = Decimal
    cov = [[D("0.04"), D(0)], [D(0), D("0.01")]]
    pts = efficient_frontier([D("0.10"), D("0.05")], cov, [D("0.06"), D("0.10"), D("0.12")]).value
    assert round(pts[0].volatility ** 2, 10) == D("0.008") and [round(w, 10) for w in pts[0].weights] == [D("0.2"), D("0.8")]
    assert round(pts[1].volatility, 10) == D("0.2") and not pts[1].has_short
    assert pts[2].has_short and round(sum(pts[2].weights), 10) == 1
    assert efficient_frontier([D("0.05"), D("0.05")], cov, [D("0.05")]).value is None
