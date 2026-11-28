"""All figures here are illustrative, not real company data (fixture from the valuation service tests)."""

from datetime import date
from decimal import Decimal as D

from financelab.core.values import Money, Provenance
from financelab.services.company_snapshot import company_snapshot
from financelab.services.company_valuation import Overrides
from tests.conftest import needs_db
from tests.services.test_company_valuation_service import INPUTS, TICKER, TODAY, seed

pytestmark = needs_db


def test_business_and_balance_from_10k(session):
    seed(session)
    s = company_snapshot(session, TICKER, INPUTS, TODAY)
    assert s.ebit_margin.value == D(20) / D(121)  # FY1999: EBIT 20 on revenue 121
    assert s.revenue_growth_3y.value is None and "4 fiscal years" in s.revenue_growth_3y.missing_reason
    assert s.reported_net_debt.value == Money(D(40), "USD")  # debt 50 - cash 10
    assert s.net_debt_to_ebitda.value == D("1.6")  # 40 / (20 + 5)


def test_overrides_do_not_touch_reported_figures(session):
    seed(session)
    ov = Overrides(erp=D("0.05"), terminal_growth=D("0.02"), net_debt=D(999), ebit_margin=D("0.5"))
    s = company_snapshot(session, TICKER, ov, TODAY)
    assert s.reported_net_debt.value == Money(D(40), "USD")
    assert s.ebit_margin.value == D(20) / D(121)
    assert s.valuation.net_debt.value == Money(D(999), "USD")  # the value section does use the override


def test_returns_and_upside(session):
    seed(session)
    s = company_snapshot(session, TICKER, INPUTS, TODAY)
    assert s.return_1y.value is not None and s.return_1y.value.start_date <= date(1999, 2, 1)
    assert s.cagr_5y.value is None and "price history starts 1998-11-01" in s.cagr_5y.missing_reason
    vps = s.valuation.dcf.value.value_per_share.amount
    assert s.upside.value == (vps - 50) / 50  # value vs the 50.00 close
    assert s.value_range.value.low.amount <= vps <= s.value_range.value.high.amount


def test_upside_missing_without_value(session):
    seed(session)
    s = company_snapshot(session, TICKER, Overrides(), TODAY)  # no ERP stored for 2000 -> no DCF
    assert s.upside.value is None and s.upside.provenance is Provenance.CALCULATED
    assert s.value_range is None
