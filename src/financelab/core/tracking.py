"""Tracking error and information ratio: how far a holding strays from its benchmark, and whether it pays. Pure functions.

active return a_t = R_p,t - R_b,t on dates both series have
tracking error  TE = sd(a) x sqrt(periods per year)            (sample sd, n - 1)
active return   A  = mean(a) x periods per year                (arithmetic, per year)
information ratio IR = A / TE                                  (active return per unit of active risk)
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from financelab.core.risk import volatility
from financelab.core.quality import gaps
from financelab.core.values import Provenance, Tagged


@dataclass(frozen=True)
class Tracking:
    tracking_error: Decimal  # per year
    active_return: Decimal  # per year, arithmetic
    information_ratio: Tagged[Decimal]  # missing when TE is 0
    observations: int


def active_returns(holding: dict[date, Decimal], benchmark: dict[date, Decimal]) -> list[Decimal]:
    """R_p - R_b per period, from closes on the dates both series have.

    A return that spans a missing period (see quality.gaps) is dropped: it covers two periods, and
    annualising it as one would make the holding look noisier than it is.
    """
    dates = sorted(holding.keys() & benchmark.keys())
    skip = {g.after for g in gaps(dates)}
    return [
        holding[b] / holding[a] - benchmark[b] / benchmark[a]
        for a, b in zip(dates, dates[1:])
        if a not in skip
    ]


def tracking(active: list[Decimal], periods_per_year: int) -> Tagged[Tracking]:
    te = volatility(active, periods_per_year)
    if te.value is None:
        return Tagged(None, te.provenance, missing_reason=te.missing_reason)
    a = sum(active) / len(active) * periods_per_year
    ir = (Tagged(a / te.value, Provenance.CALCULATED) if te.value else
          Tagged(None, Provenance.CALCULATED, missing_reason="the holding moves exactly with its benchmark, so TE is 0"))
    return Tagged(Tracking(te.value, a, ir, len(active)), Provenance.CALCULATED)
