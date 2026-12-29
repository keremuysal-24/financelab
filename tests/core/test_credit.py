"""Worked example (illustrative): EBITDA 100, EBIT 80, net debt 300, interest 20; covenants 4.0x and 3.0x."""

from decimal import Decimal as D

import pytest

from financelab.core.credit import Status, cover, cover_covenant, debt_room, leverage, leverage_covenant, tighter
from financelab.core.values import CurrencyMismatchError, Money, Provenance, Tagged


def eur(x, currency="EUR"):
    return Tagged(Money(D(x), currency), Provenance.ASSUMPTION)


GONE = Tagged(None, Provenance.SOURCED, source="10-K", missing_reason="not in the report")


def test_ratios():
    assert leverage(eur(300), eur(100)).value == 3
    assert cover(eur(100), eur(20)).value == 5
    assert cover(eur(80), eur(20)).value == 4


def test_headroom_and_the_tighter_covenant():
    lev, cov = leverage_covenant(eur(300), eur(100), D(4)), cover_covenant(eur(100), eur(20), D(3))
    assert (lev.status, lev.ebitda_floor.value.amount, lev.headroom.value) == (Status.OK, 75, D("0.25"))
    assert (cov.status, cov.ebitda_floor.value.amount, cov.headroom.value) == (Status.OK, 60, D("0.4"))
    assert tighter(lev, cov) == "leverage"
    assert debt_room(eur(300), eur(100), D(4)).value == Money(D(100), "EUR")


def test_at_the_limit_is_ok_and_past_it_is_a_breach():
    assert leverage_covenant(eur(400), eur(100), D(4)).status is Status.OK
    over = leverage_covenant(eur(500), eur(100), D(4))
    assert over.status is Status.BREACH and over.headroom.value == D("-0.25")
    assert debt_room(eur(500), eur(100), D(4)).value.amount == -100  # repay 100 to comply


def test_ebitda_of_zero_or_less_is_a_breach_not_a_ratio():
    assert leverage(eur(300), eur(0)).value is None
    for t in (leverage_covenant(eur(300), eur(-10), D(4)), cover_covenant(eur(0), eur(20), D(3))):
        assert t.status is Status.BREACH and t.headroom.value is None


def test_net_cash_and_no_interest_are_not_applicable():
    lev, cov = leverage_covenant(eur(-50), eur(100), D(4)), cover_covenant(eur(100), eur(20), D(3))
    assert lev.status is Status.NOT_APPLICABLE and "net cash" in lev.headroom.missing_reason
    assert cover_covenant(eur(100), eur(0), D(3)).status is Status.NOT_APPLICABLE
    assert tighter(lev, cov) == "cover"


def test_a_missing_input_is_unknown_and_leaves_the_tighter_covenant_open():
    cov = cover_covenant(eur(100), GONE, D(3))
    assert cov.status is Status.UNKNOWN and "not in the report" in cov.headroom.missing_reason
    assert tighter(leverage_covenant(eur(300), eur(100), D(4)), cov) is None


def test_currencies_never_mix():
    with pytest.raises(CurrencyMismatchError):
        leverage(eur(300), eur(100, "USD"))
