"""Dutch inflation: load stored CBS figures, recompute inflation from the index with core, compare the two."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from financelab.core.macro import PeriodInflation, period_inflation, year_on_year
from financelab.core.values import Provenance, Tagged
from financelab.db.models import MacroObservation
from financelab.ingestion.cbs import CPI_SERIES, CPI_UNIT, INFLATION_SERIES, SOURCE

# CBS publishes inflation to 0.1 point, worked out from the unrounded index; ours uses the 2-decimal index.
TOLERANCE = Decimal("0.001")


@dataclass(frozen=True)
class InflationMonth:
    month: date
    cpi: Tagged[Decimal]  # SOURCED index level
    published: Tagged[Decimal]  # SOURCED: CBS's inflation, as a fraction
    ours: Tagged[Decimal]  # CALCULATED from the index
    agrees: bool | None  # None when either side is missing


@dataclass(frozen=True)
class Inflation:
    source: str
    unit: str
    loaded_at: datetime
    months: list[InflationMonth]  # newest first


def _series(session: Session, series: str) -> dict[date, Decimal]:
    rows = session.execute(select(MacroObservation.period, MacroObservation.value)
                           .where(MacroObservation.series == series, MacroObservation.source == SOURCE))
    return dict(rows.all())


def dutch_inflation(session: Session, months: int = 13) -> Inflation:
    """The latest `months` months. Raises LookupError if nothing has been loaded yet."""
    index, published = _series(session, CPI_SERIES), _series(session, INFLATION_SERIES)
    if not published:
        raise LookupError("no Dutch CPI loaded yet: run python -m financelab.ingestion.cbs")
    loaded_at = session.scalar(select(func.max(MacroObservation.loaded_at)).where(MacroObservation.source == SOURCE))
    out = []
    for m in sorted(published, reverse=True)[:months]:
        ours = year_on_year(index, m)
        cpi = (Tagged(index[m], Provenance.SOURCED, SOURCE) if m in index else
               Tagged(None, Provenance.SOURCED, SOURCE, missing_reason="CBS has not published the index yet"))
        agrees = None if ours.value is None else abs(ours.value - published[m]) <= TOLERANCE
        out.append(InflationMonth(m, cpi, Tagged(published[m], Provenance.SOURCED, SOURCE), ours, agrees))
    return Inflation(SOURCE, CPI_UNIT, loaded_at, out)


def _month(label: str, text: str) -> date:
    try:
        return date.fromisoformat(text.strip() + "-01")
    except ValueError:
        raise ValueError(f"{label}: {text!r} is not a month (use YYYY-MM)") from None


def dutch_period_inflation(session: Session, start_text: str, end_text: str) -> tuple[str, Tagged[PeriodInflation]]:
    """Dutch CPI inflation between two months typed as YYYY-MM, with its source.

    Raises ValueError on a bad month and LookupError if no CPI has been loaded yet.
    """
    start, end = _month("From", start_text), _month("To", end_text)
    index = _series(session, CPI_SERIES)  # one series, one base year (CPI_UNIT)
    if not index:
        raise LookupError("no Dutch CPI loaded yet: run python -m financelab.ingestion.cbs")
    return SOURCE, period_inflation(index, start, end)
