"""Risk metrics for one stored instrument: load its weekly adjusted closes, call core, return the results."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from financelab.core.beta import simple_returns
from financelab.core.returns import STALE_DAYS, years_before
from financelab.core.risk import Drawdown, TailRisk, historical_tail_risk, max_drawdown, sharpe, volatility
from financelab.core.values import Provenance, Tagged
from financelab.core.company import USD
from financelab.services.company_valuation import _adjusted, _risk_free

WEEKS_PER_YEAR = 52  # the stored adjusted closes are weekly bars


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
    rf = _risk_free(session, today, risk_free, USD)  # prices are stored only after a USD check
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
