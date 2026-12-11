"""All inputs are illustrative round numbers, not real company data."""

from decimal import Decimal as D

import pytest

from financelab.core.comps import (
    ImpliedRange, apply_multiples, claims, ebitda, implied_per_share, market_cap, multiple, peer_stats,
)
from financelab.core.values import CurrencyMismatchError, Money, Provenance, Tagged


def eur(x: str) -> Money:
    return Money(D(x), "EUR")


def test_multiple_hand_checkable():
    r = multiple(eur("600"), eur("100"))  # EV 600 / EBITDA 100
    assert r.value == D("6") and r.provenance is Provenance.CALCULATED


@pytest.mark.parametrize("denominator", ["0", "-20"])
def test_multiple_non_positive_denominator_is_missing(denominator):
    r = multiple(eur("600"), eur(denominator))
    assert r.value is None and "not meaningful" in r.missing_reason


def test_multiple_mixed_currencies_raise():
    with pytest.raises(CurrencyMismatchError):
        multiple(eur("600"), Money(D("100"), "USD"))


# Peer set: EV/EBITDA of 6, 8, 10, 12, 14, plus one loss-maker that must be left out, not counted as 0.
PEERS = {
    "A": multiple(eur("600"), eur("100")),
    "B": multiple(eur("800"), eur("100")),
    "C": multiple(eur("1000"), eur("100")),
    "D": multiple(eur("1200"), eur("100")),
    "E": multiple(eur("1400"), eur("100")),
    "F": multiple(eur("500"), eur("-10")),
}


def test_peer_stats_hand_checkable():
    s = peer_stats(PEERS).value
    # sorted 6, 8, 10, 12, 14: median is the middle one; inclusive quartiles land on 8 and 12
    assert (s.low, s.q1, s.median, s.q3, s.high) == (D("6"), D("8"), D("10"), D("12"), D("14"))
    assert s.count == 5
    assert len(s.excluded) == 1 and s.excluded[0].startswith("F:")


def test_peer_stats_too_few_peers():
    r = peer_stats({"A": PEERS["A"], "B": PEERS["B"], "F": PEERS["F"]})
    assert r.value is None and "at least 3" in r.missing_reason


def test_apply_multiples_hand_checkable():
    s = peer_stats(PEERS).value
    r = apply_multiples(s, eur("50")).value  # target EBITDA 50
    assert (r.low, r.mid, r.high) == (eur("400"), eur("500"), eur("600"))  # 8x, 10x, 12x


def test_apply_multiples_non_positive_metric_is_missing():
    s = peer_stats(PEERS).value
    r = apply_multiples(s, eur("-5"))
    assert r.value is None and "not meaningful" in r.missing_reason


def test_peer_stats_ignores_missing_tagged():
    gap = Tagged(None, Provenance.CALCULATED, missing_reason="no EBITDA reported")
    s = peer_stats({**PEERS, "G": gap}).value
    assert s.count == 5 and any(e.startswith("G: no EBITDA") for e in s.excluded)


def test_ebitda_hand_checkable():
    assert ebitda(eur("80"), eur("20")) == eur("100")


def test_market_cap_and_ev_hand_checkable():
    mcap = market_cap(eur("10"), D("50")).value  # 50 shares at 10
    c = claims(net_debt=eur("150"), minority_interest=eur("20"), associates=eur("20"))
    assert (mcap, c, mcap + c) == (eur("500"), eur("150"), eur("650"))  # EV = 500 + 150


def test_market_cap_needs_shares():
    assert market_cap(eur("10"), D("0")).value is None


def test_implied_per_share_hand_checkable():
    r = ImpliedRange(eur("400"), eur("500"), eur("600"))  # implied EV from the 8x / 10x / 12x example
    p = implied_per_share(r, claims_on_ev=eur("100"), shares=D("10")).value
    assert (p.low, p.mid, p.high) == (eur("30"), eur("40"), eur("50"))  # (EV - 100) / 10


def test_ifrs16_basis_hand_example():
    # Guide 6.3b, illustrative: EV 1,000, EBITDA 100, lease liability 200, lease cost 25 -> 1,200 / 125 = 9.6x (was 10.0x)
    from financelab.core.comps import ifrs16_basis, multiple
    ev, e = ifrs16_basis(*(Money(D(x), "USD") for x in (1000, 100, 200, 25)))
    assert (ev.amount, e.amount) == (1200, 125) and multiple(ev, e).value == D("9.6")
