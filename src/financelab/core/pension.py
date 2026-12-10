"""A pension fund's funding ratio and how it moves with interest rates. Pure functions.

Liabilities: a level payment C at the end of each of N years, discounted at one flat rate r.
    PV_L(r) = sum_t C / (1 + r)^t
    Macaulay duration D = sum_t t x C / (1 + r)^t / PV_L;  modified duration D_mod = D / (1 + r)
Funding ratio (dekkingsgraad) FR = assets / PV_L.
After a parallel rate shock dr the liabilities are re-priced exactly; the assets, whose cash flows are not known,
move to first order: A x (1 - D_A x dr), with D_A the assets' modified duration.
Interest-rate hedge ratio = (A x D_A) / (PV_L x D_mod,L): the share of the liabilities' rate sensitivity the assets offset.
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


def _pv(payment: Decimal, years: int, rate: Decimal) -> tuple[Decimal, Decimal]:
    """PV of the payments and the sum of t x PV(payment t), for the duration."""
    pvs = [payment / (1 + rate) ** t for t in range(1, years + 1)]
    return sum(pvs), sum(t * p for t, p in enumerate(pvs, start=1))


def funding(assets: Money, asset_duration: Decimal, payment: Money, years: int, rate: Decimal) -> Tagged[Funding]:
    if assets.currency != payment.currency:
        raise CurrencyMismatchError(f"assets in {assets.currency}, payments in {payment.currency}: convert explicitly first")
    ccy, assets, payment = assets.currency, assets.amount, payment.amount
    if years < 1:
        return _missing("the payments need to run at least one year")
    if payment <= 0 or assets < 0:
        return _missing("payments must be positive and assets not negative")
    if rate + min(RATE_SHOCKS) <= -1:
        return _missing("the discount rate is too low to shock by -1 point")
    pv, weighted = _pv(payment, years, rate)
    modified = weighted / pv / (1 + rate)
    shocked = []
    for dr in RATE_SHOCKS:
        a = assets * (1 - asset_duration * dr)
        pv_s, _ = _pv(payment, years, rate + dr)
        shocked.append(Shocked(dr, Money(a, ccy), Money(pv_s, ccy), a / pv_s))
    return Tagged(Funding(Money(pv, ccy), assets / pv, modified, assets * asset_duration / (pv * modified), shocked),
                  Provenance.CALCULATED)
