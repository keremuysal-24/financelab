"""Risk metrics for one stored instrument: load its weekly adjusted closes, call core, return the results."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from financelab.core.beta import simple_returns
from financelab.core.returns import STALE_DAYS, years_before
from financelab.core.risk import (
    Drawdown, TailRisk, historical_tail_risk, max_drawdown, minimum_variance_weights, portfolio_variance, sample_covariance,
    sharpe, volatility,
)
from financelab.core.values import Provenance, Tagged
from financelab.db.models import Price
from financelab.ingestion.market import ADJUSTED_SOURCE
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


def risk_metrics(session: Session, symbol: str, today: date, years: int = 5,
                 risk_free: Decimal | None = None, confidence: Decimal = Decimal("0.95")) -> RiskMetrics:
    """Volatility, Sharpe, max drawdown and one-week VaR / ES over the last `years` of weekly total returns (adjusted closes include dividends)."""
    symbol = symbol.strip().upper()
    closes = _adjusted(session, symbol)
    if not closes:
        raise LookupError(f"no stored prices for {symbol}; fetch it on the Company page first")
    end = max((d for d in closes if d <= today), default=None)
    if end is None or (today - end).days > STALE_DAYS:
        raise LookupError(f"no close for {symbol} within {STALE_DAYS} days before {today}; fetch prices again")
    window = sorted(d for d in closes if years_before(end, years) <= d <= end)
    returns = simple_returns([closes[d] for d in window])
    rf = _risk_free(session, today, risk_free, _currencies(session, [symbol])[symbol])  # a yield in the prices' own currency
    return RiskMetrics(
        symbol=symbol, start_date=window[0], end_date=end, observations=len(returns),
        volatility=volatility(returns, WEEKS_PER_YEAR),
        risk_free=rf,
        sharpe=sharpe(returns, rf.value, WEEKS_PER_YEAR) if rf.value is not None
        else Tagged(None, Provenance.CALCULATED, missing_reason=rf.missing_reason),
        max_drawdown=max_drawdown({d: closes[d] for d in window}),
        confidence=confidence,
        tail=historical_tail_risk(returns, confidence),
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


def minimum_variance(session: Session, symbols: list[str], today: date, years: int = 5) -> MinimumVariance:
    """Minimum-variance weights (short sales allowed) from weekly total returns on the weeks all symbols share."""
    symbols = list(dict.fromkeys(s.strip().upper() for s in symbols if s.strip()))
    if not 2 <= len(symbols) <= MAX_ASSETS:
        raise ValueError(f"Tickers: enter between 2 and {MAX_ASSETS} different tickers")
    currencies = _currencies(session, symbols)
    if len(set(currencies.values())) > 1:  # a EUR return and a USD return are different bets for one investor
        listed = ", ".join(f"{s} {currencies.get(s, 'no prices')}" for s in symbols)
        raise ValueError(f"Tickers: prices are in different currencies ({listed}); pick tickers in one currency")
    closes = {}
    for s in symbols:
        closes[s] = _adjusted(session, s)
        if not closes[s]:
            raise LookupError(f"no stored prices for {s}; fetch it on the Company page first")
        last = max((d for d in closes[s] if d <= today), default=None)
        if last is None or (today - last).days > STALE_DAYS:
            raise LookupError(f"no close for {s} within {STALE_DAYS} days before {today}; fetch prices again")
    # only weeks every asset has a close, so each return covers the same period for all of them
    common = set.intersection(*(set(c) for c in closes.values()))
    end = max((d for d in common if d <= today), default=None)
    window = sorted(d for d in common if end and years_before(end, years) <= d <= end)
    if len(window) < 2:
        raise LookupError("the tickers share fewer than 2 weekly closes; fetch prices again")
    series = [simple_returns([closes[s][d] for d in window]) for s in symbols]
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
    )
