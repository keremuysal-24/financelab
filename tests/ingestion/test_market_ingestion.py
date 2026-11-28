"""All figures here are illustrative, not real market data. Dates are in 1999 so they never meet real fetched rows."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select

from financelab.db.models import Price, Rate
from financelab.ingestion.market import (
    ADJUSTED_SOURCE, REAL_SOURCE, ingest_market, parse_treasury_10y, to_decimal,
)
from tests.conftest import needs_db

CSV = ('Date,"1 Mo","3 Mo","10 Yr","30 Yr"\n'
       "11/26/1999,4.27,4.35,4.10,5.33\n"
       "11/25/1999,4.27,4.34,,5.24\n")  # a blank 10 Yr cell is skipped, never read as 0
TODAY = date(1999, 11, 27)


def fakes(close=None, weekly=None):
    return dict(
        close=close or (lambda s: (date(1999, 11, 26), 101.23456789, "USD")),
        weekly=weekly or (lambda s, years=5: ([(date(1999, 11, 19), 100.0), (date(1999, 11, 26), 101.0)], "USD")),
        treasury_csv=lambda year: CSV,
        today=TODAY,
    )


def test_parse_treasury_10y():
    assert parse_treasury_10y(CSV) == [(date(1999, 11, 26), Decimal("0.041"))]


def test_float_to_decimal():
    assert to_decimal(101.23456789) == Decimal("101.234568")
    assert to_decimal(float("nan")) is None
    assert to_decimal(0.0) is None  # a price must be positive


def boom(*args, **kwargs):
    raise ConnectionError("yahoo is down")


@needs_db
def test_yahoo_failure_reported(session):
    r = ingest_market(session, "EXA", **fakes(close=boom))
    assert r.price.startswith("missing (") and "yahoo is down" in r.price
    assert (r.adjusted, r.rate) == ("ok", "ok")


@needs_db
def test_non_usd_close_is_missing(session):
    r = ingest_market(session, "EXA", **fakes(close=lambda s: (date(1999, 11, 26), 10.0, "EUR")))
    assert r.price == "missing (currency is EUR, not USD)"


def adjusted_rows(session, symbol):
    return session.execute(select(Price.price_date, Price.close).where(
        Price.symbol == symbol, Price.source == ADJUSTED_SOURCE).order_by(Price.price_date)).all()


@needs_db
def test_adjusted_replaced_not_appended(session):
    ingest_market(session, "EXA", **fakes())
    second = lambda s, years=5: ([(date(1999, 11, 26), 99.5), (date(1999, 12, 3), float("nan"))], "USD")
    ingest_market(session, "EXA", **fakes(weekly=second))
    assert adjusted_rows(session, "EXA") == [(date(1999, 11, 26), Decimal("99.5"))]  # NaN row dropped
    assert adjusted_rows(session, "^GSPC") == [(date(1999, 11, 26), Decimal("99.5"))]


@needs_db
def test_real_close_and_rate_idempotent(session):
    ingest_market(session, "EXA", **fakes())
    ingest_market(session, "EXA", **fakes())
    closes = session.scalars(select(Price.close).where(Price.symbol == "EXA", Price.source == REAL_SOURCE)).all()
    assert closes == [Decimal("101.234568")]
    rates = session.scalars(select(Rate.value).where(Rate.series == "UST10Y", Rate.rate_date < date(2000, 1, 1))).all()
    assert rates == [Decimal("0.041")]


@needs_db
def test_later_close_same_day_replaces_intraday(session):
    """Fetching while the market is open stores a not-yet-final price; a later fetch must correct it."""
    ingest_market(session, "EXA", **fakes(close=lambda s: (date(1999, 11, 26), 100.0, "USD")))  # midday
    ingest_market(session, "EXA", **fakes(close=lambda s: (date(1999, 11, 26), 102.5, "USD")))  # after close
    closes = session.scalars(select(Price.close).where(Price.symbol == "EXA", Price.source == REAL_SOURCE)).all()
    assert closes == [Decimal("102.5")]
