"""Turn raw user input into Money/Decimal, then call core. No calculations here."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from financelab.core.returns import TwrVsMwr, cagr, real_return, simple_return, twr_vs_mwr, xirr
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


def compute_xirr(rows: list[tuple[str, str]], currency: str) -> Tagged[Decimal]:
    """rows are (ISO date, amount) as typed; money in is negative, money out positive.

    Raises ValueError with a user-readable message naming the row that can't be parsed.
    """
    flows = []
    for n, (date_text, amount_text) in enumerate(rows, start=1):
        try:
            d = date.fromisoformat(date_text.strip())
        except ValueError:
            raise ValueError(f"Row {n}: {date_text!r} is not a date (use YYYY-MM-DD)") from None
        amount = parse_decimal(amount_text)
        if amount is None:
            raise ValueError(f"Row {n}: {amount_text!r} is not a number (use digits and '.', no commas)")
        flows.append((d, Money(amount, currency)))  # raises ValueError on a bad currency code
    return xirr(flows)


def compute_real_return(nominal_pct: str, inflation_pct: str) -> Tagged[Decimal]:
    """Both typed as percentages over the same period ("10.25" = 10.25%).

    Raises ValueError with a user-readable message if an input can't be parsed.
    """
    rates = []
    for label, text in [("Nominal return", nominal_pct), ("Inflation", inflation_pct)]:
        value = parse_decimal(text)
        if value is None:
            raise ValueError(f"{label}: {text!r} is not a number (use digits and '.', no commas)")
        rates.append(value / 100)
    return real_return(*rates)


def compute_twr_vs_mwr(rows: list[tuple[str, str, str]], currency: str) -> Tagged[TwrVsMwr]:
    """rows are (ISO date, value just before that day's flow, flow) as typed; money added is positive.

    Raises ValueError with a user-readable message naming the row that can't be parsed.
    """
    points = []
    for n, (date_text, value_text, flow_text) in enumerate(rows, start=1):
        try:
            d = date.fromisoformat(date_text.strip())
        except ValueError:
            raise ValueError(f"Row {n}: {date_text!r} is not a date (use YYYY-MM-DD)") from None
        amounts = []
        for label, text in [("value", value_text), ("flow", flow_text or "0")]:
            amount = parse_decimal(text)
            if amount is None:
                raise ValueError(f"Row {n}: {label} {text!r} is not a number (use digits and '.', no commas)")
            amounts.append(Money(amount, currency))  # raises ValueError on a bad currency code
        points.append((d, *amounts))
    return twr_vs_mwr(points)
