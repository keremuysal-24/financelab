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


DAILY_STALE_DAYS = 7  # daily closes: a long weekend plus a holiday still leaves one under a week old
FULL_YEAR_SLACK_DAYS = 7  # history may start a few trading days after the window opens


@dataclass(frozen=True)
class TradingRange:
    low: Money
    low_date: date
    high: Money
    high_date: date
    start: date  # window: the year up to the last close
    end: date  # the last close used


def fifty_two_week_range(closes: dict[date, Decimal], end: date, currency: str) -> Tagged[TradingRange]:
    """Lowest and highest close in the year up to the last close on or before `end`.

    Uses closes, not intraday highs and lows, so it is slightly narrower than a broker's 52-week range.
    Closes must be real traded prices (not dividend-adjusted), or the old end of the year reads too low.
    """
    end_d = _on_or_before(closes, end)
    if end_d is None:
        return Tagged(None, Provenance.CALCULATED, missing_reason=f"no closing price on or before {end}")
    if (end - end_d).days > DAILY_STALE_DAYS:
        return Tagged(None, Provenance.CALCULATED,
                      missing_reason=f"latest close is {end_d}, {(end - end_d).days} days before {end}; fetch prices again")
    start = years_before(end_d, 1)
    if (min(closes) - start).days > FULL_YEAR_SLACK_DAYS:
        return Tagged(None, Provenance.CALCULATED,
                      missing_reason=f"prices start {min(closes)}; a 52-week range needs a full year from {start}")
    window = {d: v for d, v in closes.items() if start < d <= end_d}
    low_d, high_d = min(window, key=window.__getitem__), max(window, key=window.__getitem__)
    return Tagged(TradingRange(Money(window[low_d], currency), low_d, Money(window[high_d], currency), high_d,
                               start, end_d), Provenance.CALCULATED)


XIRR_DAYS_PER_YEAR = Decimal(365)  # actual/365, as Excel's XIRR, so results match a spreadsheet
XIRR_TOLERANCE = Decimal("1e-12")


def xirr(flows: list[tuple[date, Money]]) -> Tagged[Decimal]:
    """Money-weighted return: the yearly rate r with sum(CF / (1 + r) ** (days / 365)) = 0.

    Sign convention: money put in is negative, money taken out is positive; the final value
    counts as a positive flow on the last date. If the flows change sign more than once the
    equation can have several roots, and this returns one of them.
    """
    if len(flows) < 2:
        return Tagged(None, Provenance.CALCULATED, missing_reason="need at least two dated cash flows")
    flows = sorted(flows, key=lambda f: f[0])
    total = flows[0][1]
    for _, cf in flows[1:]:
        total = total + cf  # raises CurrencyMismatchError if currencies differ
    amounts = [cf.amount for _, cf in flows]
    if not (any(a < 0 for a in amounts) and any(a > 0 for a in amounts)):
        return Tagged(None, Provenance.CALCULATED,
                      missing_reason="need money put in (negative) and money taken out (positive)")
    first = flows[0][0]
    if flows[-1][0] == first:
        return Tagged(None, Provenance.CALCULATED, missing_reason="all cash flows are on the same date")
    years = [Decimal((d - first).days) / XIRR_DAYS_PER_YEAR for d, _ in flows]

    def npv(r: Decimal) -> Decimal:
        return sum((a / (1 + r) ** t for a, t in zip(amounts, years)), Decimal(0))

    # Bisection: keep an interval [lo, hi] where NPV changes sign, and halve it until it is tiny.
    lo, hi = Decimal("-0.9999"), Decimal(1)
    f_lo = npv(lo)
    while (f_lo > 0) == (npv(hi) > 0):  # widen upwards until the sign flips
        hi *= 2
        if hi > 10**6:
            return Tagged(None, Provenance.CALCULATED, missing_reason="no rate makes the cash flows net to zero")
    while hi - lo > XIRR_TOLERANCE:
        mid = (lo + hi) / 2
        f_mid = npv(mid)
        if (f_mid > 0) == (f_lo > 0):
            lo, f_lo = mid, f_mid
        else:
            hi = mid
    # round to the precision bisection guarantees, so 10% comes out as 0.1 rather than 0.09999999999995
    return Tagged(((lo + hi) / 2).quantize(Decimal("1e-10")), Provenance.CALCULATED)


