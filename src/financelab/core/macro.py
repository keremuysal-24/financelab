"""Macro calculations. Pure functions: no I/O, DB, network or UI."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from financelab.core.values import Provenance, Tagged


def year_on_year(index: dict[date, Decimal], month: date) -> Tagged[Decimal]:
    """Year-on-year change of a monthly index, as a fraction: pi_t = P_t / P_(t-12) - 1.

    For the CPI this is the headline inflation rate. Months are keyed by their first day.
    """
    year_ago = month.replace(year=month.year - 1)
    now, then = index.get(month), index.get(year_ago)
    if now is None:
        return Tagged(None, Provenance.CALCULATED, missing_reason=f"no index for {month:%Y-%m}")
    if then is None:
        return Tagged(None, Provenance.CALCULATED, missing_reason=f"no index for {year_ago:%Y-%m}")
    if then <= 0:
        return Tagged(None, Provenance.CALCULATED, missing_reason="index a year earlier must be positive")
    return Tagged(now / then - 1, Provenance.CALCULATED)


@dataclass(frozen=True)
class PeriodInflation:
    total: Decimal  # P_end / P_start - 1
    per_year: Decimal  # (1 + total) ** (12 / months) - 1
    months: int


def period_inflation(index: dict[date, Decimal], start: date, end: date) -> Tagged[PeriodInflation]:
    """Price change of a monthly index between two months (keyed by their first day), in total and per year.

    Both levels must share one base year; the caller checks the unit.
    """
    months = (end.year - start.year) * 12 + end.month - start.month
    if months <= 0:
        return Tagged(None, Provenance.CALCULATED, missing_reason="end month must be after start month")
    for m in (start, end):
        if index.get(m) is None:
            return Tagged(None, Provenance.CALCULATED, missing_reason=f"no index for {m:%Y-%m}")
    if index[start] <= 0:
        return Tagged(None, Provenance.CALCULATED, missing_reason="start index must be positive")
    total = index[end] / index[start] - 1
    return Tagged(PeriodInflation(total, (1 + total) ** (Decimal(12) / months) - 1, months), Provenance.CALCULATED)


def term_spread(long_yield: Decimal, short_yield: Decimal) -> Tagged[Decimal]:
    """Slope of the yield curve: s = y_long - y_short, as a fraction (0.005 = +50 bp); negative = inverted.

    Both yields must use the same compounding (FinanceLab: annual) and the same issuer.
    """
    return Tagged(long_yield - short_yield, Provenance.CALCULATED)


def gap(home: Decimal, benchmark: Decimal) -> Tagged[Decimal]:
    """Difference between two rates for the same period, as a fraction: gap = x_home - x_benchmark (0.005 = +0.5 pp).

    Both must share one definition and unit (e.g. HICP inflation for NL and the euro area); the caller checks that.
    """
    return Tagged(home - benchmark, Provenance.CALCULATED)


TAYLOR_WEIGHT = Decimal("0.5")  # Taylor (1993): the same 0.5 on the inflation gap and the output gap


def taylor_rule(neutral_real_rate: Decimal, inflation: Decimal, target: Decimal, output_gap: Decimal) -> Tagged[Decimal]:
    """Policy rate the Taylor rule prescribes, as a fraction: i = r* + pi + 0.5(pi - pi*) + 0.5 y.

    r*: neutral real rate; pi: inflation now; pi*: the target; y: output gap (% of potential GDP). All fractions.
    """
    return Tagged(neutral_real_rate + inflation + TAYLOR_WEIGHT * (inflation - target) + TAYLOR_WEIGHT * output_gap,
                  Provenance.CALCULATED)
