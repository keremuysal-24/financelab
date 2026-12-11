"""Fama-French 3-factor regression for one ticker: refresh the data, line up the months, call core."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from financelab.core.factors import Regression, monthly_returns, regress
from financelab.core.values import Provenance, Tagged
from financelab.db.models import Price, Rate
from financelab.ingestion import factors as data
from financelab.ingestion.audit import attempt
from financelab.providers import ecb, french, yahoo

WINDOW_MONTHS = 60
MIN_MONTHS = 36
REGIONS = {"USD": "US", "EUR": "Europe"}  # by the currency the shares trade in


@dataclass(frozen=True)
class FactorResult:
    symbol: str
    currency: str
    region: str  # which factor set was used
    start_month: date | None
    end_month: date | None
    regression: Tagged[Regression]  # coefficients: alpha (per month), market, size, value
    sources: list[str]
    warnings: list[str]  # data that could not be refreshed


def _rates(session: Session, series: str, source: str) -> dict[date, Decimal]:
    return dict(session.execute(select(Rate.rate_date, Rate.value)
                                .where(Rate.series == series, Rate.source == source)).all())


def factor_regression(session: Session, symbol: str, today: date, *, prices: Callable = yahoo.monthly_adjusted,
                      factors: Callable = french.factors_csv, fx: Callable = ecb.series_csv) -> FactorResult:
    """Monthly excess returns on market, size and value factors over the last 60 months with data.

    Factors and the risk-free rate are in US dollars, so euro returns are converted to dollars first.
    """
    symbol = symbol.strip().upper()
    warnings = []

    def refresh(what: str, load: Callable[[], None]) -> str:
        status = attempt(session, f"{what} ({symbol})" if what == "Prices" else what, load)
        if status != "ok":
            warnings.append(f"{what} not refreshed, using stored data: {status}")
        return status

    status = refresh("Prices", lambda: data.load_monthly(session, symbol, prices))
    rows = session.execute(select(Price.price_date, Price.close, Price.currency)
                           .where(Price.symbol == symbol, Price.source == data.MONTHLY_SOURCE)).all()
    if not rows:
        raise LookupError(f"no monthly prices for {symbol}: {status}")
    currency = rows[0].currency
    region = REGIONS[currency]
    refresh(f"{region} factors", lambda: data.load_factors(session, region, factors))
    source = data.factor_source(region)
    f = {name: _rates(session, data.factor_series(region, name), source) for name in data.FACTORS}
    sources = [data.MONTHLY_SOURCE, source]
    usd_per_unit = None
    if currency == "EUR":
        refresh("EUR/USD", lambda: data.load_fx(session, today, fx))
        usd_per_unit = _rates(session, data.FX_SERIES, data.FX_SOURCE)
        sources.append(data.FX_SOURCE)

    returns = monthly_returns({r.price_date: r.close for r in rows}, usd_per_unit)
    this_month = today.replace(day=1)  # still running, so its return is not a full month
    months = sorted(m for m in returns if m < this_month and all(m in series for series in f.values()))[-WINDOW_MONTHS:]
    if len(months) < MIN_MONTHS:
        regression = Tagged(None, Provenance.CALCULATED,
                            missing_reason=f"only {len(months)} months with prices and factors; need at least {MIN_MONTHS}")
    else:
        regression = regress([returns[m] - f["RF"][m] for m in months],
                             [[f[name][m] for m in months] for name in ("MKTRF", "SMB", "HML")])
    return FactorResult(symbol, currency, region, months[0] if months else None, months[-1] if months else None,
                        regression, sources, warnings)
