"""Beta by least-squares regression of stock returns on market returns. Pure functions.

beta = Cov(R_s, R_m) / Var(R_m);  R^2 = Cov^2 / (Var(R_s) x Var(R_m)).
Population moments are used: the n vs n-1 divisor cancels in both ratios.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from financelab.core.values import Provenance, Tagged


@dataclass(frozen=True)
class BetaResult:
    beta: Decimal
    r_squared: Decimal  # share of the stock's return variation the market explains
    observations: int  # number of return pairs used


def simple_returns(closes: list[Decimal]) -> list[Decimal]:
    """R_t = P_t / P_(t-1) - 1."""
    return [now / before - 1 for before, now in zip(closes, closes[1:])]


def _missing(reason: str) -> Tagged:
    return Tagged(None, Provenance.CALCULATED, missing_reason=reason)


def regression_beta(stock: dict[date, Decimal], market: dict[date, Decimal], min_obs: int = 52) -> Tagged[BetaResult]:
    """Beta of stock against market, using only dates both series have (min_obs 52 = one year of weeks)."""
    dates = sorted(stock.keys() & market.keys())
    rs = simple_returns([stock[d] for d in dates])
    rm = simple_returns([market[d] for d in dates])
    n = len(rs)
    if n < min_obs:
        return _missing(f"only {n} matching returns; need at least {min_obs}")
    mean_s, mean_m = sum(rs) / n, sum(rm) / n
    cov = sum((s - mean_s) * (m - mean_m) for s, m in zip(rs, rm)) / n
    var_m = sum((m - mean_m) ** 2 for m in rm) / n
    var_s = sum((s - mean_s) ** 2 for s in rs) / n
    if var_m == 0:
        return _missing("market returns never vary, so beta is undefined")
    if var_s == 0:
        return _missing("stock returns never vary, so R² is undefined")
    return Tagged(BetaResult(cov / var_m, cov * cov / (var_s * var_m), n), Provenance.CALCULATED)


def blume(beta: Decimal) -> Decimal:
    """Blume (1971) adjustment: measured betas drift toward 1 over time."""
    return Decimal("0.67") * beta + Decimal("0.33")
