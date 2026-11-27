from decimal import Decimal

import pytest

from financelab.services.returns import compute_returns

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
