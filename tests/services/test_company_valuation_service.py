"""All figures here are illustrative, not real company data. Dates are in the 1990s so they never meet real rows."""

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal as D

import pytest

from financelab.core.company import IFRS_LINE_ITEMS, INSTANT_ITEMS, LINE_ITEMS
from financelab.core.values import Money, Provenance
from financelab.db.models import Company, FinancialFact, Price, Rate
from financelab.ingestion.market import ADJUSTED_SOURCE, ERP_SERIES, MARKET_INDEX, REAL_SOURCE
from financelab.ingestion.ecb import EUR_RATE_SERIES
from financelab.services.company_valuation import (
    HOUSE_TERMINAL_GROWTH, Overrides, _risk_free, overrides_from_text, value_company,
)
from tests.conftest import needs_db

pytestmark = needs_db

CIK, TICKER = "0000000042", "EXA"
TODAY = date(2000, 2, 1)  # one month after the FY1999 year-end
YEAR = dict(revenue=100, ebit=20, income_tax=5, pretax_income=20, d_and_a=5, capex=5, change_in_nwc=1,
            long_term_debt=50, cash=10, diluted_shares=10, interest_expense=3)
INPUTS = Overrides(erp=D("0.05"), terminal_growth=D("0.02"))


def seed(session, *, ebit=20, with_price=True, skip=(), extra=None):
    session.add(Company(company_id=CIK, id_scheme="CIK", currency="USD", ticker=TICKER, name="Example Corp", source="illustrative"))
    session.flush()
    for year, revenue in ((1997, 100), (1998, 110), (1999, 121)):
        for item, value in (YEAR | dict(revenue=revenue, ebit=ebit) | (extra or {})).items():
            if item in skip:
                continue
            start = None if item in INSTANT_ITEMS else date(year, 1, 1)
            session.add(FinancialFact(
                company_id=CIK, taxonomy="us-gaap", concept=LINE_ITEMS[item][0], unit="USD", period_start=start,
                period_end=date(year, 12, 31), form="10-K", accession=f"acc-{year}", filed=date(year + 1, 2, 1),
                value=D(value), provenance="SOURCED", source="illustrative"))
    # 60 weeks: market alternates +1% / -1%, stock +2% / -2% -> beta 2
    m = s = D(100)
    for week in range(60):
        day = date(1998, 11, 1) + timedelta(weeks=week)
        session.add_all([Price(symbol=MARKET_INDEX, price_date=day, close=round(m, 6), currency="USD",
                               provenance="SOURCED", source=ADJUSTED_SOURCE),
                         Price(symbol=TICKER, price_date=day, close=round(s, 6), currency="USD",
                               provenance="SOURCED", source=ADJUSTED_SOURCE)])
        sign = 1 if week % 2 == 0 else -1
        m, s = m * (1 + sign * D("0.01")), s * (1 + sign * D("0.02"))
    if with_price:
        session.add(Price(symbol=TICKER, price_date=date(2000, 1, 31), close=D(50), currency="USD",
                          provenance="SOURCED", source=REAL_SOURCE))
    session.add(Rate(series="UST10Y", rate_date=date(2000, 1, 31), value=D("0.04"), provenance="SOURCED",
                     source="illustrative"))
    session.flush()


def test_needs_erp_only(session):
    """With no stored ERP, only the ERP is asked for; terminal growth falls back to the house assumption."""
    seed(session)
    v = value_company(session, TICKER, Overrides(), TODAY)
    assert v.needs_input == ["erp"]
    assert v.dcf.value is None and v.dcf.missing_reason == "needs input: erp"
    assert v.sensitivity is None
    assert len(v.history) == 3 and v.name == "Example Corp"
    g = v.terminal_growth
    assert (g.value, g.provenance, g.source) == (D("0.025"), Provenance.ASSUMPTION, "FinanceLab house assumption")
    assert HOUSE_TERMINAL_GROWTH == D("0.025")


def add_erp(session, day, value):
    session.add(Rate(series=ERP_SERIES, rate_date=day, value=D(value), provenance="SOURCED",
                     source="https://example.invalid/erp.xlsx"))
    session.flush()


def test_sourced_erp_used(session):
    seed(session)
    add_erp(session, date(1999, 12, 1), "0.042")
    add_erp(session, date(2000, 1, 1), "0.0441")
    add_erp(session, date(2000, 3, 1), "0.09")  # after TODAY: not known yet, ignored
    v = value_company(session, TICKER, Overrides(), TODAY)
    assert v.erp.value == D("0.0441") and v.erp.provenance is Provenance.SOURCED
    assert "A. Damodaran, NYU Stern" in v.erp.source and "2000-01-01" in v.erp.source
    assert v.needs_input == [] and v.dcf.value is not None


