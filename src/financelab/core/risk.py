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


# --- Several assets: covariance and the minimum-variance portfolio ---

Matrix = list[list[Decimal]]
_SINGULAR = Decimal("1e-20")  # shortcut: fixed pivot tolerance; scale it to the matrix if near-collinear data needs it


def sample_covariance(series: list[list[Decimal]]) -> Tagged[Matrix]:
    """Sigma_ij = sum_t (R_i,t - mean_i)(R_j,t - mean_j) / (n - 1). One list of returns per asset, same periods in the same order."""
    n = len(series[0]) if series else 0
    if any(len(s) != n for s in series):
        return _missing("every asset needs the same number of returns over the same periods")
    if n < 2:
        return _missing(f"only {n} returns per asset; need at least 2 for a covariance")
    dev = [[r - sum(s) / n for r in s] for s in series]
    return Tagged([[sum(a * b for a, b in zip(di, dj)) / (n - 1) for dj in dev] for di in dev], Provenance.CALCULATED)


def portfolio_variance(weights: list[Decimal], cov: Matrix) -> Decimal:
    """sigma_p^2 = w' Sigma w = sum_i sum_j w_i w_j Sigma_ij."""
    return sum(wi * wj * cov[i][j] for i, wi in enumerate(weights) for j, wj in enumerate(weights))


def solve(matrix: Matrix, rhs: Matrix) -> Matrix | None:
    """X in matrix X = rhs, by Gauss-Jordan elimination with partial pivoting. None if the matrix is singular."""
    k = len(matrix)
    a = [row[:] + extra[:] for row, extra in zip(matrix, rhs)]  # augmented [matrix | rhs]
    for c in range(k):
        p = max(range(c, k), key=lambda r: abs(a[r][c]))
        if abs(a[p][c]) < _SINGULAR:
            return None
        a[c], a[p] = a[p], a[c]
        a[c] = [v / a[c][c] for v in a[c]]
        for r in range(k):
            if r != c:
                a[r] = [v - a[r][c] * pv for v, pv in zip(a[r], a[c])]
    return [row[k:] for row in a]


def minimum_variance_weights(cov: Matrix) -> Tagged[list[Decimal]]:
    """w = Sigma^-1 1 / (1' Sigma^-1 1): the fully invested mix with the lowest variance. Short sales allowed (weights can be < 0).

    Solves Sigma x = 1 by Gauss-Jordan elimination with partial pivoting, then scales x to sum to 1.
    """
    solved = solve(cov, [[Decimal(1)] for _ in cov])
    if solved is None:
        return _missing("covariance matrix is singular (an asset is a mix of the others), so the weights are not unique")
    x = [row[0] for row in solved]
    total = sum(x)
    if total <= 0:  # 1' Sigma^-1 1 > 0 for any valid covariance matrix; otherwise the input is not one
        return _missing("covariance matrix is not positive definite")
    return Tagged([xi / total for xi in x], Provenance.CALCULATED)


@dataclass(frozen=True)
class FrontierPoint:
    target_return: Decimal  # same period as mu (annual if mu and cov are annual)
    volatility: Decimal
    weights: list[Decimal]
    has_short: bool  # any weight below zero


def efficient_frontier(mu: list[Decimal], cov: Matrix, targets: list[Decimal]) -> Tagged[list[FrontierPoint]]:
    """Merton's closed form, short sales allowed (Guide 8.5b): w(m) = Sigma^-1 (lam 1 + gam mu), sigma^2 = (A m^2 - 2Bm + C) / D."""
    solved = solve(cov, [[Decimal(1), m] for m in mu])
    if solved is None:
        return _missing("covariance matrix is singular (an asset is a mix of the others), so the frontier is not unique")
    inv1, invmu = [r[0] for r in solved], [r[1] for r in solved]
    a, b, c = sum(inv1), sum(invmu), sum(m * x for m, x in zip(mu, invmu))
    d = a * c - b * b
    if a <= 0 or d <= 0:
        return _missing("all assets have the same mean return (or the covariance is not positive definite), so there is no frontier to trace")
    points = []
    for m in targets:
        lam, gam = (c - m * b) / d, (m * a - b) / d
        w = [lam * x + gam * y for x, y in zip(inv1, invmu)]
        points.append(FrontierPoint(m, ((a * m * m - 2 * b * m + c) / d).sqrt(), w, any(x < 0 for x in w)))
    return Tagged(points, Provenance.CALCULATED)


# --- rolling risk ---

def month_end_closes(closes: dict[date, Decimal]) -> dict[date, Decimal]:
    """The last close of each month, keyed by the month's first day (the form core.factors.monthly_returns takes)."""
    out: dict[date, tuple[date, Decimal]] = {}
    for d, c in closes.items():
        m = d.replace(day=1)
        if m not in out or d > out[m][0]:
            out[m] = (d, c)
    return {m: c for m, (_, c) in out.items()}


def correlation(a: list[Decimal], b: list[Decimal]) -> Tagged[Decimal]:
    """Pearson correlation of two equally long return series, -1 to +1."""
    if len(a) != len(b) or len(a) < 2:
        return _missing("needs two series of the same length, at least 2 returns each")
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    sxy = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    sxx, syy = sum((x - ma) ** 2 for x in a), sum((y - mb) ** 2 for y in b)
    if sxx == 0 or syy == 0:
        return _missing("one series doesn't move, so correlation is undefined")
    return Tagged(sxy / (sxx * syy).sqrt(), Provenance.CALCULATED)


def rolling(returns: dict[date, Decimal], window: int, measure) -> list[tuple[date, Decimal]]:
    """measure(last `window` returns) at each month that has a full window of consecutive months behind it."""
    months = sorted(returns)
    out = []
    for i in range(window - 1, len(months)):
        span = months[i - window + 1:i + 1]
        if (span[-1].year - span[0].year) * 12 + span[-1].month - span[0].month != window - 1:
            continue  # a gap inside the window: its returns wouldn't be consecutive months
        t = measure([returns[m] for m in span])
        if t.value is not None:
            out.append((months[i], t.value))
    return out
