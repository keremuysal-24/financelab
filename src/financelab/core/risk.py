"""Risk metrics for one return series. Pure functions.

Inputs are periodic simple returns (e.g. weekly) as fractions; results are annualised with
`periods_per_year` (52 for weekly, 12 for monthly, 252 for daily).
"""

import math
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from financelab.core.values import Provenance, Tagged


def _missing(reason: str) -> Tagged:
    return Tagged(None, Provenance.CALCULATED, missing_reason=reason)


def _sample_sd(returns: list[Decimal]) -> Decimal:
    """Sample standard deviation (n - 1 divisor, as Excel's STDEV.S): the returns are a sample of possible ones."""
    mean = sum(returns) / len(returns)
    return (sum((r - mean) ** 2 for r in returns) / (len(returns) - 1)).sqrt()


def volatility(returns: list[Decimal], periods_per_year: int) -> Tagged[Decimal]:
    """sigma_annual = sd(R) x sqrt(periods per year). Assumes returns are independent from period to period."""
    if len(returns) < 2:
        return _missing(f"only {len(returns)} returns; need at least 2 for a standard deviation")
    return Tagged(_sample_sd(returns) * Decimal(periods_per_year).sqrt(), Provenance.CALCULATED)


def sharpe(returns: list[Decimal], risk_free: Decimal, periods_per_year: int) -> Tagged[Decimal]:
    """Sharpe = mean(R - r_f per period) / sd(R) x sqrt(periods per year).

    risk_free is a yearly rate; per period it is risk_free / periods_per_year (simple, not compounded:
    at 4% a year the gap to compounding is under 0.001 points a week).
    """
    if len(returns) < 2:
        return _missing(f"only {len(returns)} returns; need at least 2 for a standard deviation")
    sd = _sample_sd(returns)
    if sd == 0:
        return _missing("returns never vary, so the Sharpe ratio is undefined")
    excess = sum(returns) / len(returns) - risk_free / periods_per_year
    return Tagged(excess / sd * Decimal(periods_per_year).sqrt(), Provenance.CALCULATED)


@dataclass(frozen=True)
class Drawdown:
    depth: Decimal  # worst fall from a running peak, as a negative fraction (-0.25 = -25%); 0 if prices never fell
    peak_date: date | None  # the peak before the worst fall (None when depth is 0)
    trough_date: date | None
    recovery_date: date | None  # first close back at or above the peak; None if not yet recovered


def max_drawdown(closes: dict[date, Decimal]) -> Tagged[Drawdown]:
    """MDD = min over t of (P_t / max(P_s, s <= t) - 1): the largest peak-to-trough fall in the closes."""
    if len(closes) < 2:
        return _missing(f"only {len(closes)} closes; need at least 2")
    dates = sorted(closes)
    peak = worst_peak = trough = dates[0]
    depth = Decimal(0)
    for d in dates:
        if closes[d] > closes[peak]:
            peak = d
        fall = closes[d] / closes[peak] - 1
        if fall < depth:
            depth, worst_peak, trough = fall, peak, d
    if depth == 0:
        return Tagged(Drawdown(depth, None, None, None), Provenance.CALCULATED)
    recovery = next((d for d in dates if d > trough and closes[d] >= closes[worst_peak]), None)
    return Tagged(Drawdown(depth, worst_peak, trough, recovery), Provenance.CALCULATED)


@dataclass(frozen=True)
class TailRisk:
    var: Decimal  # value at risk: a loss as a positive fraction (0.05 = lose 5% in one period)
    expected_shortfall: Decimal  # average loss in the tail beyond the VaR; never below the VaR
    tail_observations: int  # k: how many of the worst returns the figures rest on


def historical_tail_risk(returns: list[Decimal], confidence: Decimal) -> Tagged[TailRisk]:
    """Historical simulation, one period ahead, at `confidence` (0.95 = 95%).

    Sort the returns; the tail is the k = ceil(n x (1 - confidence)) worst. VaR = -(k-th worst return),
    ES = -(mean of the k worst). Other conventions interpolate between returns; this one never does.
    """
    if not 0 < confidence < 1:
        return _missing(f"confidence must be between 0 and 1, got {confidence}")
    if not returns:
        return _missing("no returns")
    k = math.ceil(len(returns) * (1 - confidence))
    tail = sorted(returns)[:k]
    return Tagged(TailRisk(-tail[-1], -sum(tail) / k, k), Provenance.CALCULATED)
