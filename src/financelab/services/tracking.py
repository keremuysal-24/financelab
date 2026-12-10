"""Tracking error of one stored instrument against a benchmark index, from weekly adjusted closes."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from financelab.core.beta import BetaResult, regression_beta
from financelab.core.returns import years_before
from financelab.core.fx import usd_to_eur
from financelab.core.tracking import Tracking, active_returns, tracking
from financelab.core.values import CurrencyMismatchError, Tagged
from financelab.ingestion.market import MARKET_INDEXES
from financelab.services.company_valuation import _adjusted
from financelab.providers import ecb
from financelab.services.risk import WEEK_DAYS, WEEKS_PER_YEAR, _currencies, _usd_per_eur, conversion_note


@dataclass(frozen=True)
class TrackingReport:
    symbol: str
    benchmark: str
    currency: str
    start_date: date
    end_date: date
    tracking: Tagged[Tracking]
    beta: Tagged[BetaResult]
    conversion: str | None = None  # how dollar closes were turned into euros, when the two currencies differ


def tracking_report(session: Session, symbol: str, today: date, benchmark: str | None = None, years: int = 5,
                    *, fx=ecb.series_csv) -> TrackingReport:
    """Benchmark defaults to the stored index for the symbol's currency (S&P 500 for USD, AEX for EUR).

    A dollar holding against a euro benchmark (or the reverse) is compared in euros: dollar closes are converted at
    the ECB rate of their week. Other currency pairs are refused.
    """
    symbol = symbol.strip().upper()
    ccy = _currencies(session, [symbol]).get(symbol)
    if ccy is None:
        raise LookupError(f"no stored weekly prices for {symbol}; fetch it on the Company page first")
    benchmark = (benchmark or "").strip().upper() or MARKET_INDEXES.get(ccy)
    if benchmark is None:
        raise LookupError(f"no default benchmark for {ccy}; type one")
    bench_ccy = _currencies(session, [benchmark]).get(benchmark)
    if bench_ccy is None:
        raise LookupError(f"no stored weekly prices for {benchmark}")
    if bench_ccy != ccy and {ccy, bench_ccy} != {"USD", "EUR"}:
        raise CurrencyMismatchError(f"{symbol} is in {ccy} and {benchmark} in {bench_ccy}: only EUR and USD can be converted")
    since = years_before(today, years)
    held = {d: c for d, c in _adjusted(session, symbol, since).items() if d <= today}
    bench = {d: c for d, c in _adjusted(session, benchmark, since).items() if d <= today}
    conversion = None
    if bench_ccy != ccy:
        usd_per_eur, status = _usd_per_eur(session, today, fx)
        if ccy == "USD":
            held = usd_to_eur(held, usd_per_eur, WEEK_DAYS)
        else:
            bench = usd_to_eur(bench, usd_per_eur, WEEK_DAYS)
        ccy, conversion = "EUR", conversion_note(status)
    common = sorted(held.keys() & bench.keys())
    if len(common) < 2:
        raise LookupError(f"{symbol} and {benchmark} share fewer than two weekly closes in the last {years} years")
    return TrackingReport(symbol, benchmark, ccy, common[0], common[-1],
                          tracking(active_returns(held, bench), WEEKS_PER_YEAR), regression_beta(held, bench), conversion)
