"""Turn typed LBO inputs into Decimal, then call core.lbo. Every input is the user's assumption."""

from dataclasses import dataclass
from decimal import Decimal

from financelab.core.lbo import MULTIPLE_STEPS, LboInputs, LboResult, lbo, lbo_sensitivity
from financelab.core.values import Money, Tagged
from financelab.services.parsing import number


@dataclass(frozen=True)
class LboOut:
    result: Tagged[LboResult]
    irr_grid: list[list[Tagged[Decimal]]]  # IRR, entry multiple (rows) x exit multiple (columns)
    entry_multiples: list[Decimal]
    exit_multiples: list[Decimal]


def parse_lbo_inputs(text: dict[str, str], currency: str) -> LboInputs:
    """Multiples typed as "10" (10x); rates and growth in percent; years a whole number. Raises ValueError on bad input."""
    years = number("Holding period", text["years"])
    if years != years.to_integral_value() or not 1 <= years <= 15:
        raise ValueError("Holding period: a whole number of years from 1 to 15")
    pct = lambda label, key: number(label, text[key]) / 100  # noqa: E731
    return LboInputs(
        entry_ebitda=Money(number("Entry EBITDA", text["entry_ebitda"]), currency),
        entry_multiple=number("Entry multiple", text["entry_multiple"]),
        leverage=number("Leverage", text["leverage"]),
        interest_rate=pct("Interest rate", "interest_rate"),
        ebitda_growth=pct("EBITDA growth", "ebitda_growth"),
        cash_conversion=pct("Cash conversion", "cash_conversion"),
        tax_rate=pct("Tax rate", "tax_rate"),
        exit_multiple=number("Exit multiple", text["exit_multiple"]),
        years=int(years),
        # blank = no cap; 24.5 = the Dutch earnings-stripping rule
        interest_cap=pct("Interest deduction cap", "interest_cap") if text.get("interest_cap", "").strip() else None,
    )


def compute_lbo(text: dict[str, str], currency: str) -> LboOut:
    i = parse_lbo_inputs(text, currency)
    return LboOut(lbo(i), lbo_sensitivity(i), [i.entry_multiple + d for d in MULTIPLE_STEPS],
                  [i.exit_multiple + d for d in MULTIPLE_STEPS])
