"""Risk metrics for one stored instrument: load its weekly adjusted closes, call core, return the results."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from financelab.core.beta import simple_returns
from financelab.core.fx import usd_to_eur
from financelab.core.returns import STALE_DAYS, years_before
from financelab.core.risk import (
    Drawdown, TailRisk, historical_tail_risk, max_drawdown, minimum_variance_weights, portfolio_variance, sample_covariance,
    correlation, efficient_frontier, month_end_closes, rolling, sharpe, volatility,
)
from financelab.core.factors import monthly_returns
from financelab.core.values import Provenance, Tagged
from financelab.db.models import Price, Rate
from financelab.ingestion import ecb as ecb_data
from financelab.ingestion.audit import attempt
from financelab.ingestion.market import ADJUSTED_SOURCE
from financelab.providers import ecb
from financelab.services.company_valuation import _adjusted, _risk_free

WEEKS_PER_YEAR = 52  # the stored adjusted closes are weekly bars


def _currencies(session: Session, symbols: list[str]) -> dict[str, str]:
    """The currency each symbol's adjusted closes are stored in (symbols with no closes are left out)."""
    return dict(session.execute(select(Price.symbol, Price.currency).distinct()
                                .where(Price.symbol.in_(symbols), Price.source == ADJUSTED_SOURCE)).all())


@dataclass(frozen=True)
class RiskMetrics:
    symbol: str
    start_date: date  # first and last close used
    end_date: date
    observations: int  # weekly returns in the window
    volatility: Tagged[Decimal]
    risk_free: Tagged[Decimal]
    sharpe: Tagged[Decimal]
    max_drawdown: Tagged[Drawdown]  # on weekly closes, so intra-week lows are missed
    confidence: Decimal
    tail: Tagged[TailRisk]  # one-week historical VaR and expected shortfall
    currency: str = "USD"  # the currency the returns are measured in
    conversion: str | None = None  # how dollar closes were turned into euros, when asked


def _risk_window(session: Session, symbol: str, today: date, years: int, in_eur: bool, fx):
    """(symbol, closes, the window's dates, last date, currency, conversion note) for one ticker's risk figures."""
    symbol = symbol.strip().upper()
    closes = _adjusted(session, symbol)
    if not closes:
        raise LookupError(f"no stored prices for {symbol}; fetch it on the Company page first")
    currency = _currencies(session, [symbol])[symbol]
    conversion = None
    if in_eur and currency != "EUR":
        if currency != "USD":
            raise ValueError(f"{symbol} trades in {currency}; only dollar prices can be converted to euros")
        usd_per_eur, status = _usd_per_eur(session, today, fx)
        closes, currency = usd_to_eur(closes, usd_per_eur, WEEK_DAYS), "EUR"
        conversion = conversion_note(status)
    end = max((d for d in closes if d <= today), default=None)
    if end is None or (today - end).days > STALE_DAYS:
        raise LookupError(f"no close for {symbol} within {STALE_DAYS} days before {today}; fetch prices again")
    window = sorted(d for d in closes if years_before(end, years) <= d <= end)
    return symbol, closes, window, end, currency, conversion


def risk_metrics(session: Session, symbol: str, today: date, years: int = 5,
                 risk_free: Decimal | None = None, confidence: Decimal = Decimal("0.95"),
                 in_eur: bool = False, *, fx=ecb.series_csv) -> RiskMetrics:
    """Volatility, Sharpe, max drawdown and one-week VaR / ES over the last `years` of weekly total returns (adjusted closes include dividends).

    in_eur: measure a dollar share as a euro investor holds it, each weekly close converted at the ECB rate of its week.
    """
    symbol, closes, window, end, currency, conversion = _risk_window(session, symbol, today, years, in_eur, fx)
    returns = simple_returns([closes[d] for d in window])
    rf = _risk_free(session, today, risk_free, currency)  # a yield in the currency the returns are measured in
    return RiskMetrics(
        symbol=symbol, start_date=window[0], end_date=end, observations=len(returns),
        volatility=volatility(returns, WEEKS_PER_YEAR),
        risk_free=rf,
        sharpe=sharpe(returns, rf.value, WEEKS_PER_YEAR) if rf.value is not None
        else Tagged(None, Provenance.CALCULATED, missing_reason=rf.missing_reason),
        max_drawdown=max_drawdown({d: closes[d] for d in window}),
        confidence=confidence,
        tail=historical_tail_risk(returns, confidence),
        currency=currency, conversion=conversion,
    )


MAX_ASSETS = 10


@dataclass(frozen=True)
class AssetWeight:
    symbol: str
    weight: Tagged[Decimal]  # share of the portfolio; negative = short
    volatility: Tagged[Decimal]  # the asset alone, per year, over the same weeks


@dataclass(frozen=True)
class MinimumVariance:
    start_date: date  # first and last common close used
    end_date: date
    observations: int  # weekly returns every asset has
    assets: list[AssetWeight]
    portfolio_volatility: Tagged[Decimal]  # per year, at the minimum-variance weights
    currency: str = "EUR"  # the currency every return is measured in
    conversion: str | None = None  # how USD closes were turned into euros, when they were


