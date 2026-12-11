"""Eurostat: NL vs euro area headline indicators, and government debt data for debt dynamics.

Usage:  python -m financelab.ingestion.eurostat
Stores every month/quarter since 2015 for the Netherlands and the euro area (EA21, fixed composition), and
yearly government debt, interest, budget balance and nominal GDP since 1995 (EUR million) for FISCAL_GEOS.
Re-running updates revised values. Rates are stored as fractions (3.0% -> 0.03).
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
from financelab.ingestion.audit import attempt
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


# Core inflation for the Taylor rule variants (not on the NL vs euro area dashboard): HICP excluding energy, food,
# alcohol and tobacco, the ECB's usual core measure. Same dataset and licence as headline HICP.
CORE_HICP = Indicator("HICP_CORE_YOY", "Core inflation (HICP excl. energy, food, alcohol, tobacco, y/y)", "prc_hicp_minr",
                      "M.RCH_A.TOT_X_NRG_FOOD.{geo}", "2015-01")


def series(geo: str, indicator: Indicator) -> str:
    return f"{geo}_{indicator.name}"


def source(indicator: Indicator) -> str:
    return f"Source: Eurostat {indicator.dataset} (CC BY 4.0)"


def _period(text: str) -> date:
    """'2026-10' -> 1 Oct 2026; '2026-Q3' -> 1 Jul 2026; '2025' -> 1 Jan 2025 (the period's first day)."""
    if "-" not in text:
        return date(int(text), 1, 1)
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


# Government finance, EUR million, general government (S13). Series are named <geo>_<Eurostat item>, e.g. NL_GD.
FISCAL_GEOS = ("NL", "EA21", "DE", "FR", "IT", "ES")
FISCAL_START = "1995"
FISCAL = (  # (dataset, SDMX key with {geo}, items it returns)
    ("gov_10dd_edpt1", "A.MIO_EUR.S13.GD.{geo}", ("GD",)),  # gross debt, Maastricht definition
    ("gov_10a_main", "A.MIO_EUR.S13.D41PAY+B9.{geo}", ("D41PAY", "B9")),  # interest paid; balance (deficit < 0)
    ("nama_10_gdp", "A.CP_MEUR.B1GQ.{geo}", ("B1GQ",)),  # nominal GDP
)
FISCAL_UNIT = "EUR million"


def fiscal_series(geo: str, item: str) -> str:
    return f"{geo}_{item}"


def fiscal_source(dataset: str) -> str:
    return f"Source: Eurostat {dataset} (CC BY 4.0)"


def parse_levels(csv_text: str) -> list[tuple[str, str, date, Decimal]]:
    """(geo, na_item, year's first day, EUR million) from Eurostat SDMX-CSV; blanks skipped, never read as 0."""
    reader = csv.DictReader(io.StringIO(csv_text))
    for name in ("geo", "na_item", "unit", "TIME_PERIOD", "OBS_VALUE"):
        if name not in (reader.fieldnames or []):
            raise ValueError(f"column {name!r} not found; the Eurostat file layout changed")
    out = []
    for r in reader:
        if r["unit"] not in ("MIO_EUR", "CP_MEUR"):  # never mix in % of GDP or national currency
            raise ValueError(f"unit {r['unit']!r} is not EUR million")
        if r["OBS_VALUE"].strip():
            out.append((r["geo"], r["na_item"], _period(r["TIME_PERIOD"]), Decimal(r["OBS_VALUE"].strip())))
    return out


def ingest_fiscal(session: Session, dataset: str, key: str, items: tuple[str, ...], *,
                  fetch: Callable = eurostat.sdmx_csv) -> int:
    """Store one fiscal dataset for every geo in FISCAL_GEOS; refuses a file missing any geo/item pair."""
    rows = parse_levels(fetch(dataset, key.format(geo="+".join(FISCAL_GEOS)), FISCAL_START))
    missing = {(g, i) for g in FISCAL_GEOS for i in items} - {(g, i) for g, i, _, _ in rows}
    if missing:
        raise LookupError(f"Eurostat {dataset} returned nothing for {sorted(missing)}")
    stmt = insert(MacroObservation).values([
        dict(series=fiscal_series(g, i), period=p, value=v, unit=FISCAL_UNIT, provenance="SOURCED",
             source=fiscal_source(dataset)) for g, i, p, v in rows])
    session.execute(stmt.on_conflict_do_update(constraint="uq_macro_series_period_source",
                                               set_=dict(value=stmt.excluded.value, loaded_at=stmt.excluded.loaded_at)))
    return len(rows)


def main(argv: list[str]) -> int:
    from financelab.db.session import get_sessionmaker

    if argv:
        print(__doc__)
        return 2
    with get_sessionmaker().begin() as session:
        results = {i.label: attempt(session, f"Eurostat {i.label}", lambda i=i: ingest_indicator(session, i))
                   for i in INDICATORS + (CORE_HICP,)}
        results |= {f"government {dataset}": attempt(session, f"Eurostat government {dataset}",
                                                     lambda f=(dataset, key, items): ingest_fiscal(session, *f))
                    for dataset, key, items in FISCAL}
    for name, status in results.items():
        print(f"{name}: {status}")
    return 0 if all(s == "ok" for s in results.values()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
