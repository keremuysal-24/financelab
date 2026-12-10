"""Factor regression: how much of a return is explained by known risk factors. Pure functions.

R - Rf = alpha + b1*F1 + ... + bk*Fk + e, fitted by ordinary least squares: b = (X'X)^-1 X'y.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from financelab.core.risk import solve
from financelab.core.values import Provenance, Tagged


@dataclass(frozen=True)
class Regression:
    coefficients: list[Decimal]  # alpha first, then one beta per factor, in the order given
    t_stats: list[Decimal | None]  # coefficient / its standard error; None when the fit is exact
    r_squared: Decimal  # share of the return's variation the factors explain
    observations: int


def monthly_returns(closes: dict[date, Decimal], usd_per_unit: dict[date, Decimal] | None = None) -> dict[date, Decimal]:
    """Return per month from month-end closes keyed by the month's first day.

    With usd_per_unit (month-end rates), the return a dollar investor got: (1 + r) x X_end / X_start - 1.
    A month whose previous month is missing a price or a rate gets no return.
    """
    out = {}
    for month, close in sorted(closes.items()):
        before = (month - timedelta(days=1)).replace(day=1)
        if before not in closes:
            continue
        growth = close / closes[before]
        if usd_per_unit is not None:
            if month not in usd_per_unit or before not in usd_per_unit:
                continue
            growth *= usd_per_unit[month] / usd_per_unit[before]
        out[month] = growth - 1
    return out


def _missing(reason: str) -> Tagged:
    return Tagged(None, Provenance.CALCULATED, missing_reason=reason)


def regress(y: list[Decimal], factors: list[list[Decimal]]) -> Tagged[Regression]:
    """OLS of y on the factors plus a constant. `factors` holds one series per factor, each as long as y."""
    n, k = len(y), len(factors) + 1
    if n <= k:
        return _missing(f"only {n} observations; need more than {k}")
    x = [[Decimal(1), *row] for row in zip(*factors)]
    xtx = [[sum(r[i] * r[j] for r in x) for j in range(k)] for i in range(k)]
    inverse = solve(xtx, [[Decimal(int(i == j)) for j in range(k)] for i in range(k)])
    if inverse is None:
        return _missing("the factors move in lockstep, so their separate effects cannot be told apart")
    xty = [sum(r[i] * v for r, v in zip(x, y)) for i in range(k)]
    b = [sum(inverse[i][j] * xty[j] for j in range(k)) for i in range(k)]
    mean = sum(y) / n
    sst = sum((v - mean) ** 2 for v in y)
    if sst == 0:
        return _missing("returns never vary, so there is nothing to explain")
    ssr = sum((v - sum(bi * ri for bi, ri in zip(b, r))) ** 2 for r, v in zip(x, y))
    # below this the leftover is Decimal rounding, not noise, and a t-stat would be astronomically large and meaningless
    if ssr <= sst * Decimal("1e-20"):
        ssr = Decimal(0)
    variance = ssr / (n - k)
    t = [b[i] / (variance * inverse[i][i]).sqrt() if variance else None for i in range(k)]
    return Tagged(Regression(b, t, 1 - ssr / sst, n), Provenance.CALCULATED)
