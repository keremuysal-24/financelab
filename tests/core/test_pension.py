from decimal import Decimal as D

import pytest

from financelab.core.pension import RATE_SHOCKS, funding
from financelab.core.values import CurrencyMismatchError, Money


def eur(x) -> Money:
    return Money(D(x), "EUR")


# Illustrative, not a real fund: pay 100 a year for 2 years, assets 220.


def test_funding_ratio_by_hand():
    # At r = 0%: PV = 100 + 100 = 200, funding ratio 220 / 200 = 110%.
    # Macaulay duration = (1 x 100 + 2 x 100) / 200 = 1.5 years; modified = 1.5 / (1 + 0) = 1.5.
    f = funding(eur(220), D(0), eur(100), 2, D(0)).value
    assert f.liabilities == eur(200) and f.funding_ratio == D("1.1")
    assert f.liability_duration == D("1.5")
    assert f.hedge_ratio == 0  # assets with duration 0: no interest-rate hedge


def test_rates_up_lowers_unhedged_liabilities_and_raises_the_funding_ratio():
    # +1pp: PV = 100 / 1.01 + 100 / 1.01^2 = 197.04, so 220 / 197.04 = 111.65%
    f = funding(eur(220), D(0), eur(100), 2, D(0)).value
    up = dict(zip(RATE_SHOCKS, f.shocked))[D("0.01")]
    assert round(up.liabilities.amount, 2) == D("197.04") and round(up.funding_ratio, 4) == D("1.1165")


def test_full_hedge_keeps_the_funding_ratio_steady_to_first_order():
    # assets 200 with the liabilities' own modified duration 1.5: hedge ratio 100%
    f = funding(eur(200), D("1.5"), eur(100), 2, D(0)).value
    assert f.hedge_ratio == 1
    up = dict(zip(RATE_SHOCKS, f.shocked))[D("0.01")]
    assert abs(up.funding_ratio - 1) < D("0.001")  # only the convexity gap is left


def test_bad_inputs_are_missing():
    assert funding(eur(220), D(0), eur(100), 0, D(0)).value is None
    assert funding(eur(220), D(0), eur(0), 2, D(0)).value is None
    assert funding(eur(220), D(0), eur(100), 2, D("-1")).value is None


def test_mixed_currencies_are_refused():
    with pytest.raises(CurrencyMismatchError):
        funding(eur(220), D(0), Money(D(100), "USD"), 2, D(0))


def test_zero_rates_interpolate_linearly_and_stay_flat_outside_the_curve():
    from financelab.core.pension import zero_rates

    # points at 1y 1% and 3y 3%: year 2 halfway = 2%; year 4 beyond the curve stays at 3%
    assert zero_rates({D(1): D("0.01"), D(3): D("0.03")}, 4) == [D("0.01"), D("0.02"), D("0.03"), D("0.03")]
    assert zero_rates({D("0.25"): D("0.02"), D(2): D("0.04")}, 1)[0] == D("0.02") + D("0.02") * D("0.75") / D("1.75")


def test_funding_on_a_curve_by_hand():
    # Pay 100 in years 1 and 2; zero rates 0% and 10%: PV = 100 + 100 / 1.21 = 182.64, funding ratio 220 / 182.64.
    # Modified duration = (1 x 100 / 1^2 + 2 x 100 / 1.1^3) / 182.64 = (100 + 150.26) / 182.64 = 1.370 years.
    from financelab.core.pension import funding_on_curve

    f = funding_on_curve(eur(220), D(0), eur(100), 2, {D(1): D(0), D(2): D("0.1")}).value
    assert round(f.liabilities.amount, 2) == D("182.64") and round(f.funding_ratio, 4) == D("1.2045")
    assert round(f.liability_duration, 3) == D("1.370")


def test_funding_under_a_steepener_by_hand():
    # 100 in years 1 and 2 at 0%: both years sit under the 2y key rate, which the steepener moves -50 bp:
    # liabilities 100 / 0.995 + 100 / 0.995^2 = 100.5025 + 101.0076 = 201.5101.
    # Assets 220 of duration 20 feel the shift at 20y, +25 bp: 220 x (1 - 20 x 0.0025) = 209; FR 209 / 201.5101 = 103.72%
    from financelab.core.pension import funding_twists

    tw = {t.scenario: t for t in funding_twists(eur(220), D(20), eur(100), [D(0), D(0)]).value}
    s = tw["Steepener"]
    assert round(s.liabilities.amount, 4) == D("201.5101") and s.assets.amount == 209
    assert round(s.funding_ratio, 4) == D("1.0372") and round(s.funding_change, 4) == D("-0.0628")  # base 110%
