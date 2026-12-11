"""Hedged vs unhedged returns of a US-dollar share for a euro investor: refresh the data, line up the months, call core."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from financelab.core.factors import monthly_returns
from financelab.core.hedging import HedgeComparison, compare
from financelab.core.values import Tagged
from financelab.db.models import Price, Rate
from financelab.ingestion import ecb as ecb_data
from financelab.ingestion import factors as data
from financelab.ingestion.audit import attempt
from financelab.providers import ecb, french, yahoo

WINDOW_MONTHS = 60
EUR_RATE_NOTE = ("Euro one-month rate: the ECB deposit facility rate in force on the month's first day, / 12. "
                 "A proxy (ASSUMPTION): euro money-market rates (€STR) trade a little below it.")


@dataclass(frozen=True)
class HedgeReport:
    symbol: str
    comparison: Tagged[HedgeComparison]
    sources: list[str]
    notes: list[str]
    warnings: list[str]  # data that could not be refreshed


def _series(session: Session, series: str, source: str) -> dict[date, Decimal]:
    return dict(session.execute(select(Rate.rate_date, Rate.value).where(Rate.series == series, Rate.source == source)).all())


def _in_force(changes: dict[date, Decimal], months: list[date]) -> dict[date, Decimal]:
    """For each month, the rate set by the last change on or before its first day."""
    out, ordered = {}, sorted(changes.items())
    for m in months:
        before = [v for d, v in ordered if d <= m]
        if before:
            out[m] = before[-1]
    return out


def hedge_report(session: Session, symbol: str, today: date, *, prices: Callable = yahoo.monthly_adjusted,
                 factors: Callable = french.factors_csv, fx: Callable = ecb.series_csv) -> HedgeReport:
    symbol = symbol.strip().upper()
    warnings = []

    def refresh(what: str, load: Callable[[], object]) -> str:
        status = attempt(session, f"{what} ({symbol})" if what == "Prices" else what, load)
        if status != "ok":
            warnings.append(f"{what} not refreshed, using stored data: {status}")
        return status

    status = refresh("Prices", lambda: data.load_monthly(session, symbol, prices))
    rows = session.execute(select(Price.price_date, Price.close, Price.currency)
                           .where(Price.symbol == symbol, Price.source == data.MONTHLY_SOURCE)).all()
    if not rows:
        raise LookupError(f"no monthly prices for {symbol}: {status}")
    if rows[0].currency != "USD":
        raise ValueError(f"{symbol} trades in {rows[0].currency}: this view is for US-dollar assets held by a euro investor")
    refresh("US one-month T-bill rate", lambda: data.load_factors(session, "US", factors))
    refresh("EUR/USD", lambda: data.load_fx(session, today, fx))
    refresh("ECB deposit rate", lambda: ecb_data.ingest_policy_rate(session, fetch=fx))

    local = monthly_returns({r.price_date: r.close for r in rows})
    this_month = today.replace(day=1)  # still running, so not a full month
    months = sorted(m for m in local if m < this_month)[-WINDOW_MONTHS:]
    i_usd = _series(session, data.factor_series("US", "RF"), data.factor_source("US"))
    dfr = _in_force(_series(session, ecb_data.DFR_SERIES, ecb_data.DFR_SOURCE), months)
    comparison = compare({m: local[m] for m in months}, _series(session, data.FX_SERIES, data.FX_SOURCE),
                         {m: v / 12 for m, v in dfr.items()}, i_usd)
    sources = [data.MONTHLY_SOURCE, data.FX_SOURCE, f"US one-month T-bill: {data.factor_source('US')}", ecb_data.DFR_SOURCE]
    return HedgeReport(symbol, comparison, sources, [EUR_RATE_NOTE], warnings)
