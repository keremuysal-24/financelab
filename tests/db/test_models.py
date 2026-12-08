"""Round-trip tests against the real Postgres. Skipped unless DATABASE_URL is set.

Every test runs inside a transaction that is rolled back, so nothing is left in the DB.
All prices below are illustrative, not real market data.
"""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from financelab.db.models import Price
from tests.conftest import needs_db

pytestmark = needs_db


def price(**overrides) -> Price:
    fields = dict(
        symbol="EXAMPLE",
        price_date=date(2026, 1, 2),
        close=Decimal("123.456789"),
        currency="USD",
        provenance="SOURCED",
        source="illustrative-test",
    )
    return Price(**(fields | overrides))


def test_close_round_trips_as_exact_decimal(session):
    session.add(price())
    session.flush()
    session.expire_all()  # force a real read from the DB
    close = session.scalars(select(Price.close).where(Price.symbol == "EXAMPLE")).one()
    assert close == Decimal("123.456789")
    assert isinstance(close, Decimal)


@pytest.mark.parametrize(
    "bad",
    [
        {"close": Decimal("0")},  # prices must be positive
        {"currency": "usd"},  # ISO code, uppercase
        {"provenance": "GUESS"},  # not one of the four tags
        {"source": None},  # SOURCED without a source
    ],
)
def test_constraints_reject_bad_rows(session, bad):
    session.add(price(**bad))
    with pytest.raises(IntegrityError):
        session.flush()


def test_same_symbol_date_source_twice_rejected(session):
    session.add_all([price(), price()])
    with pytest.raises(IntegrityError):
        session.flush()


def test_calculated_row_may_have_no_source(session):
    session.add(price(provenance="CALCULATED", source=None))
    session.flush()


def test_two_unsourced_rows_same_symbol_date_rejected(session):
    # NULL sources count as equal here (NULLS NOT DISTINCT), so this is still a duplicate
    session.add_all([price(provenance="CALCULATED", source=None), price(provenance="CALCULATED", source=None)])
    with pytest.raises(IntegrityError):
        session.flush()


# --- companies, financial_facts, rates (all figures illustrative) ---

from financelab.db.models import Company, FinancialFact, Rate  # noqa: E402


def company() -> Company:
    return Company(company_id="0000000001", id_scheme="CIK", currency="USD", ticker="EXA", name="Example Corp", sic="3571",
                   fiscal_year_end="1231", source="illustrative-test")


def fact(**overrides) -> FinancialFact:
    fields = dict(
        company_id="0000000001", taxonomy="us-gaap", concept="Revenues", unit="USD",
        period_start=date(2024, 1, 1), period_end=date(2024, 12, 31), fiscal_year=2024,
        fiscal_period="FY", form="10-K", accession="0000000001-25-000001", filed=date(2025, 2, 1),
        value=Decimal("123.456789"), provenance="SOURCED", source="illustrative-test",
    )
    return FinancialFact(**(fields | overrides))


def rate(**overrides) -> Rate:
    fields = dict(series="UST10Y", rate_date=date(2026, 11, 26), value=Decimal("0.041"),
                  provenance="SOURCED", source="illustrative-test")
    return Rate(**(fields | overrides))


def test_fact_round_trips_decimal(session):
    session.add(company())
    session.flush()
    session.add(fact())
    session.flush()
    session.expire_all()
    value = session.scalars(select(FinancialFact.value).where(FinancialFact.company_id == "0000000001")).one()
    assert value == Decimal("123.456789") and isinstance(value, Decimal)


def test_duplicate_fact_rejected(session):
    session.add(company())
    session.flush()
    session.add_all([fact(), fact()])
    with pytest.raises(IntegrityError):
        session.flush()


def test_duplicate_instant_fact_rejected(session):
    # balance-sheet facts have no period_start; NULLs must still count as equal
    session.add(company())
    session.flush()
    session.add_all([fact(period_start=None), fact(period_start=None)])
    with pytest.raises(IntegrityError):
        session.flush()


def test_rate_duplicate_rejected(session):
    session.add_all([rate(), rate()])
    with pytest.raises(IntegrityError):
        session.flush()
