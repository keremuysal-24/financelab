"""Load the euro risk-free rate: the ECB's euro area AAA 10-year spot yield, into the rates table.

Usage:  python -m financelab.ingestion.ecb
Stored as published: a continuously compounded rate. Converting it to annual compounding for a DCF is a
separate, visible CALCULATED step, never done silently here.
"""

import csv
import io
import sys
from collections.abc import Callable
from datetime import date
from decimal import Decimal

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from financelab.db.models import Rate
from financelab.providers import ecb

EUR_RATE_SERIES = "EA_AAA10Y_CC"  # CC = continuous compounding, so nobody mistakes it for an annual yield
SOURCE = "Source: ECB statistics, euro area AAA yield curve 10y spot rate (Svensson, continuous compounding)"
HISTORY_YEARS = 2


def parse_ecb_csv(csv_text: str) -> list[tuple[date, Decimal]]:
    """(date, rate as a fraction) from ECB csvdata: OBS_VALUE is in percent (3.30 -> 0.033). Blanks skipped."""
    reader = csv.DictReader(io.StringIO(csv_text))
    for name in ("TIME_PERIOD", "OBS_VALUE"):
        if name not in (reader.fieldnames or []):
            raise ValueError(f"column {name!r} not found; the ECB file layout changed")
    out = []
    for row in reader:
        cell = row["OBS_VALUE"].strip()
        if cell:
            out.append((date.fromisoformat(row["TIME_PERIOD"]), Decimal(cell) / 100))
    if any(not Decimal("-0.05") < v < Decimal("0.25") for _, v in out):  # euro yields went negative in 2015-2021
        raise ValueError("yields outside -5% to 25%: the unit may have changed")
    return out


def ingest_eur_rate(session: Session, *, fetch: Callable = ecb.series_csv, today: date) -> int:
    """Store the series; returns how many observations the ECB file had. Re-running adds only new dates."""
    rates = parse_ecb_csv(fetch(ecb.AAA_10Y_KEY, f"{today.year - HISTORY_YEARS}-01-01"))
    if not rates:
        raise LookupError("the ECB file had no 10-year yields")
    rows = [dict(series=EUR_RATE_SERIES, rate_date=d, value=v, provenance="SOURCED", source=SOURCE)
            for d, v in rates]
    session.execute(insert(Rate).values(rows).on_conflict_do_nothing(constraint="uq_rates_series_date_source"))
    return len(rows)


def main(argv: list[str]) -> int:
    from financelab.db.session import get_sessionmaker

    if argv:
        print(__doc__)
        return 2
    with get_sessionmaker().begin() as session:
        n = ingest_eur_rate(session, today=date.today())
    print(f"euro 10y AAA yield: {n} observations")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
