"""Illustrative rates: a 110-dollar close at 1.10 dollars per euro is 100 euros."""

from datetime import date
from decimal import Decimal as D

from financelab.core.fx import convert, usd_to_eur

MON, THU, FRI = date(2026, 3, 2), date(2026, 3, 5), date(2026, 3, 6)


def test_daily_close_uses_the_same_days_rate():
    assert usd_to_eur({MON: D(110)}, {MON: D("1.10")}) == {MON: D(100)}


def test_weekly_bar_uses_the_last_rate_of_its_week():
    rates = {MON: D("1.00"), THU: D("1.25"), FRI: D("1.10")}
    assert usd_to_eur({MON: D(110)}, rates, period_days=5) == {MON: D(100)}  # Friday's 1.10, not Monday's
    del rates[FRI]  # Friday a holiday: Thursday's rate
    assert usd_to_eur({MON: D(110)}, rates, period_days=5) == {MON: D("88")}


def test_a_period_without_a_rate_is_dropped_not_filled():
    assert usd_to_eur({MON: D(110)}, {date(2026, 2, 27): D("1.10")}, period_days=5) == {}


def test_convert_through_the_euro():
    rates = {"USD": D("1.10"), "GBP": D("0.85")}  # illustrative
    assert convert(D(10), "EUR", "GBP", rates) == D("8.50")
    assert convert(D(11), "USD", "EUR", rates) == D(10)
    assert convert(D(11), "USD", "GBP", rates) == D("8.50")  # 11 / 1.10 * 0.85
    assert convert(D(10), "EUR", "EUR", {}) == D(10)
