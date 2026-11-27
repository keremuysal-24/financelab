"""Round-trip tests against the real Postgres. Skipped unless DATABASE_URL is set.

Every test runs inside a transaction that is rolled back, so nothing is left in the DB.
All prices below are illustrative, not real market data.
"""

import os
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from financelab.db.models import Price
from financelab.db.session import get_engine

pytestmark = pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="DATABASE_URL not set")


@pytest.fixture
def session():
    with get_engine().connect() as conn:
        trans = conn.begin()
        with Session(bind=conn, join_transaction_mode="create_savepoint") as s:
            yield s
        trans.rollback()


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
    close = session.scalars(select(Price.close)).one()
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
