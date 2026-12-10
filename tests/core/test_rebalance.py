"""Hand example (illustrative): equities 70, bonds 30, target 60/40, band 5 points.

Total 100; weights 70% / 30%; drift +10 / -10 points, both outside 5 -> rebalance.
Trades: equities 0.6 x 100 - 70 = -10 (sell), bonds 0.4 x 100 - 30 = +10 (buy). Turnover 10 / 100 = 10%.
"""

from decimal import Decimal as D

import pytest

from financelab.core.rebalance import Holding, rebalance
from financelab.core.values import CurrencyMismatchError, Money


def h(name, value, target, ccy="EUR"):
    return Holding(name, Money(D(value), ccy), D(target))


def test_hand_example():
    r = rebalance([h("Equities", 70, "0.6"), h("Bonds", 30, "0.4")], D("0.05")).value
    eq, bonds = r.positions
    assert r.total == Money(D(100), "EUR") and r.rebalance_needed
    assert (eq.weight, eq.drift, eq.outside_band, eq.trade.amount) == (D("0.7"), D("0.1"), True, D(-10))
    assert bonds.trade.amount == D(10) and r.turnover == D("0.1") and r.trade_check.amount == 0


def test_inside_the_band_no_rebalance_is_needed():
    r = rebalance([h("Equities", 63, "0.6"), h("Bonds", 37, "0.4")], D("0.05")).value  # drift 3 points
    assert not r.rebalance_needed and r.positions[0].trade.amount == D(-3)  # still shown: the trade to target


def test_targets_must_sum_to_100_percent():
    r = rebalance([h("Equities", 60, "0.6"), h("Bonds", 40, "0.3")], D("0.05"))
    assert r.value is None and "90.00%" in r.missing_reason


def test_mixed_currencies_are_refused():
    with pytest.raises(CurrencyMismatchError):
        rebalance([h("Equities", 60, "0.6"), h("US bonds", 40, "0.4", "USD")], D("0.05"))
