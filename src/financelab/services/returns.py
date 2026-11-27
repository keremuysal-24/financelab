"""Turn raw user input into Money/Decimal, then call core. No calculations here."""

from dataclasses import dataclass
from decimal import Decimal

from financelab.core.returns import cagr, simple_return
from financelab.core.values import Money, Tagged, parse_decimal


@dataclass(frozen=True)
class ReturnsResult:
    simple_return: Tagged[Decimal]
    cagr: Tagged[Decimal]


def compute_returns(start_text: str, end_text: str, years_text: str, currency: str) -> ReturnsResult:
    """Raises ValueError with a user-readable message if an input can't be parsed."""
    parsed = {}
    for label, text in [("Start value", start_text), ("End value", end_text), ("Years", years_text)]:
        value = parse_decimal(text)
        if value is None:
            raise ValueError(f"{label}: {text!r} is not a number (use digits and '.', no commas)")
        parsed[label] = value
    start = Money(parsed["Start value"], currency)  # raises ValueError on a bad currency code
    end = Money(parsed["End value"], currency)
    return ReturnsResult(simple_return(start, end), cagr(start, end, parsed["Years"]))
