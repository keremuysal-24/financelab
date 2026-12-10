from datetime import date
from decimal import Decimal as D

from financelab.core.tracking import active_returns, tracking


def test_tracking_error_by_hand():
    # active returns 2%, 0%, 2%, 0%, 1%: mean 1%; deviations +-1% four times and 0, so SS = 0.0004,
    # sample variance 0.0004 / 4 = 0.0001, sd 1%. One period a year keeps it round: TE 1%, A 1%, IR 1.
    t = tracking([D("0.02"), D(0), D("0.02"), D(0), D("0.01")], periods_per_year=1).value
    assert (t.tracking_error, t.active_return, t.information_ratio.value, t.observations) == (D("0.01"), D("0.01"), D(1), 5)


def test_weekly_scaling():
    # same returns, weekly: TE 1% x sqrt(52) = 7.21%, A 1% x 52 = 52%
    t = tracking([D("0.02"), D(0), D("0.02"), D(0), D("0.01")], periods_per_year=52).value
    assert round(t.tracking_error, 4) == D("0.0721") and t.active_return == D("0.52")


def test_active_returns_use_common_dates_only():
    d1, d2, d3 = date(2026, 1, 5), date(2026, 1, 12), date(2026, 1, 19)
    holding = {d1: D(100), d2: D(110), d3: D(121)}
    benchmark = {d1: D(100), d3: D(105)}  # no 12 January: one return, 21% vs 5%
    assert active_returns(holding, benchmark) == [D("0.16")]


def test_identical_series_have_no_information_ratio():
    t = tracking([D(0), D(0), D(0)], periods_per_year=52).value
    assert t.tracking_error == 0 and t.information_ratio.value is None
    assert tracking([D("0.01")], periods_per_year=52).value is None


def test_a_return_spanning_a_missing_week_is_dropped():
    # Mondays 5, 12, 19 Jan, then 2 Feb: 26 Jan is missing, so the 19 Jan -> 2 Feb return covers two weeks.
    days = [date(2026, 1, 5), date(2026, 1, 12), date(2026, 1, 19), date(2026, 2, 2)]
    holding = dict(zip(days, [D(100), D(110), D(121), D(150)]))
    benchmark = dict(zip(days, [D(100), D(100), D(100), D(100)]))
    assert active_returns(holding, benchmark) == [D("0.1"), D("0.1")]  # two clean weekly returns, not three
