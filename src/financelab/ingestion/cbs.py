"""Dutch CPI and house prices from CBS StatLine: load them into the DB, then check the CPI against CBS's own inflation rate.

Usage:  python -m financelab.ingestion.cbs
Stores every month since Dec 2009 (re-running updates revised values), then prints the last 13 months:
CBS index, CBS inflation, our inflation from the index, and whether they agree.
"""

from collections.abc import Callable
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from financelab.db.models import MacroObservation
from financelab.providers import cbs
from financelab.ingestion.audit import record_import

CPI_TABLE = "86141NED"  # Consumentenprijzen; CPI 2025=100 (replaced 83131NED, 2015=100, stopped Dec 2025)
ALL_SPENDING = "T001112  "  # "Alle bestedingen": the headline CPI. CBS pads this key with two spaces.
SOURCE = f"CBS StatLine {CPI_TABLE} (CC BY 4.0)"
CPI_SERIES, CPI_UNIT = "NL_CPI", "2025=100"
INFLATION_SERIES = "NL_CPI_YOY"  # CBS's published year-on-year change, stored as a fraction (3.4% -> 0.034)

HOUSE_TABLE = "85773NED"  # Bestaande koopwoningen; verkoopprijzen prijsindex 2020=100 (replaced 83906NED, stopped 2023)
HOUSE_SOURCE = f"CBS StatLine {HOUSE_TABLE} (CC BY 4.0)"
HOUSE_INDEX, HOUSE_INDEX_UNIT = "NL_HPI", "2020=100"
HOUSE_YOY = "NL_HPI_YOY"  # CBS's year-on-year change of the index, as a fraction
HOUSE_SALES = "NL_HOUSE_SALES"  # existing owner-occupied homes sold that month
HOUSE_AVG_PRICE = "NL_HOUSE_AVG_PRICE"  # average sale price in euros (a mix effect: not a price index)


def parse_monthly(rows: list[dict], field: str) -> dict[date, Decimal]:
    """Monthly values of one field, keyed by the month's first day.

    Period codes look like '2026MM10'. Yearly averages ('2025JJ00') are skipped, and so are blank
    cells (e.g. a month with only a flash estimate of inflation): missing stays missing, never 0.
    """
    out = {}
    for row in rows:
        period, value = row["Perioden"], row[field]
        if period[4:6] == "MM" and value is not None:
            out[date(int(period[:4]), int(period[6:]), 1)] = Decimal(value)
    return out


def fetch_cpi() -> list[dict]:
    return cbs.typed_dataset(CPI_TABLE, f"Bestedingscategorieen eq '{ALL_SPENDING}'", "Perioden,CPI_1,JaarmutatieCPI_5")


def load_cpi(session: Session, fetch: Callable[[], list[dict]] = fetch_cpi) -> tuple[dict, dict]:
    """Store the CPI index and CBS's inflation rate; returns both as {month: value} (inflation as a fraction)."""
    started = datetime.now(timezone.utc)
    rows = fetch()
    index = parse_monthly(rows, "CPI_1")
    inflation = {m: v / 100 for m, v in parse_monthly(rows, "JaarmutatieCPI_5").items()}
    if not index:
        raise LookupError(f"CBS table {CPI_TABLE} returned no CPI months; the table layout may have changed")
    values = [dict(series=s, period=m, value=v, unit=u, provenance="SOURCED", source=SOURCE)
              for s, u, data in ((CPI_SERIES, CPI_UNIT, index), (INFLATION_SERIES, "fraction", inflation))
              for m, v in data.items()]
    _upsert(session, values)
    record_import(session, f"CBS {CPI_TABLE} CPI", started, rows=len(values))
    return index, inflation


def _upsert(session: Session, values: list[dict]) -> None:
    stmt = insert(MacroObservation).values(values)
    # Update, not skip: CBS revises figures, and a flash-estimate month later gets its final value.
    session.execute(stmt.on_conflict_do_update(constraint="uq_macro_series_period_source",
                                               set_=dict(value=stmt.excluded.value, unit=stmt.excluded.unit,
                                                         loaded_at=stmt.excluded.loaded_at)))


def fetch_house_prices() -> list[dict]:
    return cbs.typed_dataset(HOUSE_TABLE, "substringof('MM',Perioden)",
                             "Perioden,PrijsindexVerkoopprijzen_1,OntwikkelingTOVEenJaarEerder_3,VerkochteWoningen_4,GemiddeldeVerkoopprijs_7")


def load_house_prices(session: Session, fetch: Callable[[], list[dict]] = fetch_house_prices) -> dict[date, Decimal]:
    """Store CBS's house price index, its year-on-year change, monthly sales and the average price; returns the index."""
    started = datetime.now(timezone.utc)
    rows = fetch()
    index = parse_monthly(rows, "PrijsindexVerkoopprijzen_1")
    if not index:
        raise LookupError(f"CBS table {HOUSE_TABLE} returned no months; the table layout may have changed")
    series = (
        (HOUSE_INDEX, HOUSE_INDEX_UNIT, index),
        (HOUSE_YOY, "fraction", {m: v / 100 for m, v in parse_monthly(rows, "OntwikkelingTOVEenJaarEerder_3").items()}),
        (HOUSE_SALES, "count", parse_monthly(rows, "VerkochteWoningen_4")),
        (HOUSE_AVG_PRICE, "EUR", parse_monthly(rows, "GemiddeldeVerkoopprijs_7")),
    )
    values = [dict(series=s, period=m, value=v, unit=u, provenance="SOURCED", source=HOUSE_SOURCE)
              for s, u, data in series for m, v in data.items()]
    _upsert(session, values)
    record_import(session, f"CBS {HOUSE_TABLE} house prices", started, rows=len(values))
    return index


def main() -> None:
    from financelab.db.session import get_sessionmaker
    from financelab.services.macro import dutch_inflation

    with get_sessionmaker().begin() as session:
        index, published = load_cpi(session)
        print(f"Stored {len(index)} CPI months and {len(published)} inflation months from {SOURCE}")
        houses = load_house_prices(session)
        print(f"Stored {len(houses)} house price months from {HOUSE_SOURCE}")
        print(f"{'month':<8} {'CPI':>7} {'CBS %':>6} {'ours %':>7}  check")
        for r in reversed(dutch_inflation(session).months):
            ours = "-" if r.ours.value is None else f"{r.ours.value:.1%}"
            check = r.ours.missing_reason or ("ok" if r.agrees else "MISMATCH")
            cpi = "-" if r.cpi.value is None else f"{r.cpi.value:.2f}"
            print(f"{r.month:%Y-%m}  {cpi:>7}{r.published.value:>6.1%} {ours:>7}  {check}")


if __name__ == "__main__":
    main()
