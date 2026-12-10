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
