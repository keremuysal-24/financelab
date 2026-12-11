"""Data-quality report on every stored price series: load each (symbol, source) series, call core.quality.

Doubles as the audit log of what was loaded when: every price row keeps its loaded_at timestamp.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from financelab.core.quality import PriceQuality, overdue, price_quality
from financelab.core.values import Provenance, Tagged
from financelab.ingestion.ecb import DFR_SERIES, SPF_SERIES
from financelab.db.models import ImportRun, MacroObservation, Price, Rate


@dataclass(frozen=True)
class SeriesQuality:
    symbol: str
    source: str | None
    currencies: list[str]  # more than one is an error: returns across them would mix currencies
    last_loaded: datetime  # when this series was last written to the database
    quality: PriceQuality
    issues: int  # the quality issues, plus one if the currencies are mixed


def price_quality_report(session: Session, today: date, symbol: str | None = None) -> list[SeriesQuality]:
    """One row per stored (symbol, source) series, the ones with most issues first."""
    q = select(Price.symbol, Price.source, Price.currency, Price.price_date, Price.close, Price.loaded_at)
    if symbol:
        q = q.where(Price.symbol == symbol.strip().upper())
    closes, currencies, loaded = defaultdict(dict), defaultdict(set), {}
    for sym, src, ccy, day, close, at in session.execute(q):
        key = (sym, src)
        closes[key][day] = close
        currencies[key].add(ccy)
        loaded[key] = max(loaded.get(key, at), at)
    if not closes:
        raise LookupError(f"no stored prices{f' for {symbol.upper()}' if symbol else ''}")
    rows = []
    for key in closes:
        pq = price_quality(closes[key], today)
        rows.append(SeriesQuality(key[0], key[1], sorted(currencies[key]), loaded[key], pq,
                                  pq.issues + (len(currencies[key]) > 1)))
    return sorted(rows, key=lambda r: (-r.issues, r.symbol, r.source or ""))


@dataclass(frozen=True)
class StoredSeries:
    table: str  # rates or macro_observations
    series: str
    observations: int
    first: date
    last: date  # an event series (a policy rate) only gets a row when it changes, so an old date can be current
    last_loaded: datetime
    sources: list[str]
    overdue_days: Tagged[int]  # 0 = current; None (with a reason) when the series isn't judged


def _not_judged(series: str) -> str | None:
    if series == DFR_SERIES:
        return "event series: a row only when the ECB changes the rate, so an old date can be current"
    if series.startswith(SPF_SERIES) and series != SPF_SERIES + "LT":
        return "a target-year forecast: it stops once that year is surveyed no more"
    return None


def data_inventory(session: Session, today: date) -> list[StoredSeries]:
    """Every stored rate and macro series: how much, through when, loaded when, from where, and whether it is overdue."""
    dates: dict[str, list[date]] = defaultdict(list)
    for model, day in ((Rate, Rate.rate_date), (MacroObservation, MacroObservation.period)):
        for series, d in session.execute(select(model.series, day).distinct()):
            dates[series].append(d)
    out = []
    for table, model, day in (("rates", Rate, Rate.rate_date), ("macro_observations", MacroObservation, MacroObservation.period)):
        q = (select(model.series, func.count(), func.min(day), func.max(day), func.max(model.loaded_at),
                    func.array_agg(distinct(model.source)))
             .group_by(model.series).order_by(model.series))
        for row in session.execute(q):
            reason = _not_judged(row[0])
            late = Tagged(None, Provenance.CALCULATED, missing_reason=reason) if reason else overdue(dates[row[0]], today)
            out.append(StoredSeries(table, *row[:5], sorted(s for s in row[5] if s), late))
    return out


def recent_imports(session: Session, limit: int = 50) -> list[ImportRun]:
    """The latest import runs, newest first: the audit log of what was loaded when, and whether it worked."""
    return list(session.scalars(select(ImportRun).order_by(ImportRun.finished_at.desc(), ImportRun.id.desc()).limit(limit)))
