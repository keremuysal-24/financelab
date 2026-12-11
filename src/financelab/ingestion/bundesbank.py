"""Load the inflation-linked Bund's real yield and the Bund curve at 6 and 7 years from the Bundesbank, for breakeven
inflation (Guide 7.6c). Usage:  python -m financelab.ingestion.bundesbank
"""

import csv
import io
import re
import sys
from collections.abc import Callable
from datetime import date
from decimal import Decimal

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from financelab.db.models import Rate
from financelab.ingestion.audit import attempt
from financelab.providers import bundesbank

START = "2022-01-01"  # the 2033 linker was issued in 2021
LINKER_SERIES = "DE_ILB33_REAL"  # 16-character series column
LINKER_MATURITY = date(2033, 4, 15)
CURVE_YEARS = tuple(range(1, 13))  # whole years around the linker's remaining life, 11.3 years in 2022 down to 0


def curve_series(years: int) -> str:
    return f"DE_BUND{years}Y_ZC"


def source(what: str) -> str:
    return f"Source: Deutsche Bundesbank, {what}"


LINKER_SOURCE = source(f"yield of inflation-linked Bund {bundesbank.LINKER_ISIN} (0.1%, 15 Apr 2033), ISMA, daily")


def curve_source(years: int) -> str:
    return source(f"term structure of listed Federal securities (Svensson), {years} years residual maturity, daily")


def parse_csv(csv_text: str) -> list[tuple[date, Decimal]]:
    """(day, value as a fraction) from Bundesbank CSV: metadata rows and '.' (no value) are skipped, never read as 0."""
    out = []
    for row in csv.reader(io.StringIO(csv_text)):
        if len(row) < 2 or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", row[0]) or row[1].strip() in ("", "."):
            continue
        value = Decimal(row[1].strip()) / 100  # published in percent
        if not Decimal("-0.1") < value < Decimal("0.2"):
            raise ValueError(f"{row[1]}% on {row[0]} is out of range: the unit may have changed")
        out.append((date.fromisoformat(row[0]), value))
    if not out:
        raise LookupError("the Bundesbank file had no values")
    return out


def _store(session: Session, series: str, src: str, rows: list[tuple[date, Decimal]]) -> int:
    session.execute(insert(Rate).values([dict(series=series, rate_date=d, value=v, provenance="SOURCED", source=src)
                                         for d, v in rows]).on_conflict_do_nothing(constraint="uq_rates_series_date_source"))
    return len(rows)


def ingest_breakeven_inputs(session: Session, *, fetch: Callable = bundesbank.series_csv) -> int:
    n = _store(session, LINKER_SERIES, LINKER_SOURCE, parse_csv(fetch(*bundesbank.LINKER_KEY, START)))
    flow, key = bundesbank.BUND_CURVE_KEY
    for y in CURVE_YEARS:
        n += _store(session, curve_series(y), curve_source(y), parse_csv(fetch(flow, key.format(years=y), START)))
    return n


def main(argv: list[str]) -> int:
    from financelab.db.session import get_sessionmaker

    if argv:
        print(__doc__)
        return 2
    with get_sessionmaker().begin() as session:
        status = attempt(session, "Bundesbank breakeven inputs", lambda: ingest_breakeven_inputs(session))
    print(f"Bundesbank linker and Bund curve: {status}")
    return 0 if status == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
