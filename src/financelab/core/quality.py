"""Data quality checks on one stored price series: gaps, stale prices, outliers, age. Pure functions.

What a fund administrator or risk team checks before a price goes into a NAV or a risk report:
- gap:     two closes further apart than twice the series' usual spacing (one whole period missing);
- stale:   the same close three or more times in a row (often a feed that stopped updating);
- outlier: a return more than 5 robust standard deviations from the median return,
           robust SD = 1.4826 x MAD, MAD = median of |r - median(r)|. 1.4826 makes it match the ordinary SD
           for normal returns; unlike the ordinary SD, the outliers being hunted cannot inflate it.
Spacing is counted in business days (Monday-Friday), so weekends are never gaps. There is no exchange holiday
calendar: one or two missing weekdays on a daily series are marked as likely holidays and not counted as issues.
A flag is a question to check (earnings day, stock split, bad tick), not proof of an error.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from statistics import median

from financelab.core.beta import simple_returns
from financelab.core.values import Provenance, Tagged

STALE_RUN = 3
OUTLIER_CUTOFF = Decimal(5)
MAD_TO_SD = Decimal("1.4826")
MIN_RETURNS = 20
LATE_DAYS = 5  # business days past the next expected close before a feed counts as behind
OVERDUE_GRACE_DAYS = 7  # a week for publication lags on top of twice the usual spacing
HOLIDAY_DAYS = 2  # Euronext closes on Good Friday and Easter Monday, Christmas and Boxing Day


@dataclass(frozen=True)
class Gap:
    after: date  # last close before the gap
    resumes: date  # first close after it
    business_days: int
    likely_holiday: bool  # one or two weekdays missing on a daily series: usually exchange holidays, not counted


@dataclass(frozen=True)
class StaleRun:
    start: date
    end: date
    closes: int  # identical closes in a row


def business_days(start: date, end: date) -> int:
    """Weekdays after start, up to and including end."""
    whole_weeks, rest = divmod((end - start).days, 7)
    extra = sum((start + timedelta(days=i)).weekday() < 5 for i in range(1, rest + 1))
    return whole_weeks * 5 + extra


def gaps(days: list[date]) -> list[Gap]:
    """Wherever two closes are at least 1.5x the usual spacing apart: a whole period is missing.

    Not 2x: monthly closes are about 21-22 business days apart, but one missing month can span only 42.
    """
    days = sorted(days)
    spacing = [business_days(a, b) for a, b in zip(days, days[1:])]
    if not spacing:
        return []
    usual = median(spacing)
    return [Gap(a, b, s, usual == 1 and s <= HOLIDAY_DAYS + 1) for a, b, s in zip(days, days[1:], spacing) if s >= 1.5 * usual]


def _usual_spacing(days: list[date]) -> float:
    spacing = [business_days(a, b) for a, b in zip(days, days[1:])]
    return median(spacing) if spacing else 0


def frequency(days: list[date]) -> str:
    """Daily, weekly or monthly, from the usual spacing between closes."""
    usual = _usual_spacing(days)
    return "daily" if usual <= 1 else "weekly" if usual <= 5 else "monthly" if 19 <= usual <= 23 else f"every {usual} business days"


def stale_runs(closes: dict[date, Decimal]) -> list[StaleRun]:
    """Every run of STALE_RUN or more identical consecutive closes."""
    runs, start, n = [], None, 0
    items = sorted(closes.items())
    for i, (d, c) in enumerate(items):
        if i and c == items[i - 1][1]:
            n += 1
        else:
            start, n = d, 1
        ends_here = i + 1 == len(items) or items[i + 1][1] != c
        if ends_here and n >= STALE_RUN:
            runs.append(StaleRun(start, d, n))
    return runs


def robust_outliers(returns: list[Decimal]) -> Tagged[list[int]]:
    """Positions of returns more than OUTLIER_CUTOFF robust SDs from the median return."""
    if len(returns) < MIN_RETURNS:
        return Tagged(None, Provenance.CALCULATED, missing_reason=f"only {len(returns)} returns; need {MIN_RETURNS}")
    mid = median(returns)
    mad = median(abs(r - mid) for r in returns)
    if mad == 0:
        return Tagged(None, Provenance.CALCULATED,
                      missing_reason="most returns are identical, so there is no spread to judge outliers by")
    limit = OUTLIER_CUTOFF * MAD_TO_SD * mad
    return Tagged([i for i, r in enumerate(returns) if abs(r - mid) > limit], Provenance.CALCULATED)


@dataclass(frozen=True)
class Outlier:
    day: date
    previous: date
    move: Decimal  # simple return from the previous close


@dataclass(frozen=True)
class PriceQuality:
    first: date
    last: date
    observations: int
    frequency: str  # daily, weekly or monthly
    age_business_days: int  # from the last close to today
    behind: bool  # no new close for more than the usual spacing + LATE_DAYS: the feed may have stopped
    gaps: list[Gap]
    stale_runs: list[StaleRun]
    outliers: Tagged[list[Outlier]]
    issues: int  # gaps (not likely holidays) + stale runs + outliers + 1 if behind


def price_quality(closes: dict[date, Decimal], today: date) -> PriceQuality:
    days = sorted(closes)
    found = robust_outliers(simple_returns([closes[d] for d in days]))
    outliers = Tagged(None, found.provenance, missing_reason=found.missing_reason) if found.value is None else Tagged(
        [Outlier(days[i + 1], days[i], closes[days[i + 1]] / closes[days[i]] - 1) for i in found.value], found.provenance)
    g, s = gaps(days), stale_runs(closes)
    age = business_days(days[-1], today) if today > days[-1] else 0
    behind = age > _usual_spacing(days) + LATE_DAYS
    return PriceQuality(days[0], days[-1], len(days), frequency(days), age, behind, g, s, outliers,
                        sum(not x.likely_holiday for x in g) + len(s) + len(outliers.value or []) + behind)


def overdue(days: list[date], today: date) -> Tagged[int]:
    """Calendar days a regular series is past due; 0 when it is current.

    Due = end of the last observation's period + 2 x the usual (median) spacing + OVERDUE_GRACE_DAYS. Twice the spacing allows for one
    period still being published; the grace covers weekends and release lags. Calendar days, not business days,
    because macro series are dated by period (a month, a year), not by trading day.
    """
    days = sorted(days)
    if len(days) < 3:
        return Tagged(None, Provenance.CALCULATED, missing_reason=f"only {len(days)} observations; need 3 to know the spacing")
    usual = median((b - a).days for a, b in zip(days, days[1:]))
    # monthly and longer series are dated by the period's first day (October = Oct 1): count from the period's end
    period_end = usual if usual >= 28 else 0
    late = (today - days[-1]).days - (period_end + 2 * usual + OVERDUE_GRACE_DAYS)
    return Tagged(max(0, int(late)), Provenance.CALCULATED)
