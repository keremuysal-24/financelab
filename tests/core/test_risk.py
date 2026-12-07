from datetime import date, timedelta
from decimal import Decimal

from financelab.core.risk import historical_tail_risk, max_drawdown, sharpe, volatility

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
