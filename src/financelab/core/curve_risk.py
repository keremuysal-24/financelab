"""Where on the yield curve a stream of cash flows is exposed: key-rate durations and curve twists. Pure functions.

Key rates at 2, 5, 10, 20 and 30 years. A move at key rate k reaches year t with a "tent" weight w_k(t): 1 at k,
falling linearly to 0 at the neighbouring key rates; years before 2 belong wholly to 2, years after 30 wholly to 30.
For every t the weights sum to 1.
    KRD_k = sum_t w_k(t) x t x CF_t / (1 + z_t)^(t+1) / P,   P = sum_t CF_t / (1 + z_t)^t
so the key-rate durations add up to the modified duration for a parallel shift of the zero curve.
A twist sets a shift at each key rate and spreads it with the same weights: s(t) = sum_k w_k(t) x shift_k.
The cash flows are then re-priced exactly at z_t + s(t); the first-order estimate is dP / P ~= -sum_k KRD_k x shift_k.
The key rates, the tent shape and the scenarios are conventions (assumptions), not regulatory shocks.
"""

from dataclasses import dataclass
from decimal import Decimal

from financelab.core.values import Provenance, Tagged

KEY_RATES = (2, 5, 10, 20, 30)
BP = Decimal("0.0001")
# Illustrative scenarios: shift in basis points at each key rate (2y, 5y, 10y, 20y, 30y).
SCENARIOS = {
    "Parallel +100 bp": (100, 100, 100, 100, 100),
    "Parallel -100 bp": (-100, -100, -100, -100, -100),
    "Steepener": (-50, -25, 0, 25, 50),
    "Flattener": (50, 25, 0, -25, -50),
}


@dataclass(frozen=True)
class KeyRate:
    maturity: int  # years
    key_rate_duration: Decimal
    share: Decimal  # of the total duration


@dataclass(frozen=True)
class Twist:
    scenario: str
    repriced: Decimal  # re-priced exactly
    value_change: Decimal  # exact, a fraction
    estimate: Decimal  # -sum KRD_k x shift_k


@dataclass(frozen=True)
class CurveRisk:
    key_rates: list[KeyRate]
    total_duration: Decimal  # sum of the key-rate durations = modified duration for a parallel shift
    twists: list[Twist]  # one per SCENARIOS


def weights(t: Decimal | int) -> list[Decimal]:
    """w_k(t) for each key rate, in KEY_RATES order."""
    t = Decimal(t)
    if t <= KEY_RATES[0]:
        return [Decimal(1)] + [Decimal(0)] * (len(KEY_RATES) - 1)
    if t >= KEY_RATES[-1]:
        return [Decimal(0)] * (len(KEY_RATES) - 1) + [Decimal(1)]
    out = [Decimal(0)] * len(KEY_RATES)
    i = next(i for i in range(len(KEY_RATES) - 1) if KEY_RATES[i] < t <= KEY_RATES[i + 1])
    lo, hi = KEY_RATES[i], KEY_RATES[i + 1]
    out[i], out[i + 1] = (hi - t) / (hi - lo), (t - lo) / (hi - lo)
    return out


def shift_at(t: Decimal | int, shifts: tuple) -> Decimal:
    """s(t) for key-rate shifts given in basis points."""
    return sum(w * Decimal(s) * BP for w, s in zip(weights(t), shifts))


def present_value(flows: list[Decimal], zeros: list[Decimal]) -> Decimal:
    """Year t's cash flow at zeros[t-1]."""
    return sum(cf / (1 + z) ** t for t, (cf, z) in enumerate(zip(flows, zeros), start=1))


def curve_risk(flows: list[Decimal], zeros: list[Decimal]) -> Tagged[CurveRisk]:
    """Key-rate durations and exact re-pricing under each twist of SCENARIOS."""
    if not flows or len(flows) != len(zeros):
        return Tagged(None, Provenance.CALCULATED, missing_reason="need one discount rate per year of cash flows")
    if any(cf < 0 for cf in flows) or not any(flows):
        return Tagged(None, Provenance.CALCULATED, missing_reason="cash flows must be positive")
    if min(zeros) <= Decimal("-0.5"):
        return Tagged(None, Provenance.CALCULATED, missing_reason="discount rates too low")
    p = present_value(flows, zeros)
    krd = [Decimal(0)] * len(KEY_RATES)
    for t, (cf, z) in enumerate(zip(flows, zeros), start=1):
        sens = t * cf / (1 + z) ** (t + 1) / p
        krd = [k + w * sens for k, w in zip(krd, weights(t))]
    total = sum(krd)
    twists = []
    for name, shifts in SCENARIOS.items():
        v = present_value(flows, [z + shift_at(t, shifts) for t, z in enumerate(zeros, start=1)])
        twists.append(Twist(name, v, v / p - 1, -sum(k * Decimal(s) * BP for k, s in zip(krd, shifts))))
    return Tagged(CurveRisk([KeyRate(m, k, k / total) for m, k in zip(KEY_RATES, krd)], total, twists),
                  Provenance.CALCULATED)