def test_erp_override_wins(session):
    seed(session)
    add_erp(session, date(2000, 1, 1), "0.0441")
    v = value_company(session, TICKER, Overrides(erp=D("0.06")), TODAY)
    assert v.erp.value == D("0.06") and v.erp.provenance is Provenance.ASSUMPTION


def test_beta_uses_last_five_years(session):
    """Closes from before TODAY - 5 years (1995-02-01) must not enter the regression."""
    seed(session)
    for day, stock in ((date(1994, 1, 7), 1), (date(1994, 1, 14), 500)):
        session.add_all([Price(symbol=MARKET_INDEX, price_date=day, close=D(100), currency="USD",
                               provenance="SOURCED", source=ADJUSTED_SOURCE),
                         Price(symbol=TICKER, price_date=day, close=D(stock), currency="USD",
                               provenance="SOURCED", source=ADJUSTED_SOURCE)])
    session.flush()
    v = value_company(session, TICKER, INPUTS, TODAY)
    assert v.beta.value.observations == 59 and abs(v.beta.value.beta - 2) < D("0.0001")


def test_full_valuation_tags(session):
    seed(session)
    v = value_company(session, TICKER, INPUTS, TODAY)
    assert v.needs_input == [] and v.dcf.value is not None and len(v.sensitivity) == 5
    assert v.erp.provenance is Provenance.ASSUMPTION
    assert v.wacc.provenance is Provenance.CALCULATED
    assert v.drivers.ebit_margin.provenance is Provenance.CALCULATED
    assert v.price.provenance is Provenance.SOURCED and v.price.value.amount == D(50)
    assert v.beta.value.beta == pytest.approx(D(2))
    assert v.cost_of_equity.value == pytest.approx(D("0.14"))  # 4% + 2 x 5%
    assert v.minority_interest.provenance is Provenance.ASSUMPTION  # not reported -> stated, not hidden


def test_bridge_reconciles_with_associates_and_lease_memo(session):
    seed(session, extra=dict(associates=8, operating_lease=40))
    v = value_company(session, TICKER, INPUTS, TODAY)
    b, d = v.bridge.value, v.dcf.value
    # EV - debt 50 + cash 10 - minority 0 + associates 8; the 40 of operating leases is shown, not deducted
    assert [(l.label, l.amount.value.amount) for l in b.lines] == [
        ("long_term_debt", -50), ("cash", 10), ("minority_interest", 0), ("associates", 8)]
    assert b.equity_value == d.equity_value and b.reconciles
    assert d.equity_value.amount == d.enterprise_value.amount - 50 + 10 + 8
    assert v.associates.provenance is Provenance.SOURCED
    assert v.operating_lease.value.amount == 40


def test_net_debt_override_is_one_bridge_line(session):
    seed(session)
    v = value_company(session, TICKER, replace(INPUTS, net_debt=D(30)), TODAY)
    assert [l.label for l in v.bridge.value.lines] == ["net_debt", "minority_interest", "associates"]
    assert v.bridge.value.reconciles and v.associates.provenance is Provenance.ASSUMPTION


def test_upside_and_reverse_dcf_round_trip(session):
    seed(session)
    v = value_company(session, TICKER, INPUTS, TODAY)
    vps, price = v.dcf.value.value_per_share.amount, v.price.value.amount
    assert v.upside.value == vps / price - 1
    assert v.value_range.value.low.amount <= vps <= v.value_range.value.high.amount
    # feeding each implied rate back in must give a value per share equal to the price
    again = value_company(session, TICKER, replace(INPUTS, start_growth=v.implied_growth.value), TODAY)
    assert abs(again.dcf.value.value_per_share.amount - price) < D("0.001")
    assert (v.implied_wacc.value < v.wacc.value) == (vps < price)  # price above value -> market discounts at a lower rate


def test_override_becomes_assumption(session):
    seed(session)
    v = value_company(session, TICKER, replace(INPUTS, ebit_margin=D("0.3"), beta=D("1")), TODAY)
    assert v.drivers.ebit_margin.provenance is Provenance.ASSUMPTION and v.drivers.ebit_margin.value == D("0.3")
    assert v.beta_used.provenance is Provenance.ASSUMPTION
    assert v.cost_of_equity.value == pytest.approx(D("0.09"))  # 4% + 1 x 5%