WEEK_DAYS = 5  # a weekly bar is dated Monday and closes on the week's last trading day


def conversion_note(status: str) -> str:
    return ("Dollar closes converted to euros at the ECB euro reference rate of the same week "
            f"(close / USD per EUR). {ecb_data.FX_DAILY_SOURCE}."
            + ("" if status == "ok" else f" Rates not refreshed, stored ones used: {status}."))


def _usd_per_eur(session: Session, today: date, fx) -> tuple[dict[date, Decimal], str]:
    status = attempt(session, "ECB EUR/USD reference rate", lambda: ecb_data.ingest_eurusd_daily(session, today, fetch=fx))
    rates = dict(session.execute(select(Rate.rate_date, Rate.value).where(
        Rate.series == ecb_data.FX_DAILY_SERIES, Rate.source == ecb_data.FX_DAILY_SOURCE)).all())
    if not rates:
        raise LookupError(f"no stored EUR/USD rates to convert dollar prices: {status}")
    return rates, status


def _closes(session: Session, symbols: list[str], today: date, fx) -> tuple[dict[str, dict[date, Decimal]], str, str | None]:
    """Weekly adjusted closes per symbol, all in one currency: a EUR and USD mix is put in euros at the ECB rate.

    Returns (closes, their currency, a note on the conversion or None). Raises ValueError or LookupError.
    """
    currencies = _currencies(session, symbols)
    mixed = len(set(currencies.values())) > 1
    if mixed and set(currencies.values()) != {"USD", "EUR"}:  # only the EUR/USD rate is stored
        listed = ", ".join(f"{s} {currencies.get(s, 'no prices')}" for s in symbols)
        raise ValueError(f"Tickers: prices are in different currencies ({listed}); only a EUR and USD mix can be converted")
    closes = {}
    for s in symbols:
        closes[s] = _adjusted(session, s)
        if not closes[s]:
            raise LookupError(f"no stored prices for {s}; fetch it on the Company page first")
        last = max((d for d in closes[s] if d <= today), default=None)
        if last is None or (today - last).days > STALE_DAYS:
            raise LookupError(f"no close for {s} within {STALE_DAYS} days before {today}; fetch prices again")
    conversion = None
    if mixed:
        usd_per_eur, status = _usd_per_eur(session, today, fx)
        for s in symbols:
            if currencies[s] == "USD":
                closes[s] = usd_to_eur(closes[s], usd_per_eur, WEEK_DAYS)
        conversion = conversion_note(status)
    return closes, "EUR" if mixed else next(iter(currencies.values())), conversion


def _shared_weeks(session: Session, symbols: list[str], today: date, years: int, fx):
    """(symbols, weekly returns per symbol, the shared week dates, last date, currency, conversion note).

    Only weeks every asset has a close, so each return covers the same period for all of them.
    """
    symbols = list(dict.fromkeys(s.strip().upper() for s in symbols if s.strip()))
    if not 2 <= len(symbols) <= MAX_ASSETS:
        raise ValueError(f"Tickers: enter between 2 and {MAX_ASSETS} different tickers")
    closes, currency, conversion = _closes(session, symbols, today, fx)
    # only weeks every asset has a close, so each return covers the same period for all of them
    common = set.intersection(*(set(c) for c in closes.values()))
    end = max((d for d in common if d <= today), default=None)
    window = sorted(d for d in common if end and years_before(end, years) <= d <= end)
    if len(window) < 2:
        raise LookupError("the tickers share fewer than 2 weekly closes; fetch prices again")
    series = [simple_returns([closes[s][d] for d in window]) for s in symbols]
    return symbols, series, window, end, currency, conversion


def minimum_variance(session: Session, symbols: list[str], today: date, years: int = 5, *, fx=ecb.series_csv) -> MinimumVariance:
    """Minimum-variance weights (short sales allowed) from weekly total returns on the weeks all symbols share.

    A mix of euro and dollar tickers is measured in euros, the investor's base currency: each dollar close is
    converted at the ECB reference rate of its own week. Any other mix is refused.
    """
    symbols, series, window, end, currency, conversion = _shared_weeks(session, symbols, today, years, fx)
    cov = sample_covariance(series).value
    weights = minimum_variance_weights(cov)
    vol = lambda var: Tagged((var * WEEKS_PER_YEAR).sqrt(), Provenance.CALCULATED)
    return MinimumVariance(
        start_date=window[0], end_date=end, observations=len(window) - 1,
        assets=[AssetWeight(s, Tagged(weights.value[i], Provenance.CALCULATED) if weights.value
                            else Tagged(None, Provenance.CALCULATED, missing_reason=weights.missing_reason), vol(cov[i][i]))
                for i, s in enumerate(symbols)],
        portfolio_volatility=vol(portfolio_variance(weights.value, cov)) if weights.value
        else Tagged(None, Provenance.CALCULATED, missing_reason=weights.missing_reason),
        currency=currency,
        conversion=conversion,
    )


