"""A pension fund's funding ratio and how it moves with interest rates. Pure functions.

Liabilities: a level payment C at the end of each of N years, discounted at one flat rate r.
    PV_L(r) = sum_t C / (1 + r)^t
    Macaulay duration D = sum_t t x C / (1 + r)^t / PV_L;  modified duration D_mod = D / (1 + r)
Funding ratio (dekkingsgraad) FR = assets / PV_L.
After a parallel rate shock dr the liabilities are re-priced exactly; the assets, whose cash flows are not known,
move to first order: A x (1 - D_A x dr), with D_A the assets' modified duration.
Interest-rate hedge ratio = (A x D_A) / (PV_L x D_mod,L): the share of the liabilities' rate sensitivity the assets offset.

On a curve (funding_on_curve) each payment is discounted at its own zero rate z_t:
    PV_L = sum_t C / (1 + z_t)^t;  D_mod = sum_t t x C / (1 + z_t)^(t+1) / PV_L  (sensitivity to a parallel shift)
With every z_t = r this is the flat case above. Zero rates between the curve's maturities are interpolated linearly;
beyond the longest one they stay flat (DNB's own curve instead converges to an ultimate forward rate).
"""

from dataclasses import dataclass
from decimal import Decimal

from financelab.core.values import CurrencyMismatchError, Money, Provenance, Tagged

RATE_SHOCKS = tuple(Decimal(x) for x in ("-0.01", "-0.005", "0", "0.005", "0.01"))


@dataclass(frozen=True)
class Shocked:
    rate_shock: Decimal
    assets: Money
    liabilities: Money
    funding_ratio: Decimal


@dataclass(frozen=True)
class Funding:
    liabilities: Money  # present value
    funding_ratio: Decimal
    liability_duration: Decimal  # modified, years
    hedge_ratio: Decimal
    shocked: list[Shocked]  # one per RATE_SHOCKS


def _missing(reason: str) -> Tagged:
    return Tagged(None, Provenance.CALCULATED, missing_reason=reason)


def _pv(payment: Decimal, zeros: list[Decimal]) -> tuple[Decimal, Decimal]:
    """PV of the payments (year t at zeros[t-1]) and the sum of t x C / (1 + z_t)^(t+1), for the modified duration."""
    pv = sum(payment / (1 + z) ** t for t, z in enumerate(zeros, start=1))
    return pv, sum(t * payment / (1 + z) ** (t + 1) for t, z in enumerate(zeros, start=1))


def zero_rates(curve: dict[Decimal, Decimal], years: int) -> list[Decimal]:
    """Zero rate for years 1..N from curve points (maturity in years -> annual rate): linear in between, flat outside."""
    points = sorted(curve.items())
    out = []
    for t in range(1, years + 1):
        if t <= points[0][0]:
            out.append(points[0][1])
        elif t >= points[-1][0]:
            out.append(points[-1][1])
        else:
            (m0, z0), (m1, z1) = next((a, b) for a, b in zip(points, points[1:]) if a[0] <= t <= b[0])
            out.append(z0 + (z1 - z0) * (t - m0) / (m1 - m0))
    return out


def funding(assets: Money, asset_duration: Decimal, payment: Money, years: int, rate: Decimal) -> Tagged[Funding]:
    """Liabilities discounted at one flat rate."""
    return funding_on_curve(assets, asset_duration, payment, years, {Decimal(1): rate})


def funding_on_curve(assets: Money, asset_duration: Decimal, payment: Money, years: int,
                     curve: dict[Decimal, Decimal]) -> Tagged[Funding]:
    """Liabilities discounted on a zero curve: maturity in years -> annually compounded zero rate."""
    if assets.currency != payment.currency:
        raise CurrencyMismatchError(f"assets in {assets.currency}, payments in {payment.currency}: convert explicitly first")
    ccy, assets, payment = assets.currency, assets.amount, payment.amount
    if years < 1:
        return _missing("the payments need to run at least one year")
    if payment <= 0 or assets < 0:
        return _missing("payments must be positive and assets not negative")
    if not curve:
        return _missing("no discount rates")
    zeros = zero_rates(curve, years)
    if min(zeros) + min(RATE_SHOCKS) <= -1:
        return _missing("the discount rate is too low to shock by -1 point")
    pv, weighted = _pv(payment, zeros)
    modified = weighted / pv
    shocked = []
    for dr in RATE_SHOCKS:
        a = assets * (1 - asset_duration * dr)
        pv_s, _ = _pv(payment, [z + dr for z in zeros])
        shocked.append(Shocked(dr, Money(a, ccy), Money(pv_s, ccy), a / pv_s))
    return Tagged(Funding(Money(pv, ccy), assets / pv, modified, assets * asset_duration / (pv * modified), shocked),
                  Provenance.CALCULATED)
