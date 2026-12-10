"""Rebalancing to a strategic asset mix with tolerance bands. Pure functions.

current weight  w_i = V_i / V                 (V = sum of the holdings' values)
drift           d_i = w_i - w*_i              (w* = target weight; the targets must sum to 100%)
trade to target T_i = w*_i x V - V_i          (positive = buy, negative = sell; the trades sum to 0)
turnover        sum of the buys / V           (one-way: the share of the portfolio that changes hands)

Rule: rebalance only when some holding has drifted outside its band (|d_i| > band), and then all the
way back to target. Pension funds set bands like this around their strategic mix, so they don't pay
trading costs for every small market move. Trades are before costs and taxes.
"""

from dataclasses import dataclass
from decimal import Decimal

from financelab.core.values import CurrencyMismatchError, Money, Provenance, Tagged


@dataclass(frozen=True)
class Holding:
    name: str
    value: Money
    target: Decimal  # target weight as a fraction: 0.6 for 60%


@dataclass(frozen=True)
class Position:
    name: str
    value: Money
    weight: Decimal
    target: Decimal
    drift: Decimal  # weight - target, as a fraction
    outside_band: bool
    trade: Money  # to target: positive buys, negative sells


@dataclass(frozen=True)
class Rebalance:
    total: Money
    band: Decimal
    rebalance_needed: bool  # some holding is outside its band
    positions: list[Position]
    turnover: Decimal  # one-way, as a fraction of the total
    trade_check: Money  # the trades' sum: 0, or the cash would not add up


def _missing(reason: str) -> Tagged:
    return Tagged(None, Provenance.CALCULATED, missing_reason=reason)


def rebalance(holdings: list[Holding], band: Decimal) -> Tagged[Rebalance]:
    if not holdings:
        return _missing("no holdings")
    ccy = holdings[0].value.currency
    if any(h.value.currency != ccy for h in holdings):
        raise CurrencyMismatchError("holdings in different currencies: convert explicitly first")
    if any(h.value.amount < 0 or h.target < 0 for h in holdings):
        return _missing("values and target weights can't be negative (no short positions here)")
    if (s := sum(h.target for h in holdings)) != 1:
        return _missing(f"target weights sum to {s:.2%}, not 100%")
    if band < 0:
        return _missing("the band can't be negative")
    total = sum(h.value.amount for h in holdings)
    if total <= 0:
        return _missing("the portfolio is worth nothing, so it has no weights")

    positions = []
    for h in holdings:
        w = h.value.amount / total
        positions.append(Position(h.name, h.value, w, h.target, w - h.target, abs(w - h.target) > band,
                                  Money(h.target * total - h.value.amount, ccy)))
    buys = sum(p.trade.amount for p in positions if p.trade.amount > 0)
    return Tagged(Rebalance(Money(total, ccy), band, any(p.outside_band for p in positions), positions,
                            buys / total, Money(sum(p.trade.amount for p in positions), ccy)), Provenance.CALCULATED)
