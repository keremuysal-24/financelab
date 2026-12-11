"""Stress scenarios: instantaneous shocks to equities, rates and EUR/USD, applied to a fund and its pension liabilities.

Pure functions; Guide 8.8b. Every shock is an assumption. Liabilities are repriced exactly on the shifted rates,
bonds with the duration approximation (no convexity).
"""

from dataclasses import dataclass
from decimal import Decimal

from financelab.core.pension import _pv, zero_rates
from financelab.core.values import CurrencyMismatchError, Money, Provenance, Tagged


@dataclass(frozen=True)
class Fund:
    equities: Money
    usd_share: Decimal  # share of the equities held in unhedged dollars, 0 to 1
    bonds: Money
    bond_duration: Decimal  # modified, years
    payment: Money  # yearly pension payment
    years: int
    rate: Decimal  # flat discount rate for the liabilities


@dataclass(frozen=True)
class Shocks:
    equity: Decimal  # -0.3 = equities fall 30%
    rates: Decimal  # 0.01 = +100 bp, parallel
    eurusd: Decimal  # 0.1 = the euro buys 10% more dollars


@dataclass(frozen=True)
class Outcome:
    scenario: str  # "base", "combined" or one shock alone
    equities: Money
    bonds: Money
    assets: Money
    liabilities: Money
    funding_ratio: Decimal
    funding_change: Decimal  # minus the base funding ratio


def _outcome(name: str, f: Fund, s: Shocks, base_ratio: Decimal | None) -> Outcome:
    ccy = f.equities.currency
    e = f.equities.amount * (1 + s.equity) * ((1 - f.usd_share) + f.usd_share / (1 + s.eurusd))
    b = f.bonds.amount * (1 - f.bond_duration * s.rates)
    pv, _ = _pv(f.payment.amount, [z + s.rates for z in zero_rates({Decimal(1): f.rate}, f.years)])
    ratio = (e + b) / pv
    return Outcome(name, Money(e, ccy), Money(b, ccy), Money(e + b, ccy), Money(pv, ccy), ratio,
                   Decimal(0) if base_ratio is None else ratio - base_ratio)


def stress(f: Fund, s: Shocks) -> Tagged[list[Outcome]]:
    """Base, the combined scenario, then each shock alone (so you see which one dominates)."""
    if len({f.equities.currency, f.bonds.currency, f.payment.currency}) > 1:
        raise CurrencyMismatchError("equities, bonds and payments must be in one currency: convert explicitly first")
    if not 0 <= f.usd_share <= 1:
        return Tagged(None, Provenance.CALCULATED, missing_reason="the dollar share must be between 0% and 100%")
    if f.years < 1 or f.payment.amount <= 0:
        return Tagged(None, Provenance.CALCULATED, missing_reason="the payments must be positive and run at least one year")
    if s.equity <= -1 or s.eurusd <= -1 or f.rate + min(s.rates, Decimal(0)) <= -1:
        return Tagged(None, Provenance.CALCULATED, missing_reason="a shock of -100% or more has no meaning here")
    none = Shocks(Decimal(0), Decimal(0), Decimal(0))
    base = _outcome("base", f, none, None)
    runs = [("combined", s), ("equities only", Shocks(s.equity, Decimal(0), Decimal(0))),
            ("rates only", Shocks(Decimal(0), s.rates, Decimal(0))), ("EUR/USD only", Shocks(Decimal(0), Decimal(0), s.eurusd))]
    return Tagged([base] + [_outcome(n, f, x, base.funding_ratio) for n, x in runs], Provenance.CALCULATED)
