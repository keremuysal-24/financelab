"""Guide 8.8b worked example, illustrative: equities 60 (half USD), bonds 40 at duration 5, one payment of 110 in a year at 10%.
Shocks -20% equities, +100 bp, EUR/USD +25%: E' = 43.2, V' = 38, L' = 110 / 1.11, FR' = 81.2 / 99.099 = 81.94%."""

from decimal import Decimal as D

import pytest

from financelab.core.stress import Fund, Shocks, stress
from financelab.core.values import CurrencyMismatchError, Money

eur = lambda x: Money(D(x), "EUR")  # noqa: E731
FUND = Fund(eur(60), D("0.5"), eur(40), D(5), eur(110), 1, D("0.10"))
SHOCKS = Shocks(D("-0.2"), D("0.01"), D("0.25"))


def test_stress_hand_example():
    base, combined, eq, rates, fx = stress(FUND, SHOCKS).value
    assert (base.assets, base.liabilities, base.funding_ratio) == (eur(100), eur(100), D(1))
    assert (combined.equities, combined.bonds) == (eur("43.2"), eur(38))
    assert round(combined.liabilities.amount, 4) == D("99.0991") and round(combined.funding_ratio, 4) == D("0.8194")
    assert eq.equities == eur(48) and fx.equities == eur(54) and rates.equities == eur(60)
    assert round(combined.funding_change, 4) == D("-0.1806")


def test_stress_refuses_mixed_currencies_and_bad_shares():
    with pytest.raises(CurrencyMismatchError):
        stress(Fund(eur(60), D(0), Money(D(40), "USD"), D(5), eur(110), 1, D("0.1")), SHOCKS)
    assert stress(Fund(eur(60), D("1.5"), eur(40), D(5), eur(110), 1, D("0.1")), SHOCKS).value is None
