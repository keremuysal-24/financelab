"""NL vs euro area headline indicators from Eurostat: one definition per indicator for both sides.

Usage:  python -m financelab.ingestion.eurostat
Stores every month/quarter since 2015 for the Netherlands and the euro area (EA21, fixed composition);
re-running updates revised values. Rates are stored as fractions (3.0% -> 0.03).
"""

import csv
import io
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from financelab.db.models import MacroObservation
from financelab.ingestion.market import _attempt
from financelab.providers import eurostat

GEOS = ("NL", "EA21")  # EA21: today's 21 members over the whole history, so the series doesn't jump when one joins


@dataclass(frozen=True)
class Indicator:
    name: str  # series suffix: NL_HICP_YOY, EA21_HICP_YOY
    label: str
    dataset: str
    key: str  # SDMX key with {geo}
    start: str


INDICATORS = (
    Indicator("HICP_YOY", "Inflation (HICP, y/y)", "prc_hicp_minr", "M.RCH_A.TOTAL.{geo}", "2015-01"),
    Indicator("UNEMP", "Unemployment rate", "une_rt_m", "M.SA.TOTAL.PC_ACT.T.{geo}", "2015-01"),
    Indicator("GDP_YOY", "Real GDP growth (y/y)", "namq_10_gdp", "Q.CLV_PCH_SM.SCA.B1GQ.{geo}", "2015-Q1"),
)


def series(geo: str, indicator: Indicator) -> str:
    return f"{geo}_{indicator.name}"


def source(indicator: Indicator) -> str:
    return f"Source: Eurostat {indicator.dataset} (CC BY 4.0)"


def _period(text: str) -> date:
    """'2026-10' -> 1 Oct 2026; '2026-Q3' -> 1 Jul 2026 (the period's first day)."""
    year, rest = text.split("-")
    return date(int(year), 3 * int(rest[1:]) - 2 if rest.startswith("Q") else int(rest), 1)


def parse_csv(csv_text: str) -> list[tuple[str, date, Decimal]]:
    """(geo, period, value as a fraction) from Eurostat SDMX-CSV; blank cells are skipped, never read as 0."""
    reader = csv.DictReader(io.StringIO(csv_text))
    for name in ("geo", "TIME_PERIOD", "OBS_VALUE"):
        if name not in (reader.fieldnames or []):
            raise ValueError(f"column {name!r} not found; the Eurostat file layout changed")
    out = []
    for r in reader:
        if not r["OBS_VALUE"].strip():
            continue
        value = Decimal(r["OBS_VALUE"].strip()) / 100  # Eurostat publishes percent
        if not Decimal("-0.3") < value < Decimal("0.5"):
            raise ValueError(f"{r['OBS_VALUE']}% for {r['geo']} {r['TIME_PERIOD']} is out of range: the unit may have changed")
        out.append((r["geo"], _period(r["TIME_PERIOD"]), value))
    return out


def ingest_indicator(session: Session, indicator: Indicator, *, fetch: Callable = eurostat.sdmx_csv) -> int:
    """Store one indicator for every geo in GEOS; returns the number of observations. Revisions overwrite."""
    rows = parse_csv(fetch(indicator.dataset, indicator.key.format(geo="+".join(GEOS)), indicator.start))
    missing = set(GEOS) - {geo for geo, _, _ in rows}
    if missing:  # a one-sided comparison is no comparison: store nothing
        raise LookupError(f"Eurostat {indicator.dataset} returned nothing for {', '.join(sorted(missing))}")
    stmt = insert(MacroObservation).values([
        dict(series=series(geo, indicator), period=p, value=v, unit="fraction", provenance="SOURCED",
             source=source(indicator)) for geo, p, v in rows])
    session.execute(stmt.on_conflict_do_update(constraint="uq_macro_series_period_source",
                                               set_=dict(value=stmt.excluded.value, loaded_at=stmt.excluded.loaded_at)))
    return len(rows)


def main(argv: list[str]) -> int:
    from financelab.db.session import get_sessionmaker

    if argv:
        print(__doc__)
        return 2
    with get_sessionmaker().begin() as session:
        results = {i.label: _attempt(session, lambda i=i: ingest_indicator(session, i)) for i in INDICATORS}
    for name, status in results.items():
        print(f"{name}: {status}")
    return 0 if all(s == "ok" for s in results.values()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
