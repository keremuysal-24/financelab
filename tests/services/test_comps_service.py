"""All figures here are illustrative, not real company data. Dates are in the 1990s so they never meet real rows.

Every company: net debt 40 (debt 50 - cash 10), 10 diluted shares, one fiscal year ending 1999-12-31.
Peers: EBITDA 10 (EBIT 8 + D&A 2), net income 5, prices 6 / 8 / 10
  -> market cap 60 / 80 / 100, EV 100 / 120 / 140 -> EV/EBITDA 10 / 12 / 14, P/E 12 / 16 / 20.
Target: EBITDA 20 (16 + 4), net income 10.
"""

from datetime import date
from decimal import Decimal as D

import pytest

from financelab.core.company import INSTANT_ITEMS, LINE_ITEMS
from financelab.core.values import Money
from financelab.db.models import Company, FinancialFact, Price
from financelab.ingestion.market import REAL_SOURCE
from financelab.services.comps import compute_comps
from tests.conftest import needs_db

pytestmark = needs_db

TODAY = date(2000, 2, 1)


def usd(x) -> Money:
    return Money(D(x), "USD")


def seed(session, cik, ticker, *, ebit, d_and_a, net_income, price, **leases):
    session.add(Company(company_id=cik, id_scheme="CIK", currency="USD", ticker=ticker, name=f"{ticker} Corp", source="illustrative"))
    session.flush()
    items = dict(ebit=ebit, d_and_a=d_and_a, net_income=net_income, long_term_debt=50, cash=10, diluted_shares=10) | leases
    for item, value in items.items():
        session.add(FinancialFact(
            company_id=cik, taxonomy="us-gaap", concept=LINE_ITEMS[item][0], unit="USD",
            period_start=None if item in INSTANT_ITEMS else date(1999, 1, 1), period_end=date(1999, 12, 31),
            form="10-K", accession="acc-1999", filed=date(2000, 1, 15), value=D(value), provenance="SOURCED",
            source="illustrative"))
    session.add(Price(symbol=ticker, price_date=date(2000, 1, 31), close=D(price), currency="USD",
                      provenance="SOURCED", source=REAL_SOURCE))
    session.flush()


@pytest.fixture
def seeded(session):
    seed(session, "0000000090", "TGTX", ebit=16, d_and_a=4, net_income=10, price=1)
    for i, price in enumerate((6, 8, 10)):
        seed(session, f"000000009{i + 1}", f"PRX{i + 1}", ebit=8, d_and_a=2, net_income=5, price=price)
    return session


def test_comps_hand_checkable(seeded):
    r = compute_comps(seeded, "TGTX", ["PRX1", "PRX2", "PRX3"], TODAY)
    p1 = r.peers[0]
    assert (p1.values["market_cap"].value, p1.values["enterprise_value"].value) == (usd(60), usd(100))
    assert [p.multiples["ev_ebitda"].value for p in r.peers] == [D(10), D(12), D(14)]
    s = r.stats["ev_ebitda"].value
    assert (s.q1, s.median, s.q3, s.count) == (D(11), D(12), D(13), 3)
    # target EV at 11x / 12x / 13x of 20 = 220 / 240 / 260; minus net debt 40, over 10 shares
    v = r.implied_per_share["ev_ebitda"].value
    assert (v.low, v.mid, v.high) == (usd(18), usd(20), usd(22))
    # P/E peers 12 / 16 / 20 -> Q1 14, median 16, Q3 18, times net income 10, over 10 shares; no claims
    pe = r.implied_per_share["pe"].value
    assert (pe.low, pe.mid, pe.high) == (usd(14), usd(16), usd(18))


def test_target_never_counts_as_its_own_peer(seeded):
    r = compute_comps(seeded, "TGTX", ["TGTX", "PRX1", "PRX2", "PRX3", "prx1"], TODAY)
    assert [p.ticker for p in r.peers] == ["PRX1", "PRX2", "PRX3"]


def test_too_few_peers_is_missing(seeded):
    r = compute_comps(seeded, "TGTX", ["PRX1", "PRX2"], TODAY)
    assert r.stats["ev_ebitda"].value is None and "at least 3" in r.implied_per_share["ev_ebitda"].missing_reason


def test_unfetched_peer_raises(seeded):
    with pytest.raises(LookupError, match="NOPE"):
        compute_comps(seeded, "TGTX", ["PRX1", "NOPE"], TODAY)


def test_net_debt_override(seeded):
    # PRX1 net debt typed as 0 instead of 40: EV 60 + 0 = 60, EV/EBITDA 6; claims still CALCULATED, from your input
    r = compute_comps(seeded, "TGTX", ["PRX1", "PRX2", "PRX3"], TODAY, net_debt={"prx1": D(0)})
    p1 = r.peers[0]
    assert p1.values["enterprise_value"].value == usd(60) and p1.multiples["ev_ebitda"].value == D(6)
    assert p1.claims.provenance.value == "CALCULATED" and "your input" in p1.claims.source


def test_us_peers_on_the_ifrs16_basis(session):
    # Guide 6.3b: each peer adds operating lease liability 20 to EV and lease cost 2 to EBITDA:
    # EV 100/120/140 -> 120/140/160, EBITDA 10 -> 12, so EV/EBITDA 10/11.67/13.33. The target (US GAAP too): EBITDA 20 + 4,
    # claims 40 + 40 of leases; at the median 140/12 = 11.667x: EV 280, minus 80, over 10 shares = 20.
    leases = dict(operating_lease=20, operating_lease_cost=2)
    seed(session, "0000000090", "TGTX", ebit=16, d_and_a=4, net_income=10, price=1, operating_lease=40, operating_lease_cost=4)
    for i, price in enumerate((6, 8, 10)):
        seed(session, f"000000009{i + 1}", f"PRX{i + 1}", ebit=8, d_and_a=2, net_income=5, price=price, **leases)
    r = compute_comps(session, "TGTX", ["PRX1", "PRX2", "PRX3"], TODAY)
    p1 = r.peers[0]
    assert p1.lease_basis == "US GAAP (ASC 842)" and p1.multiples["ev_ebitda_ifrs16"].value == D(10)
    assert (p1.values["enterprise_value_ifrs16"].value, p1.values["ebitda_ifrs16"].value) == (usd(120), usd(12))
    assert r.target.claims_ifrs16.value == usd(80)
    assert r.implied_per_share["ev_ebitda_ifrs16"].value.mid.amount.quantize(D("0.01")) == D("20.00")


def test_ifrs16_multiple_is_missing_without_lease_cost(seeded):
    r = compute_comps(seeded, "TGTX", ["PRX1", "PRX2", "PRX3"], TODAY)
    assert r.peers[0].multiples["ev_ebitda_ifrs16"].value is None
    assert "fetch the company again" in r.peers[0].values["ebitda_ifrs16"].missing_reason
