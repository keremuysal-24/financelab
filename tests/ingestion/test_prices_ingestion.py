"""All prices here are illustrative, not real market data."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select

from financelab.db.models import Price
from financelab.ingestion.prices import import_csv, validate_rows
from tests.conftest import needs_db


def row(**overrides):
    return {"symbol": "example", "date": "2026-01-02", "close": "100.50", "currency": "usd"} | overrides


def test_valid_row_is_normalized():
    good, errors = validate_rows([row()], source="csv:t.csv")
    assert errors == []
    assert good == [dict(symbol="EXAMPLE", price_date=date(2026, 1, 2), close=Decimal("100.50"),
                         currency="USD", provenance="SOURCED", source="csv:t.csv")]


@pytest.mark.parametrize(
    ("overrides", "fragment"),
    [
        ({"symbol": " "}, "symbol"),
        ({"date": "02/01/2026"}, "YYYY-MM-DD"),
        ({"close": "0"}, "positive"),
        ({"close": "-1"}, "positive"),
        ({"close": "1,000"}, "positive number"),
        ({"close": "1.1234567"}, "more than 6 decimal places"),
        ({"close": "1e14"}, "too large"),
        ({"currency": "US$"}, "ISO"),
    ],
)
def test_bad_rows_rejected_with_reason(overrides, fragment):
    good, errors = validate_rows([row(**overrides)], source="csv:t.csv")
    assert good == []
    assert errors[0].line == 2 and fragment in errors[0].message


def test_error_line_numbers_count_header():
    _, errors = validate_rows([row(), row(close="x")], source="s")
    assert [e.line for e in errors] == [3]


def write_csv(tmp_path, text):
    p = tmp_path / "prices.csv"
    p.write_text(text)
    return p


def test_missing_column_reported_without_db(tmp_path):
    p = write_csv(tmp_path, "symbol,date,close\nEXAMPLE,2026-01-02,1\n")
    inserted, skipped, errors = import_csv(None, p)  # never reaches the DB
    assert (inserted, skipped) == (0, 0)
    assert errors[0].line == 1 and "currency" in errors[0].message


@needs_db
def test_import_then_reimport_skips_duplicates(session, tmp_path):
    p = write_csv(tmp_path, "symbol,date,close,currency\nEXAMPLE,2026-01-02,100.5,USD\nEXAMPLE,2026-01-05,101,USD\n")
    assert import_csv(session, p) == (2, 0, [])
    assert import_csv(session, p) == (0, 2, [])
    closes = session.scalars(select(Price.close).where(Price.symbol == "EXAMPLE").order_by(Price.price_date)).all()
    assert closes == [Decimal("100.5"), Decimal("101")]


@needs_db
def test_one_bad_row_loads_nothing(session, tmp_path):
    p = write_csv(tmp_path, "symbol,date,close,currency\nEXAMPLE,2026-01-02,100.5,USD\nEXAMPLE,2026-01-05,-1,USD\n")
    inserted, skipped, errors = import_csv(session, p)
    assert (inserted, skipped, len(errors)) == (0, 0, 1)
    assert session.scalars(select(Price).where(Price.symbol == "EXAMPLE")).all() == []  # DB may hold real prices