def twr(points: list[tuple[date, Money, Money]]) -> Tagged[Decimal]:
    """Time-weighted return over the whole span: TWR = prod(1 + r_i) - 1, not annualised.

    Each point is (date, value just before that day's flow, flow). Flows are seen from the
    portfolio: money added is positive, money withdrawn negative (the opposite of xirr's
    investor view). Sub-period i runs from one point to the next:
        r_i = V_before_i / (V_before_{i-1} + F_{i-1}) - 1
    so flows change the money at work but never count as gain. Needs a valuation on every
    flow date; with only month-end values it becomes an approximation.
    """
    if len(points) < 2:
        return Tagged(None, Provenance.CALCULATED, missing_reason="need at least two valuation dates")
    points = sorted(points, key=lambda p: p[0])
    growth = Decimal(1)
    for (d0, v0, f0), (d1, v1, _) in zip(points, points[1:]):
        if d1 == d0:
            return Tagged(None, Provenance.CALCULATED, missing_reason=f"two valuations on the same date {d0}")
        start = v0 + f0  # raises CurrencyMismatchError if currencies differ
        v1 - start  # currency check only
        if start.amount <= 0:
            return Tagged(None, Provenance.CALCULATED,
                          missing_reason=f"portfolio is empty after the flow on {d0}, so the next return is undefined")
        growth *= v1.amount / start.amount
    return Tagged(growth - 1, Provenance.CALCULATED)


@dataclass(frozen=True)
class TwrVsMwr:
    twr_total: Decimal  # over the whole span, not annualised
    twr: Decimal  # per year, so it compares with the MWR
    mwr: Decimal  # per year (XIRR)
    gap: Decimal  # mwr - twr: negative = the investor's timing cost money


def twr_vs_mwr(points: list[tuple[date, Money, Money]]) -> Tagged[TwrVsMwr]:
    """Both returns from one set of rows, each per year: (date, value just before that day's flow, flow).

    Flows are seen from the portfolio (money added positive), as in twr. The investor's XIRR flows
    follow from them: the first row's value + flow and every later flow go in with the sign flipped,
    and the last row's value comes back out. The last row's flow is ignored (the account is valued
    there, as if closed). Annualised TWR = (1 + TWR) ** (365 / days) - 1, actual/365 like xirr.
    """
    total = twr(points)
    if total.value is None:
        return Tagged(None, Provenance.CALCULATED, missing_reason=total.missing_reason)
    points = sorted(points, key=lambda p: p[0])
    (d0, v0, f0), (dn, vn, _) = points[0], points[-1]
    flows = [(d0, Money(-(v0 + f0).amount, v0.currency))]
    flows += [(d, Money(-f.amount, f.currency)) for d, _, f in points[1:-1]]
    flows.append((dn, vn))
    mwr = xirr(flows)
    if mwr.value is None:
        return Tagged(None, Provenance.CALCULATED, missing_reason=f"money-weighted return: {mwr.missing_reason}")
    if total.value <= -1:
        return Tagged(None, Provenance.CALCULATED, missing_reason="the portfolio lost everything, so no yearly rate exists")
    per_year = (1 + total.value) ** (XIRR_DAYS_PER_YEAR / (dn - d0).days) - 1
    return Tagged(TwrVsMwr(total.value, per_year, mwr.value, mwr.value - per_year), Provenance.CALCULATED)


def real_return(nominal: Decimal, inflation: Decimal) -> Tagged[Decimal]:
    """Fisher: r_real = (1 + r_nominal) / (1 + inflation) - 1, all fractions over the same period.

    Not r_nominal - inflation: that shortcut overstates the real return, more so as rates rise.
    """
    if inflation <= -1:
        return Tagged(None, Provenance.CALCULATED, missing_reason="inflation must be above -100%")
    return Tagged((1 + nominal) / (1 + inflation) - 1, Provenance.CALCULATED)
