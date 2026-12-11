from datetime import date
from decimal import Decimal as D

from financelab.core.quality import Gap, StaleRun, business_days, gaps, price_quality, robust_outliers, stale_runs


def test_business_days_skip_weekends():
    assert business_days(date(2026, 1, 2), date(2026, 1, 5)) == 1  # Friday to Monday
    assert business_days(date(2026, 1, 5), date(2026, 1, 12)) == 5  # Monday to Monday


def test_a_missing_week_is_a_gap():
    # weekly Mondays with 26 January missing: spacing 5, 5, 10 business days; usual spacing 5, so 10 >= 2 x 5 is a gap
    days = [date(2026, 1, 5), date(2026, 1, 12), date(2026, 1, 19), date(2026, 2, 2)]
    assert gaps(days) == [Gap(date(2026, 1, 19), date(2026, 2, 2), 10, False)]


def test_one_missing_weekday_on_a_daily_series_is_a_likely_holiday():
    # Mon-Fri daily closes with Wednesday 7 January missing: Tuesday to Thursday is 2 business days, usual spacing 1
    days = [date(2026, 1, d) for d in (5, 6, 8, 9, 12)]
    assert gaps(days) == [Gap(date(2026, 1, 6), date(2026, 1, 8), 2, True)]
    q = price_quality({d: D(10 + i) for i, d in enumerate(days)}, today=date(2026, 1, 12))
    assert len(q.gaps) == 1 and q.issues == 0 and q.frequency == "daily"


def test_three_missing_weekdays_on_a_daily_series_are_an_issue():
    days = [date(2026, 1, d) for d in (5, 6, 12, 13, 14)]  # Wednesday to Friday missing: Tuesday to Monday is 4 business days
    assert gaps(days)[0].likely_holiday is False


def test_a_weekly_feed_is_behind_after_more_than_ten_business_days():
    # weekly spacing 5, plus 5 days' grace: 10 business days old is still fine, 11 is behind
    closes = {date(2026, 1, 5): D(10), date(2026, 1, 12): D(11)}
    assert not price_quality(closes, today=date(2026, 1, 26)).behind
    assert price_quality(closes, today=date(2026, 1, 27)).behind


def test_three_equal_closes_in_a_row_are_stale():
    days = [date(2026, 1, d) for d in (5, 6, 7, 8, 9)]
    closes = dict(zip(days, [D(9), D(10), D(10), D(10), D(11)]))
    assert stale_runs(closes) == [StaleRun(date(2026, 1, 6), date(2026, 1, 8), 3)]


def test_outlier_by_hand():
    # Ten -1% and ten +1% returns, then +50%. Median 0.01; distances 0.02 (ten), 0 (ten), 0.49; their median (MAD) 0.02.
    # Robust SD 1.4826 x 0.02 = 0.0297; the cut-off is 5 x that = 0.148 from the median, so only the +50% is flagged.
    returns = [D("-0.01")] * 10 + [D("0.01")] * 10 + [D("0.5")]
    assert robust_outliers(returns).value == [20]


def test_outliers_need_spread_and_enough_returns():
    assert robust_outliers([D("0.01")] * 30).value is None  # MAD 0: no scale to judge by
    assert robust_outliers([D("0.01"), D("0.02")]).value is None


def test_price_quality_summary():
    days = [date(2026, 1, 5), date(2026, 1, 12), date(2026, 1, 19), date(2026, 2, 2)]
    q = price_quality(dict(zip(days, [D(10), D(10), D(10), D(12)])), today=date(2026, 2, 6))
    assert (q.first, q.last, q.observations, q.frequency) == (days[0], days[-1], 4, "weekly")
    assert q.age_business_days == 4 and not q.behind  # Monday 2 Feb to Friday 6 Feb; weekly, so not late yet
    assert len(q.gaps) == 1 and len(q.stale_runs) == 1 and q.issues == 2


def test_one_missing_month_is_a_gap():
    # first-of-month closes, March 2024 missing: 1 Feb -> 1 Apr is 42 business days, usual about 22 (2x would miss it)
    days = [date(2023, m, 1) for m in range(9, 13)] + [date(2024, 1, 1), date(2024, 2, 1), date(2024, 4, 1)]
    [gap] = gaps(days)
    assert (gap.after, gap.resumes) == (date(2024, 2, 1), date(2024, 4, 1)) and not gap.likely_holiday


from financelab.core.quality import overdue  # noqa: E402


def test_overdue_monthly_series():
    # illustrative months Jan-Mar 2999: spacing 31 and 28 days, median 29.5. March is dated Mar 1, so it ends
    # 29.5 days later; due = Mar 1 + 29.5 + 2 x 29.5 + 7 = 95.5 days, i.e. June 4 (95 days) is still on time.
    months = [date(2999, 1, 1), date(2999, 2, 1), date(2999, 3, 1)]
    assert overdue(months, date(2999, 6, 4)).value == 0
    assert overdue(months, date(2999, 6, 15)).value == 10  # 106 days: 10.5 late, shown as 10 whole days


def test_overdue_daily_series_counts_from_the_last_day():
    # illustrative daily closes 1 day apart: due = last + 2 x 1 + 7 = 9 days; 12 days later is 3 days late
    days = [date(2999, 1, 1), date(2999, 1, 2), date(2999, 1, 3)]
    assert overdue(days, date(2999, 1, 12)).value == 0 and overdue(days, date(2999, 1, 15)).value == 3


def test_overdue_needs_three_observations():
    r = overdue([date(2999, 1, 1), date(2999, 2, 1)], date(2999, 6, 1))
    assert r.value is None and "need 3" in r.missing_reason
