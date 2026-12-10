from datetime import date
from decimal import Decimal as D

from financelab.core.factors import monthly_returns, regress

JAN, FEB, MAR, MAY = date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1), date(2026, 5, 1)


def test_regression_by_hand():
    # y = 1 + 2x + e with e = (1, -1, -1, 1), which is unrelated to x, so alpha = 1 and beta = 2.
    # SSR = 4, SST = 20, so R² = 0.8. s² = 4 / (4 - 2) = 2, (X'X)^-1 = diag(1/4, 1/4), se = sqrt(0.5).
    r = regress([D(0), D(-2), D(2), D(4)], [[D(-1), D(-1), D(1), D(1)]]).value
    assert r.coefficients == [D(1), D(2)]
    assert r.r_squared == D("0.8")
    assert [round(t, 3) for t in r.t_stats] == [D("1.414"), D("2.828")]
    assert r.observations == 4


def test_perfect_fit_has_no_t_stats():
    r = regress([D(3), D(5), D(7)], [[D(1), D(2), D(3)]]).value
    assert [round(c, 10) for c in r.coefficients] == [1, 2] and r.t_stats == [None, None]


def test_collinear_factors_are_missing():
    x = [D(1), D(2), D(3), D(4)]
    r = regress([D(1), D(3), D(2), D(5)], [x, [2 * v for v in x]])
    assert r.value is None and "factors" in r.missing_reason


def test_too_few_observations_and_flat_returns_are_missing():
    assert regress([D(1), D(2)], [[D(1), D(3)]]).value is None
    assert regress([D(1), D(1), D(1)], [[D(1), D(2), D(3)]]).value is None


def test_monthly_returns_skip_gaps():
    closes = {JAN: D(100), FEB: D(110), MAR: D(99), MAY: D(120)}  # no April: May has no return
    assert monthly_returns(closes) == {FEB: D("0.1"), MAR: D("-0.1")}


def test_euro_return_in_dollars():
    # +10% in euros while the euro goes from $1.00 to $1.10: 1.1 x 1.1 - 1 = 21%
    assert monthly_returns({JAN: D(100), FEB: D(110)}, {JAN: D("1.00"), FEB: D("1.10")}) == {FEB: D("0.21")}


def test_month_without_fx_is_dropped():
    assert monthly_returns({JAN: D(100), FEB: D(110)}, {FEB: D("1.10")}) == {}
