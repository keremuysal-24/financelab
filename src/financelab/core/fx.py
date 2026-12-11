"""Explicit currency conversion of a price series. Pure functions.

close in EUR = close in USD / S, with S = US dollars per euro (the ECB euro reference rate, published
around 14:15 CET on TARGET business days). A rate is used only if it falls in the price's own period; a
period with no rate is dropped, never filled with an older rate: missing stays missing.
"""

from datetime import date, timedelta
from decimal import Decimal


def usd_to_eur(closes: dict[date, Decimal], usd_per_eur: dict[date, Decimal], period_days: int = 1) -> dict[date, Decimal]:
    """Each close converted at the last reference rate within [day, day + period_days - 1].

    Daily closes: period_days=1 (the same day's rate). Weekly bars dated Monday whose close is the week's last
    trading day: period_days=5, so the Friday rate is used (or Thursday's, if Friday was a holiday).
    """
    out = {}
    for day, close in closes.items():
        rates = [usd_per_eur[d] for d in (day + timedelta(days=k) for k in range(period_days - 1, -1, -1)) if d in usd_per_eur]
        if rates:
            out[day] = close / rates[0]
    return out


def convert(amount: Decimal, from_ccy: str, to_ccy: str, per_eur: dict[str, Decimal]) -> Decimal:
    """amount / S_from * S_to, where S_x = units of x per euro (ECB quotes every rate against the euro; S_EUR = 1).

    per_eur must hold the rate of each non-euro currency involved, all for the same day; a missing one raises KeyError.
    """
    rate = lambda ccy: Decimal(1) if ccy == "EUR" else per_eur[ccy]
    return amount / rate(from_ccy) * rate(to_ccy)
