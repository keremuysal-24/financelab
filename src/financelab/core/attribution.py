"""Brinson (Hood-Beebower) performance attribution for one period. Pure functions; Guide 8.9b.

Weights and returns are fractions (0.6 = 60%). Per sector:
allocation = (wP - wB) x RB, selection = wB x (RP - RB), interaction = (wP - wB) x (RP - RB);
summed over sectors they equal the active return RP - RB.
"""

from dataclasses import dataclass
from decimal import Decimal

from financelab.core.values import Provenance, Tagged

WEIGHT_TOLERANCE = Decimal("0.0001")  # a hundredth of a percentage point of rounding in typed weights


@dataclass(frozen=True)
class SectorInput:
    sector: str
    portfolio_weight: Decimal
    portfolio_return: Decimal
    benchmark_weight: Decimal
    benchmark_return: Decimal


@dataclass(frozen=True)
class SectorEffect:
    sector: str
    allocation: Decimal
    selection: Decimal
    interaction: Decimal
    effect: Decimal  # allocation + selection + interaction


@dataclass(frozen=True)
class Attribution:
    sectors: list[SectorEffect]
    allocation: Decimal
    selection: Decimal
    interaction: Decimal
    portfolio_return: Decimal
    benchmark_return: Decimal
    active_return: Decimal
    reconciles: bool  # allocation + selection + interaction == active return


def brinson(rows: list[SectorInput]) -> Tagged[Attribution]:
    if not rows:
        return Tagged(None, Provenance.CALCULATED, missing_reason="enter at least one sector")
    for name, total in (("Portfolio", sum(r.portfolio_weight for r in rows)), ("Benchmark", sum(r.benchmark_weight for r in rows))):
        if abs(total - 1) > WEIGHT_TOLERANCE:
            return Tagged(None, Provenance.CALCULATED, missing_reason=f"{name} weights sum to {total:.2%}, not 100%")
    effects = []
    for r in rows:
        dw, dr = r.portfolio_weight - r.benchmark_weight, r.portfolio_return - r.benchmark_return
        a, s, i = dw * r.benchmark_return, r.benchmark_weight * dr, dw * dr
        effects.append(SectorEffect(r.sector, a, s, i, a + s + i))
    rp = sum(r.portfolio_weight * r.portfolio_return for r in rows)
    rb = sum(r.benchmark_weight * r.benchmark_return for r in rows)
    a, s, i = (sum(getattr(e, k) for e in effects) for k in ("allocation", "selection", "interaction"))
    # exact in Decimal when the weights sum to exactly 1; typed weights off by rounding leave a tiny gap
    return Tagged(Attribution(effects, a, s, i, rp, rb, rp - rb, abs(a + s + i - (rp - rb)) < Decimal("1e-12")),
                  Provenance.CALCULATED)
