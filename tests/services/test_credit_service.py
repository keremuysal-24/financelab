"""Illustrative company from the valuation tests: EBIT 20, D&A 5, debt 50, cash 10, interest 3 (in USD)."""

from decimal import Decimal as D

import pytest

from financelab.core.credit import Status
from financelab.core.values import Money, Provenance
from financelab.services.credit import credit_report
from tests.conftest import needs_db
from tests.services.test_company_valuation_service import TICKER, seed

pytestmark = needs_db


def test_ratios_from_the_reports_and_typed_covenants(session):
    seed(session)
    r = credit_report(session, TICKER, {"max_leverage": "2", "min_cover": "5"})
    last = r.years[-1]
    assert len(r.years) == 3 and last.ebitda.value == Money(D(25), "USD")
    assert last.net_debt_to_ebitda.value == D("1.6")  # 40 / 25
    assert last.ebitda_cover.value == D(25) / 3
    assert r.leverage_test.headroom.value == D("0.2")  # floor 40 / 2 = 20
    assert r.cover_test.headroom.value == D("0.4")  # floor 5 x 3 = 15
    assert r.tighter == "leverage" and r.debt_room.value.amount == 10
    assert r.max_leverage.provenance is Provenance.ASSUMPTION


def test_no_covenant_typed_means_no_test(session):
    seed(session)
    r = credit_report(session, TICKER, {"max_leverage": " "})
    assert r.leverage_test is None and r.cover_test is None and r.debt_room is None and r.tighter is None


def test_typed_figures_replace_only_the_latest_year(session):
    seed(session, skip=("long_term_debt", "d_and_a"))  # interest with no debt line: net debt missing
    blank = credit_report(session, TICKER, {"max_leverage": "4"})
    assert blank.leverage_test.status is Status.UNKNOWN and "enter net debt yourself" in blank.years[-1].net_debt.missing_reason
    # amounts are in millions; a typed 0 is a real value, not a blank
    r = credit_report(session, TICKER, {"ebitda": "100", "net_debt": "300", "interest": "0", "max_leverage": "4", "min_cover": "3"})
    assert r.years[-1].net_debt_to_ebitda.value == 3 and r.years[-1].ebitda.provenance is Provenance.ASSUMPTION
    assert r.years[0].net_debt.value is None
    assert r.cover_test.status is Status.NOT_APPLICABLE


@pytest.mark.parametrize("text", [{"max_leverage": "0"}, {"min_cover": "-1"}, {"interest": "-5"}, {"ebitda": "1,000"}])
def test_bad_input_is_refused(session, text):
    seed(session)
    with pytest.raises(ValueError):
        credit_report(session, TICKER, text)


def test_unknown_company(session):
    with pytest.raises(LookupError):
        credit_report(session, "NOPE", {})
