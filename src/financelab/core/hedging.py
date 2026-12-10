"""A euro investor in a dollar asset: currency-unhedged vs hedged monthly returns. Pure functions.

S = US dollars per euro (the ECB quote). R = the asset's return in dollars over the month.

unhedged  (1 + R) x S_0 / S_1 - 1
          The dollar result converted at the new rate: a weaker dollar (S up) hurts.
hedged    (1 + i_EUR) / (1 + i_USD) + R x S_0 / S_1 - 1
          At the start, sell the starting dollars forward at F = S_0 x (1 + i_USD) / (1 + i_EUR)
          (covered interest parity). Those come back at a fixed rate and earn the rate gap; only
          the month's gain or loss R stays exposed to the currency.

i_EUR and i_USD are one-month interest rates for that month (not annualised).
The hedge is rolled every month, before costs. The forward is priced from the two rates, so a real
forward's basis (it often differs from parity by a few basis points) is ignored.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from financelab.core.risk import volatility
from financelab.core.values import Provenance, Tagged


@dataclass(frozen=True)
class Leg:
    cumulative: Decimal  # compounded over the window
    annualised: Decimal  # (1 + cumulative)^(12 / months) - 1
    volatility: Decimal  # per year, from monthly returns


@dataclass(frozen=True)
class HedgeComparison:
    months: int
    start: date  # first month with a return
    end: date
    local: Leg  # in dollars: what a US investor got
    unhedged: Leg  # in euros, currency risk kept
    hedged: Leg  # in euros, rolling one-month forward hedge
    currency_effect: Decimal  # unhedged - local, annualised: what the dollar's moves added
    hedge_carry: Decimal  # mean of (1 + i_EUR) / (1 + i_USD) - 1, x 12: what hedging earned (negative costs)


def month(r: Decimal, s0: Decimal, s1: Decimal, i_eur: Decimal, i_usd: Decimal) -> tuple[Decimal, Decimal]:
    """(unhedged, hedged) euro return for one month."""
    fx = s0 / s1
    return (1 + r) * fx - 1, (1 + i_eur) / (1 + i_usd) + r * fx - 1


def _leg(returns: list[Decimal]) -> Leg:
    growth = Decimal(1)
    for r in returns:
        growth *= 1 + r
    vol = volatility(returns, 12).value  # callers pass at least 2 months
    return Leg(growth - 1, growth ** (Decimal(12) / len(returns)) - 1, vol)


def compare(local: dict[date, Decimal], usd_per_eur: dict[date, Decimal], i_eur: dict[date, Decimal],
            i_usd: dict[date, Decimal], min_months: int = 12) -> Tagged[HedgeComparison]:
    """Months keyed by their first day. local[m]: the dollar return over month m; usd_per_eur[m]: the rate at the
    end of month m; i_eur[m], i_usd[m]: one-month rates for month m. Only months where all of them exist count."""
    rows = []
    for m in sorted(local):
        before = date(m.year - (m.month == 1), 12 if m.month == 1 else m.month - 1, 1)
        if before in usd_per_eur and m in usd_per_eur and m in i_eur and m in i_usd:
            rows.append((m, local[m], *month(local[m], usd_per_eur[before], usd_per_eur[m], i_eur[m], i_usd[m]),
                         (1 + i_eur[m]) / (1 + i_usd[m]) - 1))
    if len(rows) < min_months:
        return Tagged(None, Provenance.CALCULATED,
                      missing_reason=f"only {len(rows)} months with a price, an exchange rate and both interest rates; need {min_months}")
    loc, unh, hed = (_leg([row[k] for row in rows]) for k in (1, 2, 3))
    carry = sum(row[4] for row in rows) / len(rows) * 12
    return Tagged(HedgeComparison(len(rows), rows[0][0], rows[-1][0], loc, unh, hed,
                                  unh.annualised - loc.annualised, carry), Provenance.CALCULATED)
