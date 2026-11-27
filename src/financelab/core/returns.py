"""Simple return and CAGR. Pure functions.

Both ignore cash flows between the two dates (dividends, deposits, withdrawals)
unless they are already included in end_value.
"""

from decimal import Decimal

from financelab.core.values import Money, Provenance, Tagged


def simple_return(start_value: Money, end_value: Money) -> Tagged[Decimal]:
    """R = (V_end - V_start) / V_start, as a fraction (0.10 = 10%)."""
    change = end_value - start_value  # raises CurrencyMismatchError if currencies differ
    if start_value.amount <= 0:
        return Tagged(None, Provenance.CALCULATED, missing_reason="start value must be positive")
    return Tagged(change.amount / start_value.amount, Provenance.CALCULATED)


def cagr(start_value: Money, end_value: Money, years: Decimal) -> Tagged[Decimal]:
    """CAGR = (V_end / V_start) ** (1 / n) - 1, with n = years held."""
    end_value - start_value  # currency check only
    if start_value.amount <= 0:
        return Tagged(None, Provenance.CALCULATED, missing_reason="start value must be positive")
    if years <= 0:
        return Tagged(None, Provenance.CALCULATED, missing_reason="holding period must be positive")
    if end_value.amount < 0:
        # a negative ratio has no real fractional root
        return Tagged(None, Provenance.CALCULATED, missing_reason="end value is negative")
    ratio = end_value.amount / start_value.amount
    return Tagged(ratio ** (Decimal(1) / years) - 1, Provenance.CALCULATED)