def test_no_price_asks_for_price(session):
    seed(session, with_price=False)
    assert "price" in value_company(session, TICKER, INPUTS, TODAY).needs_input
    v = value_company(session, TICKER, replace(INPUTS, price=D(50)), TODAY)
    assert v.dcf.value is not None and v.price.provenance is Provenance.ASSUMPTION


def test_loss_maker_reason_passed_through(session):
    seed(session, ebit=-30)
    v = value_company(session, TICKER, replace(INPUTS, tax_rate=D("0.25")), TODAY)
    assert v.dcf.value is None and "not positive" in v.dcf.missing_reason


def test_next_10k_not_filed_yet(session):
    """Jan-Mar after a December year-end: still valued, with a warning (the new 10-K isn't out yet)."""
    seed(session)
    v = value_company(session, TICKER, INPUTS, date(2001, 2, 1))
    assert v.dcf.value is not None and "over a year ago" in v.date_warning
    assert value_company(session, TICKER, INPUTS, TODAY).date_warning is None


def test_stale_10k(session):
    seed(session)
    v = value_company(session, TICKER, INPUTS, date(2002, 1, 1))
    assert v.dcf.value is None and v.dcf.missing_reason == (
        "the latest 10-K's fiscal year ended over two years ago; fetch the data again")


def test_unknown_company(session):
    with pytest.raises(LookupError, match="fetch it first"):
        value_company(session, "NOPE", INPUTS, TODAY)


def test_text_overrides_units():
    """Rates are percent text ("5" = 5%); amounts are USD millions, as the page shows them."""
    from financelab.services.company_valuation import overrides_from_text
    ov = overrides_from_text({"erp": "5", "minority_interest": "5000", "price": "12.5", "beta": "1.2"})
    assert ov.erp == D("0.05")
    assert ov.minority_interest == D("5000000000")  # 5,000 million = $5bn
    assert (ov.price, ov.beta) == (D("12.5"), D("1.2"))  # per share and plain number: unchanged


def test_shares_and_net_debt_can_be_entered(session):
    """A filer reporting no share count, debt or cash: both are asked for, and typing them completes the DCF."""
    seed(session, skip=("diluted_shares", "long_term_debt", "cash"))
    assert {"diluted_shares", "net_debt"} <= set(value_company(session, TICKER, INPUTS, TODAY).needs_input)
    v = value_company(session, TICKER, replace(INPUTS, diluted_shares=D(10), net_debt=D(40), cost_of_debt=D("0.06")),
                      TODAY)
    assert v.needs_input == [] and v.dcf.value is not None
    assert v.diluted_shares.provenance is Provenance.ASSUMPTION and v.net_debt.value.amount == D(40)


# --- Euro WACC inputs ----------------------------------------------------

def test_credit_spread_builds_cost_of_debt(session):
    # stored risk-free 4% + illustrative spread 2% = 6%
    seed(session)
    v = value_company(session, TICKER, replace(INPUTS, credit_spread=D("0.02")), TODAY)
    assert v.cost_of_debt.value == D("0.06") and "credit spread of 2.00%" in v.cost_of_debt.source


def test_country_risk_premium_scales_with_beta(session):
    # r_e rises by β x CRP: with CRP 1%, by β x 0.01
    seed(session)
    base = value_company(session, TICKER, INPUTS, TODAY)
    with_crp = value_company(session, TICKER, replace(INPUTS, country_risk_premium=D("0.01")), TODAY)
    assert base.country_risk_premium.value == 0 and base.country_risk_premium.provenance is Provenance.ASSUMPTION
    diff = with_crp.cost_of_equity.value - base.cost_of_equity.value
    assert diff.quantize(D("1e-12")) == (base.beta_used.value * D("0.01")).quantize(D("1e-12"))  # 28-digit rounding


def test_eur_risk_free_is_ecb_rate_converted_to_annual(session):
    # illustrative 3% continuous -> e^0.03 - 1 = 0.0304545 annual
    session.add(Rate(series=EUR_RATE_SERIES, rate_date=date(2000, 1, 31), value=D("0.03"), provenance="SOURCED",
                     source="illustrative"))
    session.flush()
    rf = _risk_free(session, TODAY, None, "EUR")
    assert rf.value.quantize(D("0.0000001")) == D("0.0304545") and rf.provenance is Provenance.CALCULATED
    assert _risk_free(session, TODAY, None, "GBP").value is None  # no gilt yield stored: asks, never borrows another
    assert _risk_free(session, TODAY, None, "CHF").value is None


