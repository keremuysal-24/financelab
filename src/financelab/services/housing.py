"""Dutch house prices from CBS: the latest month, nominal and real growth, and the worst fall on record. No formulas here."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from financelab.core.macro import year_on_year
from financelab.core.returns import real_return
from financelab.core.risk import Drawdown, max_drawdown
from financelab.core.values import Money, Provenance, Tagged
from financelab.db.models import MacroObservation
from financelab.ingestion import cbs
from financelab.services.macro import TOLERANCE

MONTHS = 13


@dataclass(frozen=True)
class HouseMonth:
    month: date
    index: Decimal  # SOURCED, 2020=100
    published: Tagged[Decimal]  # SOURCED: CBS's year-on-year change, a fraction
    ours: Tagged[Decimal]  # CALCULATED from the index
    agrees: bool | None  # None when either side is missing
    inflation: Tagged[Decimal]  # SOURCED: CBS CPI inflation, same month
    real: Tagged[Decimal]  # CALCULATED: (1 + house prices) / (1 + inflation) - 1
    sales: int | None  # SOURCED: homes sold that month
    average_price: Tagged[Money]  # SOURCED: average sale price (moves with the mix of homes sold too)


@dataclass(frozen=True)
class HousePrices:
    source: str
    unit: str
    loaded_at: datetime
    months: list[HouseMonth]  # newest first
    worst_fall: Tagged[Drawdown]  # nominal index, whole history
    worst_real_fall: Tagged[Drawdown]  # index / CPI, from when both exist
    real_since: date | None  # first month with both: the stored CPI starts later than the house index


def _series(session: Session, series: str, source: str) -> dict[date, Decimal]:
    return dict(session.execute(select(MacroObservation.period, MacroObservation.value).where(
        MacroObservation.series == series, MacroObservation.source == source)).all())


def dutch_house_prices(session: Session, months: int = MONTHS) -> HousePrices:
    """Raises LookupError if nothing has been loaded yet."""
    index = _series(session, cbs.HOUSE_INDEX, cbs.HOUSE_SOURCE)
    if not index:
        raise LookupError("no Dutch house prices loaded yet: run python -m financelab.ingestion.cbs")
    published = _series(session, cbs.HOUSE_YOY, cbs.HOUSE_SOURCE)
    sales = _series(session, cbs.HOUSE_SALES, cbs.HOUSE_SOURCE)
    avg = _series(session, cbs.HOUSE_AVG_PRICE, cbs.HOUSE_SOURCE)
    cpi, inflation = _series(session, cbs.CPI_SERIES, cbs.SOURCE), _series(session, cbs.INFLATION_SERIES, cbs.SOURCE)
    loaded_at = session.scalar(select(func.max(MacroObservation.loaded_at)).where(MacroObservation.source == cbs.HOUSE_SOURCE))

    def sourced(values: dict, m: date, what: str, source: str = cbs.HOUSE_SOURCE) -> Tagged:
        return (Tagged(values[m], Provenance.SOURCED, source) if m in values
                else Tagged(None, Provenance.SOURCED, source, missing_reason=f"CBS has no {what} for {m:%Y-%m}"))

    out = []
    for m in sorted(index, reverse=True)[:months]:
        ours, pub, infl = year_on_year(index, m), sourced(published, m, "year-on-year change"), sourced(inflation, m, "CPI inflation", cbs.SOURCE)
        agrees = None if ours.value is None or pub.value is None else abs(ours.value - pub.value) <= TOLERANCE
        nominal = pub.value if pub.value is not None else ours.value
        real = (real_return(nominal, infl.value) if nominal is not None and infl.value is not None
                else Tagged(None, Provenance.CALCULATED, missing_reason="needs both house price growth and CPI inflation"))
        price = (Tagged(Money(avg[m], "EUR"), Provenance.SOURCED, cbs.HOUSE_SOURCE) if m in avg
                 else Tagged(None, Provenance.SOURCED, cbs.HOUSE_SOURCE, missing_reason=f"no average price for {m:%Y-%m}"))
        out.append(HouseMonth(m, index[m], pub, ours, agrees, infl, real, int(sales[m]) if m in sales else None, price))
    # The CPI table (2025=100) and the house index (2020=100) have different bases; the ratio's level is meaningless,
    # but its falls are real-terms falls.
    real_index = {m: index[m] / cpi[m] for m in index.keys() & cpi.keys()}
    return HousePrices(cbs.HOUSE_SOURCE, cbs.HOUSE_INDEX_UNIT, loaded_at, out, max_drawdown(index), max_drawdown(real_index),
                       min(real_index, default=None))