ROLLING_MONTHS = 36


@dataclass(frozen=True)
class VolPoint:
    month: date  # the window's last month (first day of that month)
    volatility: Decimal  # annualised


@dataclass(frozen=True)
class CorrPoint:
    month: date
    correlation: Decimal


@dataclass(frozen=True)
class RollingRisk:
    symbols: list[str]
    currency: str
    conversion: str | None
    window_months: int
    volatility: dict[str, list[VolPoint]]  # per symbol
    correlation: list[CorrPoint]  # between the two symbols, on the months both have


def rolling_risk(session: Session, symbols: list[str], today: date, window: int = ROLLING_MONTHS, *, fx=ecb.series_csv) -> RollingRisk:
    """Rolling `window`-month volatility of each asset and their rolling correlation, from month-end adjusted closes."""
    symbols = list(dict.fromkeys(s.strip().upper() for s in symbols if s.strip()))
    if len(symbols) != 2:
        raise ValueError("Tickers: enter exactly two different tickers")
    closes, currency, conversion = _closes(session, symbols, today, fx)
    this_month = today.replace(day=1)  # still running: no full month's return yet
    returns = {s: {m: r for m, r in monthly_returns(month_end_closes(closes[s])).items() if m < this_month} for s in symbols}
    a, b = symbols
    both = set(returns[a]) & set(returns[b])
    # roll over the months both have; each window's returns are looked up per asset
    months = {m: m for m in both}
    corr = rolling(months, window, lambda ms: correlation([returns[a][m] for m in ms], [returns[b][m] for m in ms]))
    vols = {s: rolling(returns[s], window, lambda w: volatility(w, 12)) for s in symbols}
    if not corr and not any(vols.values()):
        raise LookupError(f"fewer than {window} consecutive months of prices stored; fetch prices again")
    return RollingRisk(symbols, currency, conversion, window,
                       {s: [VolPoint(m, v) for m, v in vols[s]] for s in symbols},
                       [CorrPoint(m, v) for m, v in corr])


FRONTIER_POINTS = 12


@dataclass(frozen=True)
class AssetStats:
    symbol: str
    mean_return: Tagged[Decimal]  # weekly mean x 52
    volatility: Tagged[Decimal]


@dataclass(frozen=True)
class Frontier:
    start_date: date
    end_date: date
    observations: int
    currency: str
    conversion: str | None
    symbols: list[str]
    assets: list[AssetStats]
    points: Tagged[list["FrontierRow"]]  # first point = the minimum-variance portfolio


@dataclass(frozen=True)
class FrontierRow:
    target_return: Decimal
    volatility: Decimal
    weights: list[Tagged[Decimal]]  # in the order of Frontier.symbols
    has_short: bool


def frontier(session: Session, symbols: list[str], today: date, years: int = 5, points: int = FRONTIER_POINTS,
             *, fx=ecb.series_csv) -> Frontier:
    """Efficient frontier (short sales allowed) from the minimum-variance return up to the highest asset mean, annualised."""
    symbols, series, window, end, currency, conversion = _shared_weeks(session, symbols, today, years, fx)
    cov = [[x * WEEKS_PER_YEAR for x in row] for row in sample_covariance(series).value]
    mu = [sum(r) / len(r) * WEEKS_PER_YEAR for r in series]
    calc = lambda x: Tagged(x, Provenance.CALCULATED)  # noqa: E731
    assets = [AssetStats(s, calc(mu[i]), calc(cov[i][i].sqrt())) for i, s in enumerate(symbols)]
    mv = minimum_variance_weights(cov)
    if mv.value is None:
        pts = Tagged(None, Provenance.CALCULATED, missing_reason=mv.missing_reason)
    else:
        lo = sum(w * m for w, m in zip(mv.value, mu))
        hi = max(mu)
        targets = [lo + (hi - lo) * k / (points - 1) for k in range(points)] if hi > lo else [lo]
        pts = efficient_frontier(mu, cov, targets)
        if pts.value is not None:
            pts = Tagged([FrontierRow(p.target_return, p.volatility, [calc(w) for w in p.weights], p.has_short) for p in pts.value],
                         Provenance.CALCULATED)
    return Frontier(window[0], end, len(window) - 1, currency, conversion, symbols, assets, pts)


def risk_export(session: Session, symbol: str, today: date, years: int = 5, risk_free: Decimal | None = None,
                confidence: Decimal = Decimal("0.95"), in_eur: bool = False, *, fx=ecb.series_csv):
    """(the risk figures, the weekly closes they come from, in date order) for the Excel export."""
    m = risk_metrics(session, symbol, today, years, risk_free, confidence, in_eur, fx=fx)
    _, closes, window, *_ = _risk_window(session, symbol, today, years, in_eur, fx)
    return m, [(d, closes[d]) for d in window]
