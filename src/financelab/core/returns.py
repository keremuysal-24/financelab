"""Simple return and CAGR. Pure functions.

Both ignore cash flows between the two dates (dividends, deposits, withdrawals)
unless they are already included in end_value.
"""

from dataclasses import dataclass
from datetime import date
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


def years_before(d: date, years: int) -> date:
    """The same calendar day `years` earlier; 29 Feb becomes 28 Feb in a non-leap year."""
    try:
        return d.replace(year=d.year - years)
    except ValueError:
        return d.replace(year=d.year - years, day=28)


STALE_DAYS = 14  # weekly bars are dated by week start, so the newest is normally under 2 weeks old


@dataclass(frozen=True)
class PeriodReturn:
    start_date: date  # the close actually used: the last one on or before the target date
    end_date: date
    simple: Decimal
    cagr: Decimal


def _on_or_before(series: dict[date, Decimal], d: date) -> date | None:
    return max((x for x in series if x <= d), default=None)


def period_return(series: dict[date, Decimal], end: date, years: int) -> Tagged[PeriodReturn]:
    """Return over the `years` up to `end`, from closes (adjusted closes give total return, dividends included).

    CAGR uses the real span between the two closes used: n = days / 365.25.
    """
    end_d = _on_or_before(series, end)
    if end_d is None:
        return Tagged(None, Provenance.CALCULATED, missing_reason=f"no closing price on or before {end}")
    if (end - end_d).days > STALE_DAYS:
        return Tagged(None, Provenance.CALCULATED,
                      missing_reason=f"latest close is {end_d}, {(end - end_d).days} days before {end}; fetch prices again")
    start_d = _on_or_before(series, years_before(end_d, years))  # anchored on the close used, so the span is `years`
    if start_d is None:
        return Tagged(None, Provenance.CALCULATED,
                      missing_reason=f"price history starts {min(series)}; need {years} years")
    # one currency: closes are USD-checked at ingestion
    start, finish = Money(series[start_d], "USD"), Money(series[end_d], "USD")
    simple = simple_return(start, finish)
    growth = cagr(start, finish, Decimal((end_d - start_d).days) / Decimal("365.25"))
    if simple.value is None or growth.value is None:
        return Tagged(None, Provenance.CALCULATED, missing_reason=simple.missing_reason or growth.missing_reason)
    return Tagged(PeriodReturn(start_d, end_d, simple.value, growth.value), Provenance.CALCULATED)
