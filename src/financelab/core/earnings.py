"""Quality of earnings: from reported to normalised EBITDA, the core of a financial due diligence report. Pure functions.

Normalised EBITDA = reported EBITDA + sum of adjustments.
An adjustment is signed: + adds back a cost that won't recur (restructuring, owner pay above market),
- removes income that won't recur (gain on an asset sale). Adjustments are judgment, so tag them
ESTIMATED or ASSUMPTION, never SOURCED. A deal priced at a multiple of EBITDA moves by
adjustment x multiple, which is why each line is argued over.

Net working capital peg: the normal NWC a buyer expects to be left in the business.
NWC = trade receivables + inventory - trade payables (cash and debt-like items sit in net debt, not here).
Peg = average of the last n month-end NWC figures (usually 12, to even out seasonality).
Completion adjustment = NWC at closing - peg: + buyer pays more, - buyer pays less, euro for euro.
"""

from dataclasses import dataclass

from financelab.core.values import Money, Provenance, Tagged


@dataclass(frozen=True)
class Adjustment:
    label: str
    amount: Tagged[Money]  # signed effect on EBITDA


@dataclass(frozen=True)
class NormalisedEbitda:
    reported: Tagged[Money]
    adjustments: list[Adjustment]
    total_adjustments: Money | None  # None when any adjustment is missing
    normalised: Tagged[Money]


def normalised_ebitda(reported: Tagged[Money], adjustments: list[Adjustment]) -> NormalisedEbitda:
    """Reported EBITDA plus every adjustment. Missing if the reported figure or any adjustment is missing."""
    missing = [a.label for a in adjustments if a.amount.value is None]
    total = None
    if reported.value is not None and not missing:
        total = Money(reported.value.amount * 0, reported.value.currency)  # zero in the reported currency
        for a in adjustments:
            total = total + a.amount.value  # Money + raises on a currency mix
    if reported.value is None:
        normalised = Tagged(None, Provenance.CALCULATED, missing_reason=f"reported EBITDA missing: {reported.missing_reason}")
    elif missing:
        normalised = Tagged(None, Provenance.CALCULATED, missing_reason=f"adjustment amount missing: {', '.join(missing)}")
    else:
        normalised = Tagged(reported.value + total, Provenance.CALCULATED)
    return NormalisedEbitda(reported, adjustments, total, normalised)


def nwc_peg(month_ends: list[Tagged[Money]]) -> Tagged[Money]:
    """Average month-end NWC. Missing if there are no months or any month is missing."""
    if not month_ends:
        return Tagged(None, Provenance.CALCULATED, missing_reason="no month-end NWC given")
    missing = [f"month {i}: {m.missing_reason}" for i, m in enumerate(month_ends, 1) if m.value is None]
    if missing:
        return Tagged(None, Provenance.CALCULATED, missing_reason="NWC missing for " + "; ".join(missing))
    total = month_ends[0].value
    for m in month_ends[1:]:
        total = total + m.value  # Money + raises on a currency mix
    return Tagged(Money(total.amount / len(month_ends), total.currency), Provenance.CALCULATED)


def completion_adjustment(closing_nwc: Money, peg: Money) -> Money:
    """Price change at completion: closing NWC - peg. Positive means the buyer pays more."""
    return closing_nwc - peg
