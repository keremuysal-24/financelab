"""Hand-checkable curve risk. Illustrative cash flows, not market data."""

from decimal import Decimal as D

from financelab.core.curve_risk import SCENARIOS, curve_risk, shift_at, weights


def test_tent_weights_sum_to_one():
    # year 4 sits between the 2y and 5y key rates: (5 - 4) / 3 = 1/3 to 2y, (4 - 2) / 3 = 2/3 to 5y
    assert weights(4)[:2] == [D(1) / 3, D(2) / 3] and sum(weights(4)) == 1
    assert weights(1) == [1, 0, 0, 0, 0] and weights(40) == [0, 0, 0, 0, 1]
    assert all(abs(sum(weights(t)) - 1) < D("1e-25") for t in range(1, 50))


def test_zero_coupon_in_year_4_by_hand():
    # 100 paid in year 4, curve at 0%: P = 100, duration 4 x 100 / 100 = 4, split 4/3 to 2y and 8/3 to 5y
    r = curve_risk([D(0), D(0), D(0), D(100)], [D(0)] * 4).value
    assert round(r.key_rates[0].key_rate_duration, 4) == D("1.3333")
    assert round(r.key_rates[1].key_rate_duration, 4) == D("2.6667") and r.total_duration == 4
    assert round(r.key_rates[1].share, 4) == D("0.6667")


def test_steepener_shift_and_exact_repricing():
    # Steepener: -50 bp at 2y, -25 bp at 5y; year 4 gets 1/3 x -50 + 2/3 x -25 = -33.33 bp
    assert round(shift_at(4, SCENARIOS["Steepener"]) * 10000, 2) == D("-33.33")
    # repriced: 100 / (1 - 0.003333)^4 = 100 / 0.98674 = 101.3445 (+1.34%); estimate -(4/3 x -0.005 + 8/3 x -0.0025) = +1.333%
    tw = next(t for t in curve_risk([D(0), D(0), D(0), D(100)], [D(0)] * 4).value.twists if t.scenario == "Steepener")
    assert round(tw.repriced, 3) == D("101.345") and round(tw.estimate, 5) == D("0.01333")


def test_key_rates_add_up_to_the_pension_duration():
    # the pension hand example on a curve: 100 in years 1 and 2 at 0% and 10%: modified duration 1.370
    r = curve_risk([D(100), D(100)], [D(0), D("0.1")]).value
    assert round(r.total_duration, 3) == D("1.370") and r.key_rates[0].key_rate_duration == r.total_duration  # both years under 2y


def test_missing_not_zero():
    assert curve_risk([], []).value is None
    assert curve_risk([D(100)], [D(0), D(0)]).missing_reason.startswith("need one discount rate")
