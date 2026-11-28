"""Parse user-typed text into Decimal, with a message that names the field."""

from decimal import Decimal

from financelab.core.values import parse_decimal


def number(label: str, text: str) -> Decimal:
    value = parse_decimal(text)
    if value is None:
        raise ValueError(f"{label}: {text!r} is not a number (use digits and '.', no commas)")
    return value
