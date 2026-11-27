from decimal import Decimal

import pytest

from financelab.services.valuation import compute_dcf

# Illustrative inputs, not real data. Same example as tests/core/test_valuation.py:
# FCFF 110, 121; WACC 10%; g 0%; net debt 200; 100 shares → EV 1200, equity 1000, 10 per share.


def test_hand_checkable_example_with_percent_inputs():
    r = compute_dcf("110 121", "10", "0", "200", "0", "100", "EUR", False)
    assert r.value.enterprise_value.amount == Decimal("1200")
    assert r.value.value_per_share.amount == Decimal("10")


def test_empty_forecast_is_missing_not_error():
    r = compute_dcf("", "10", "0", "200", "0", "100", "EUR", False)
    assert r.value is None and "no forecast" in r.missing_reason


@pytest.mark.parametrize("fcffs", ["110, 121", "1,000", "abc"])
def test_bad_forecast_raises_value_error(fcffs):
    with pytest.raises(ValueError, match="FCFF"):
        compute_dcf(fcffs, "10", "0", "200", "0", "100", "EUR", False)


def test_bad_currency_raises_value_error():
    with pytest.raises(ValueError):
        compute_dcf("110 121", "10", "0", "200", "0", "100", "eur", False)
