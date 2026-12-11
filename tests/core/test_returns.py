from datetime import date
from decimal import Decimal

import pytest

from financelab.core.returns import cagr, real_return, simple_return, xirr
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


# --- XIRR (money-weighted return). Illustrative cash flows; 2021 and 2022 have 365 days,
# so these dates are exactly 1 and 2 years apart under actual/365.

Y0, Y1, Y2 = date(2021, 1, 1), date(2022, 1, 1), date(2023, 1, 1)


def _q(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.000001"))


def test_xirr_single_investment_equals_cagr():
    # put in 100, get 121 back two years later: 100 = 121 / (1 + r)^2, so r = 10%, same as CAGR
    r = xirr([(Y0, usd("-100")), (Y2, usd("121"))])
    assert _q(r.value) == Decimal("0.100000")
    assert r.provenance is Provenance.CALCULATED


def test_xirr_with_a_deposit_in_between():
    # 100 in at Y0, another 100 at Y1, worth 231 at Y2. Check r = 10%: 100 * 1.21 + 100 * 1.1 = 231
    r = xirr([(Y0, usd("-100")), (Y1, usd("-100")), (Y2, usd("231"))])
    assert _q(r.value) == Decimal("0.100000")


def test_xirr_rewards_good_timing_that_cagr_ignores():
    # 100 in, falls 50% to 50; add 100 (now 150), rises 50% to 225 at Y2.
    # The holdings lost: 0.5 * 1.5 - 1 = -25% over two years. The investor still gained:
    # 100 x^2 + 100 x = 225 with x = 1 + r  ->  x = (-1 + sqrt(10)) / 2 = 1.081139  ->  r = 8.1139%
    r = xirr([(Y0, usd("-100")), (Y1, usd("-100")), (Y2, usd("225"))])
    assert _q(r.value) == Decimal("0.081139")


def test_xirr_order_of_input_does_not_matter():
    r = xirr([(Y2, usd("121")), (Y0, usd("-100"))])
    assert _q(r.value) == Decimal("0.100000")


def test_xirr_missing_cases_give_reasons_not_zero():
    assert xirr([(Y0, usd("-100"))]).missing_reason == "need at least two dated cash flows"
    assert "negative" in xirr([(Y0, usd("-100")), (Y1, usd("-50"))]).missing_reason
    assert xirr([(Y0, usd("-100")), (Y0, usd("121"))]).missing_reason == "all cash flows are on the same date"


def test_xirr_refuses_mixed_currencies():
    with pytest.raises(CurrencyMismatchError):
        xirr([(Y0, usd("-100")), (Y2, Money(Decimal("121"), "EUR"))])


def test_real_return_hand_checkable():
    # 10.25% nominal, 5% inflation: 1.1025 / 1.05 = 1.05, so 5% real (subtracting would say 5.25%)
    r = real_return(Decimal("0.1025"), Decimal("0.05"))
    assert r.value == Decimal("0.05")
    assert r.provenance is Provenance.CALCULATED


def test_real_return_deflation_raises_real_return():
    # 0% nominal, -2% inflation: 1 / 0.98 - 1 = 0.0204 (4 dp): prices fell, so the same money buys more
    assert real_return(Decimal("0"), Decimal("-0.02")).value.quantize(Decimal("0.0001")) == Decimal("0.0204")


def test_real_return_rejects_inflation_at_minus_100_percent():
    assert real_return(Decimal("0.1"), Decimal("-1")).missing_reason == "inflation must be above -100%"


# --- 52-week trading range (illustrative closes) ---

from financelab.core.returns import fifty_two_week_range  # noqa: E402

CLOSES = {date(2024, 1, 2): Decimal(5),  # over a year before the last close: outside the window
          date(2024, 6, 3): Decimal(10), date(2024, 9, 2): Decimal(8), date(2024, 12, 2): Decimal(12),
          date(2025, 3, 3): Decimal(11)}


def test_52_week_range_hand_checkable():
    r = fifty_two_week_range(CLOSES, date(2025, 3, 5), "USD").value
    assert (r.low, r.low_date) == (Money(Decimal(8), "USD"), date(2024, 9, 2))  # the 5 in Jan 2024 is too old
    assert (r.high, r.high_date) == (Money(Decimal(12), "USD"), date(2024, 12, 2))
    assert (r.start, r.end) == (date(2024, 3, 3), date(2025, 3, 3))  # one year back from the last close


def test_52_week_range_stale():
    r = fifty_two_week_range(CLOSES, date(2025, 4, 1), "USD")
    assert r.value is None and "fetch prices again" in r.missing_reason


def test_52_week_range_needs_a_full_year():
    short = {d: v for d, v in CLOSES.items() if d >= date(2024, 12, 1)}
    r = fifty_two_week_range(short, date(2025, 3, 5), "USD")
    assert r.value is None and "a full year" in r.missing_reason


def test_52_week_range_no_prices():
    assert fifty_two_week_range({}, date(2025, 3, 5), "USD").value is None


# --- TWR (time-weighted return) vs MWR. Illustrative numbers, same dates as the XIRR tests.
# Fund: +50% in year 1, -20% in year 2. Investor puts in 100 at Y0, and another 100 at Y1
# (after the good year, just before the bad one).
#   Year 1: 100 -> 150.  Deposit 100 -> 250.  Year 2: 250 * 0.8 = 200.
#   TWR = 1.5 * 0.8 - 1 = 0.20 over two years (annualised sqrt(1.2) - 1 = 9.54%): the fund's record.
#   MWR: 200 put in, 200 back -> 0%: the investor's result, hurt by adding money before the fall.

from financelab.core.returns import twr  # noqa: E402

BAD_TIMING = [(Y0, usd("0"), usd("100")), (Y1, usd("150"), usd("100")), (Y2, usd("200"), usd("0"))]


def test_twr_chains_subperiod_returns():
    r = twr(BAD_TIMING)
    assert r.value == Decimal("0.2") and r.provenance is Provenance.CALCULATED


def test_twr_and_mwr_diverge_when_money_arrives_at_a_bad_time():
    mwr = xirr([(Y0, usd("-100")), (Y1, usd("-100")), (Y2, usd("200"))])
    assert mwr.value == 0
    assert _q((1 + twr(BAD_TIMING).value).sqrt() - 1) == Decimal("0.095445")


def test_twr_equals_simple_return_without_flows_in_between():
    assert twr([(Y0, usd("0"), usd("100")), (Y2, usd("121"), usd("0"))]).value == Decimal("0.21")


def test_twr_handles_a_withdrawal():
    # 100 -> 110 (+10%); take out 60 -> 50; 50 -> 55 (+10%). TWR = 1.1 * 1.1 - 1 = 0.21
    flows = [(Y0, usd("0"), usd("100")), (Y1, usd("110"), usd("-60")), (Y2, usd("55"), usd("0"))]
    assert twr(flows).value == Decimal("0.21")


def test_twr_missing_cases_give_reasons_not_zero():
    assert twr([(Y0, usd("0"), usd("100"))]).missing_reason == "need at least two valuation dates"
    assert "empty" in twr([(Y0, usd("0"), usd("0")), (Y1, usd("10"), usd("0"))]).missing_reason
    assert "same date" in twr([(Y0, usd("0"), usd("100")), (Y0, usd("110"), usd("0"))]).missing_reason


def test_twr_refuses_mixed_currencies():
    with pytest.raises(CurrencyMismatchError):
        twr([(Y0, usd("0"), usd("100")), (Y1, Money(Decimal("110"), "EUR"), usd("0"))])


from financelab.core.returns import twr_vs_mwr  # noqa: E402


def test_twr_vs_mwr_from_one_set_of_rows():
    # BAD_TIMING above: investor flows -100 (Y0), -100 (Y1), +200 (Y2) -> MWR 0%;
    # TWR 20% over 730 days -> sqrt(1.2) - 1 = 9.54% a year; gap = 0 - 9.54% = -9.54%.
    r = twr_vs_mwr(BAD_TIMING).value
    assert r.twr_total == Decimal("0.2") and r.mwr == 0
    assert _q(r.twr) == Decimal("0.095445") and _q(r.gap) == Decimal("-0.095445")


def test_twr_vs_mwr_passes_on_the_missing_reason():
    r = twr_vs_mwr([(Y0, usd("0"), usd("100"))])
    assert r.value is None and "two valuation dates" in r.missing_reason
