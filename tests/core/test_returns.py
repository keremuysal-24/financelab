from decimal import Decimal

import pytest

from financelab.core.returns import cagr, simple_return
from financelab.core.values import CurrencyMismatchError, Money, Provenance

# All values below are illustrative, not real market data.


def usd(x: str) -> Money:
    return Money(Decimal(x), "USD")


def test_simple_return_hand_checkable():
    # (110 - 100) / 100 = 0.10
    r = simple_return(usd("100"), usd("110"))
    assert r.value == Decimal("0.10")
    assert r.provenance is Provenance.CALCULATED


def test_simple_return_loss():
    # (75 - 100) / 100 = -0.25
    assert simple_return(usd("100"), usd("75")).value == Decimal("-0.25")


def test_cagr_hand_checkable():
    # 100 -> 121 over 2 years: sqrt(1.21) - 1 = 0.10, since 100 * 1.1 * 1.1 = 121
    assert cagr(usd("100"), usd("121"), Decimal("2")).value == Decimal("0.1")


def test_cagr_below_arithmetic_mean_after_volatile_path():
    # +50% then -50%: 100 -> 150 -> 75. Arithmetic mean of the yearly returns is 0%,
    # but the money shrank: CAGR = sqrt(75 / 100) - 1 = sqrt(0.75) - 1 = -0.1340 (4 dp).
    r = cagr(usd("100"), usd("75"), Decimal("2"))
    assert r.value.quantize(Decimal("0.0001")) == Decimal("-0.1340")
    assert simple_return(usd("100"), usd("75")).value == Decimal("-0.25")


def test_cagr_one_year_equals_simple_return():
    assert cagr(usd("100"), usd("110"), Decimal("1")).value == simple_return(usd("100"), usd("110")).value


def test_cagr_total_loss_is_minus_100_percent():
    assert cagr(usd("100"), usd("0"), Decimal("3")).value == Decimal("-1")


@pytest.mark.parametrize(
    ("start", "end", "years", "reason"),
    [
        ("0", "110", "1", "start value must be positive"),
        ("100", "110", "0", "holding period must be positive"),
        ("100", "-5", "1", "end value is negative"),
    ],
)
def test_cagr_missing_with_reason(start, end, years, reason):
    r = cagr(usd(start), usd(end), Decimal(years))
    assert r.value is None
    assert r.missing_reason == reason


def test_simple_return_zero_start_is_missing_not_zero():
    r = simple_return(usd("0"), usd("10"))
    assert r.value is None and r.missing_reason


def test_mixed_currencies_raise():
    with pytest.raises(CurrencyMismatchError):
        simple_return(usd("100"), Money(Decimal("110"), "EUR"))
    with pytest.raises(CurrencyMismatchError):
        cagr(usd("100"), Money(Decimal("110"), "EUR"), Decimal("1"))


# --- trailing returns from a dated price series (illustrative prices) ---

from datetime import date  # noqa: E402

from financelab.core.returns import period_return, years_before  # noqa: E402


def test_years_before_leap_day():
    assert years_before(date(2024, 2, 29), 1) == date(2023, 2, 28)


def test_period_return_hand_example():
    # 100 -> 200 over exactly 1461 days = 4 years: simple 100%, CAGR 2**(1/4) - 1 = 18.92%
    s = {date(2021, 1, 1): Decimal("100"), date(2025, 1, 1): Decimal("200"), date(2025, 1, 3): Decimal("999")}
    r = period_return(s, date(2025, 1, 2), 4).value
    assert (r.start_date, r.end_date, r.simple) == (date(2021, 1, 1), date(2025, 1, 1), Decimal("1"))
    assert abs(r.cagr - Decimal("0.189207")) < Decimal("0.000001")


def test_period_return_short_history():
    r = period_return({date(2024, 6, 7): Decimal("10"), date(2025, 1, 3): Decimal("12")}, date(2025, 1, 3), 5)
    assert r.value is None and "2024-06-07" in r.missing_reason


def test_period_return_no_prices():
    r = period_return({}, date(2025, 1, 3), 1)
    assert r.value is None and r.missing_reason


def test_period_return_anchors_on_last_close():
    # last close 2025-08-25, a year before it is 2024-08-25: no close that early -> missing, not a 238-day "1-year" return
    s = {date(2024, 12, 30): Decimal("100"), date(2025, 8, 25): Decimal("120")}
    r = period_return(s, date(2025, 8, 30), 1)
    assert r.value is None and "price history starts 2024-12-30" in r.missing_reason


def test_period_return_stale_series():
    s = {date(2024, 1, 1): Decimal("100"), date(2025, 1, 6): Decimal("120")}
    r = period_return(s, date(2026, 1, 5), 1)
    assert r.value is None and "latest close is 2025-01-06" in r.missing_reason