def test_gbp_risk_free_is_the_gilt_par_yield_as_published(session):
    from financelab.ingestion.market import GBP_RATE_SERIES
    session.add(Rate(series=GBP_RATE_SERIES, rate_date=date(2000, 1, 31), value=D("0.05092"), provenance="SOURCED",
                     source="illustrative"))
    session.flush()
    rf = _risk_free(session, TODAY, None, "GBP")
    assert (rf.value, rf.provenance) == (D("0.05092"), Provenance.SOURCED)
    assert rf.source == "10-year gilt par yield on 2000-01-31: illustrative"


def test_cost_of_debt_and_spread_not_both():
    with pytest.raises(ValueError, match="not both"):
        overrides_from_text({"cost_of_debt": "6", "credit_spread": "2"})


LEI, EUR_TICKER = "000000000000EXAMPLE1", "EXB.AS"


def seed_eur(session, price_currency="EUR"):
    """The same three years as seed(), filed under IFRS tags in EUR by an ESEF filer."""
    session.add(Company(company_id=LEI, id_scheme="LEI", currency="EUR", ticker=EUR_TICKER, name="Example N.V.",
                        source="illustrative"))
    session.flush()
    for year, revenue in ((1997, 100), (1998, 110), (1999, 121)):
        for item, value in (YEAR | dict(revenue=revenue)).items():
            if not IFRS_LINE_ITEMS[item]:
                continue  # not mapped for IFRS: working capital (typed below)
            start = None if item in INSTANT_ITEMS else date(year, 1, 1)
            session.add(FinancialFact(
                company_id=LEI, taxonomy="ifrs-full", concept=IFRS_LINE_ITEMS[item][0], unit="EUR", period_start=start,
                period_end=date(year, 12, 31), form="ESEF", accession=f"esef-{year}", filed=date(year + 1, 3, 1),
                value=D(value), provenance="SOURCED", source="illustrative"))
    session.add(Price(symbol=EUR_TICKER, price_date=date(2000, 1, 31), close=D(50), currency=price_currency,
                      provenance="SOURCED", source=REAL_SOURCE))
    session.flush()


# what the EUR company lacks (an AEX beta, a euro rate, IFRS working capital) is typed in, the same for both
SAME = replace(INPUTS, beta=D(2), risk_free=D("0.04"), nwc_pct_of_change=D("0.1"))


def test_eur_ifrs_company_values_like_its_usd_twin(session):
    """Same figures, same inputs: the same value per share, only the currency differs."""
    seed(session)
    seed_eur(session)
    usd = value_company(session, TICKER, SAME, TODAY)
    eur = value_company(session, " exb.as ", SAME, TODAY)  # found as typed, not turned into EXB-AS
    assert (eur.ticker, eur.currency, eur.name) == (EUR_TICKER, "EUR", "Example N.V.")
    assert eur.history[-1]["revenue"].source.startswith("Revenue in ESEF")
    assert usd.dcf.value is not None and eur.dcf.value is not None
    assert eur.dcf.value.value_per_share.currency == "EUR" and usd.dcf.value.value_per_share.currency == "USD"
    assert eur.dcf.value.value_per_share.amount == usd.dcf.value.value_per_share.amount
    assert eur.net_debt.value.amount == usd.net_debt.value.amount == 40  # Borrowings 50 - cash 10


def test_price_in_another_currency_is_asked_for(session):
    seed_eur(session, price_currency="USD")
    v = value_company(session, EUR_TICKER, SAME, TODAY)
    assert "price" in v.needs_input
    assert v.price.missing_reason == (
        "the stored price is in USD but the accounts are in EUR, and there is no ECB EUR/USD reference rate for "
        "2000-01-31 (run python -m financelab.ingestion.ecb); enter the share price in EUR")


def test_price_in_another_currency_is_converted_at_the_same_days_ecb_rate(session):
    """Illustrative: a 50-dollar close at 1.25 dollars per euro is 40 euros. A rate from another day is not used."""
    seed_eur(session, price_currency="USD")
    session.add(Rate(series="EURUSD_DAILY", rate_date=date(2000, 1, 28), value=D("1.10"), provenance="SOURCED",
                     source="illustrative"))
    session.flush()
    assert value_company(session, EUR_TICKER, SAME, TODAY).price.value is None  # Friday's rate, Monday's close
    session.add(Rate(series="EURUSD_DAILY", rate_date=date(2000, 1, 31), value=D("1.25"), provenance="SOURCED",
                     source="illustrative"))
    session.flush()
    price = value_company(session, EUR_TICKER, SAME, TODAY).price
    assert (price.value, price.provenance) == (Money(D(40), "EUR"), Provenance.CALCULATED)
    assert "50 USD close on 2000-01-31" in price.source and "1.25 USD per EUR" in price.source



