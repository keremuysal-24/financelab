from decimal import Decimal

import pytest

from financelab.services.returns import compute_returns, compute_xirr

# Illustrative inputs, not real data.


def test_hand_checkable_example():
    # 100 -> 121 over 2 years: simple return 0.21, CAGR 0.10
    r = compute_returns("100", "121", "2", "USD")
    assert r.simple_return.value == Decimal("0.21")
    assert r.cagr.value == Decimal("0.1")


def test_missing_cagr_keeps_reason():
    r = compute_returns("100", "110", "0", "USD")
    assert r.simple_return.value == Decimal("0.1")
    assert r.cagr.value is None and r.cagr.missing_reason == "holding period must be positive"


@pytest.mark.parametrize(("start", "end", "years", "ccy"), [("1,000", "1", "1", "USD"), ("1", "x", "1", "USD"), ("1", "1", "", "USD"), ("1", "1", "1", "usd")])
def test_bad_input_raises_value_error(start, end, years, ccy):
    with pytest.raises(ValueError):
        compute_returns(start, end, years, ccy)


def test_xirr_hand_checkable_example():
    # 100 in, 100 more a year later, worth 231 at year 2: 100 * 1.21 + 100 * 1.1 = 231, so 10%
    r = compute_xirr([("2021-01-01", "-100"), ("2022-01-01", "-100"), ("2023-01-01", "231")], "USD")
    assert r.value == Decimal("0.1")


@pytest.mark.parametrize(("rows", "message"), [
    ([("2021-01-01", "-100"), ("01/01/2023", "121")], "Row 2: '01/01/2023' is not a date"),
    ([("2021-01-01", "-1,000"), ("2023-01-01", "121")], "Row 1: '-1,000' is not a number"),
])
def test_xirr_bad_row_names_the_row(rows, message):
    with pytest.raises(ValueError, match=message):
        compute_xirr(rows, "USD")
