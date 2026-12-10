"""Illustrative company from test_company_valuation_service (not real data)."""

from decimal import Decimal as D

from financelab.core.values import Provenance
from financelab.services.company_valuation import value_company
from financelab.services.scenarios import dcf_scenarios
from tests.conftest import needs_db
from tests.services.test_company_valuation_service import INPUTS, TICKER, TODAY, seed

pytestmark = needs_db


def test_bear_base_bull_order_and_shifts(session):
    seed(session)
    bear, base, bull = dcf_scenarios(session, TICKER, INPUTS, TODAY, D("0.02"), D("0.03"))
    assert [s.name for s in (bear, base, bull)] == ["bear", "base", "bull"]
    assert bull.start_growth.value - base.start_growth.value == D("0.02")
    assert base.ebit_margin.value - bear.ebit_margin.value == D("0.03")
    assert bull.ebit_margin.provenance is Provenance.ASSUMPTION
    assert base.value_per_share.value == value_company(session, TICKER, INPUTS, TODAY).dcf.value.value_per_share
    assert bear.value_per_share.value.amount < base.value_per_share.value.amount < bull.value_per_share.value.amount


def test_zero_shift_gives_three_equal_values(session):
    seed(session)
    values = {s.value_per_share.value for s in dcf_scenarios(session, TICKER, INPUTS, TODAY, D(0), D(0))}
    assert len(values) == 1