def add_aex_and_stock(session):
    m = st = D(100)  # the AEX alternates +1% / -1%, the stock +2% / -2% -> beta 2
    for week in range(60):
        day = date(1998, 11, 1) + timedelta(weeks=week)
        session.add_all([Price(symbol="^AEX", price_date=day, close=round(m, 6), currency="EUR",
                               provenance="SOURCED", source=ADJUSTED_SOURCE),
                         Price(symbol=EUR_TICKER, price_date=day, close=round(st, 6), currency="EUR",
                               provenance="SOURCED", source=ADJUSTED_SOURCE)])
        sign = 1 if week % 2 == 0 else -1
        m, st = m * (1 + sign * D("0.01")), st * (1 + sign * D("0.02"))


def test_eur_beta_is_against_the_aex_and_erp_is_labelled_an_assumption(session):
    seed_eur(session)
    add_aex_and_stock(session)
    add_erp(session, date(2000, 1, 1), "0.0441")
    v = value_company(session, EUR_TICKER, Overrides(), TODAY)
    assert abs(v.beta.value.beta - 2) < D("0.0001")
    assert v.beta_used.source == "raw regression beta vs ^AEX, weekly returns"
    assert v.erp.provenance == Provenance.ASSUMPTION and "mature-market premium for a EUR company" in v.erp.source


def test_beta_index_follows_the_listing_not_the_reporting_currency(session):
    """Like RELX: accounts in GBP (no GBP index set), shares traded in EUR -> beta against the AEX."""
    seed_eur(session)
    session.get(Company, LEI).currency = "GBP"
    add_aex_and_stock(session)
    session.flush()
    v = value_company(session, EUR_TICKER, Overrides(), TODAY)
    assert abs(v.beta.value.beta - 2) < D("0.0001")
    assert v.beta_used.source == "raw regression beta vs ^AEX, weekly returns"


def test_fetch_of_a_stored_esef_company_refreshes_market_data_only(session, monkeypatch):
    from financelab.ingestion.market import MarketResult
    from financelab.services import company_valuation as cv
    seed_eur(session)
    calls = []
    monkeypatch.setattr(cv, "ingest_market", lambda s, t, currency, today: calls.append((t, currency)) or
                        MarketResult("ok", "ok", "ok", "ok"))
    monkeypatch.setattr(cv, "ingest_company", lambda *a: pytest.fail("a stored ESEF company must not go to the SEC"))
    out = cv.fetch_company(session, "exb.as", TODAY)
    assert calls == [(EUR_TICKER, "EUR")]
    assert out["filings"]["company_id"] == LEI and out["filings"]["facts_inserted"] == 0
    assert out["filings"]["facts_skipped"] > 0 and "ingestion.esef EXB.AS" in out["filings"]["source"]


def test_real_closes_in_another_currency_are_converted_day_by_day(session):
    """Illustrative: 50 and 55 dollars at 1.25 and 1.10 dollars per euro are 40 and 50 euros; a day without a rate drops."""
    from financelab.services.company_valuation import _real_closes

    days = date(2000, 1, 26), date(2000, 1, 27), date(2000, 1, 28)
    for day, close in zip(days, (50, 55, 60)):
        session.add(Price(symbol="EXC.AS", price_date=day, close=D(close), currency="USD", provenance="SOURCED",
                          source=REAL_SOURCE))
    for day, rate in zip(days[:2], ("1.25", "1.10")):
        session.add(Rate(series="EURUSD_DAILY", rate_date=day, value=D(rate), provenance="SOURCED", source="illustrative"))
    session.flush()
    assert _real_closes(session, "EXC.AS", "EUR") == {days[0]: D(40), days[1]: D(50)}
    assert _real_closes(session, "EXC.AS", "USD") == {days[0]: D(50), days[1]: D(55), days[2]: D(60)}


def test_incomplete_debt_blocks_the_dcf_until_net_debt_is_typed(session):
    seed(session, skip=("long_term_debt",))  # interest of 3, no debt line
    v = value_company(session, TICKER, INPUTS, TODAY)
    assert v.net_debt.value is None and v.gross_debt.value is None and v.dcf.value is None
    assert {"net_debt", "cost_of_debt"} <= set(v.needs_input)

    typed = value_company(session, TICKER, replace(INPUTS, net_debt=D(40), cost_of_debt=D("0.06")), TODAY)
    assert typed.gross_debt.value == Money(D(40), "USD")  # stands in for gross debt, so debt has a weight in WACC
    assert typed.gross_debt.provenance is Provenance.ASSUMPTION
    assert typed.wacc.value < typed.cost_of_equity.value and typed.dcf.value is not None
