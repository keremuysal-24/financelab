from decimal import Decimal

import pytest

from financelab.core.values import CurrencyMismatchError, Money, Provenance, Tagged, parse_decimal


def test_add_same_currency_hand_checkable():
    # 100.50 + 20.25 = 120.75 (illustrative numbers)
    assert Money(Decimal("100.50"), "USD") + Money(Decimal("20.25"), "USD") == Money(Decimal("120.75"), "USD")


def test_subtract_same_currency():
    assert Money(Decimal("10"), "EUR") - Money(Decimal("2.50"), "EUR") == Money(Decimal("7.50"), "EUR")


def test_mixing_currencies_raises():
    with pytest.raises(CurrencyMismatchError):
        Money(Decimal("1"), "USD") + Money(Decimal("1"), "EUR")


def test_float_amount_rejected():
    with pytest.raises(TypeError):
        Money(0.1, "USD")


@pytest.mark.parametrize("code", ["usd", "US", "US1", "DOLLAR"])
def test_bad_currency_code_rejected(code):
    with pytest.raises(ValueError):
        Money(Decimal("1"), code)


def test_missing_value_needs_reason():
    with pytest.raises(ValueError):
        Tagged(None, Provenance.CALCULATED)
    m = Tagged(None, Provenance.CALCULATED, missing_reason="no revenue reported for 2025")
    assert m.value is None


def test_value_with_reason_rejected():
    with pytest.raises(ValueError):
        Tagged(Decimal("1"), Provenance.ASSUMPTION, missing_reason="oops")


def test_sourced_needs_source():
    with pytest.raises(ValueError):
        Tagged(Decimal("1"), Provenance.SOURCED)
    t = Tagged(Decimal("0.08"), Provenance.ASSUMPTION)  # e.g. a user-chosen discount rate
    assert t.source is None


@pytest.mark.parametrize(("text", "expected"), [("100.50", Decimal("100.50")), (" 7 ", Decimal("7")), ("-2.5", Decimal("-2.5"))])
def test_parse_decimal_valid(text, expected):
    assert parse_decimal(text) == expected


@pytest.mark.parametrize("text", ["", "abc", "1,000", "NaN", "Infinity", "-inf"])
def test_parse_decimal_invalid_is_none(text):
    assert parse_decimal(text) is None
