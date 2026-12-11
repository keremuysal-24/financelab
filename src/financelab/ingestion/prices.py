"""Validate raw price rows, normalize them, and load them into the prices table.

Usage:  python -m financelab.ingestion.prices path/to/prices.csv
CSV columns: symbol,date,close,currency   (date as YYYY-MM-DD)
"""

import sys
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from financelab.core.values import parse_decimal
from financelab.db.models import Price
from financelab.providers.csv_file import read_csv_rows
from financelab.ingestion.audit import record_import

REQUIRED_COLUMNS = ("symbol", "date", "close", "currency")
MAX_DECIMALS = 6  # matches Numeric(20, 6); more would be silently rounded by Postgres
MAX_CLOSE = Decimal(10) ** 14  # 20 digits total - 6 after the point


@dataclass(frozen=True)
class RowError:
    line: int  # line number in the file, header is line 1
    message: str


def validate_rows(rows: list[dict[str, str]], source: str) -> tuple[list[dict], list[RowError]]:
    """Return (rows ready to insert, errors). Only use the rows if errors is empty."""
    good, errors = [], []
    for line, raw in enumerate(rows, start=2):
        problems = []
        symbol = (raw.get("symbol") or "").strip().upper()
        if not symbol or len(symbol) > 32:
            problems.append("symbol must be 1-32 characters")
        try:
            price_date = date.fromisoformat((raw.get("date") or "").strip())
        except ValueError:
            problems.append(f"date {raw.get('date')!r} is not YYYY-MM-DD")
        close = parse_decimal(raw.get("close") or "")
        if close is None or close <= 0:
            problems.append(f"close {raw.get('close')!r} must be a positive number")
        elif -close.as_tuple().exponent > MAX_DECIMALS:
            problems.append(f"close {raw.get('close')!r} has more than {MAX_DECIMALS} decimal places")
        elif close >= MAX_CLOSE:
            problems.append(f"close {raw.get('close')!r} is too large")
        currency = (raw.get("currency") or "").strip().upper()
        if len(currency) != 3 or not currency.isalpha():
            problems.append(f"currency {raw.get('currency')!r} is not a 3-letter ISO code")

        if problems:
            errors.append(RowError(line, "; ".join(problems)))
        else:
            good.append(
                dict(symbol=symbol, price_date=price_date, close=close, currency=currency,
                     provenance="SOURCED", source=source)
            )
    return good, errors


def load_prices(session: Session, rows: list[dict]) -> int:
    """Insert rows; rows already present (same symbol/date/source) are skipped. Returns rows inserted."""
    if not rows:
        return 0
    stmt = (
        insert(Price).values(rows)
        .on_conflict_do_nothing(constraint="uq_prices_symbol_date_source")
        .returning(Price.id)  # rowcount is unreliable (-1) for multi-row inserts; count returned ids
    )
    return len(session.execute(stmt).all())


def import_csv(session: Session, path: Path) -> tuple[int, int, list[RowError]]:
    """All or nothing: returns (inserted, skipped, errors); nothing is loaded if there are errors."""
    started = datetime.now(timezone.utc)
    columns, raw_rows = read_csv_rows(path)
    missing = [c for c in REQUIRED_COLUMNS if c not in columns]
    if missing:
        return 0, 0, [RowError(1, f"missing column(s): {', '.join(missing)}")]
    rows, errors = validate_rows(raw_rows, source=f"csv:{path.name}")
    if errors:
        return 0, 0, errors
    inserted = load_prices(session, rows)
    record_import(session, f"price CSV {path.name}", started, rows=len(rows), added=inserted)
    return inserted, len(rows) - inserted, []


def main(argv: list[str]) -> int:
    from financelab.db.session import get_sessionmaker

    if len(argv) != 1:
        print(__doc__)
        return 2
    with get_sessionmaker().begin() as session:  # commits on success, rolls back on error
        inserted, skipped, errors = import_csv(session, Path(argv[0]))
    for e in errors:
        print(f"line {e.line}: {e.message}")
    if errors:
        print(f"{len(errors)} bad row(s); nothing was loaded.")
        return 1
    print(f"inserted {inserted}, skipped {skipped} already present")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
