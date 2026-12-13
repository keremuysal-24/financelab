"""Quality of earnings from typed inputs: normalised EBITDA and the NWC peg. Formulas in core.earnings.

Everything here is typed by the user from the target's accounts. The reported EBITDA and month-end NWC
are tagged SOURCED with the source the user names; adjustments and the closing NWC estimate are their judgment.
A blank field among filled ones stays missing (with a reason) rather than being dropped or read as 0.
"""

from dataclasses import dataclass

from financelab.core.earnings import Adjustment, NormalisedEbitda, completion_adjustment, normalised_ebitda, nwc_peg
from financelab.core.values import Money, Provenance, Tagged
from financelab.services.parsing import number


@dataclass(frozen=True)
class QualityOfEarnings:
    ebitda: NormalisedEbitda
    months: list[Tagged[Money]]
    peg: Tagged[Money]
    closing_nwc: Tagged[Money]
    completion_adjustment: Tagged[Money]  # closing NWC - peg: + buyer pays more


def _typed(label: str, text: str, currency: str, provenance: Provenance, source: str | None) -> Tagged[Money]:
    if not text.strip():
        return Tagged(None, provenance, source=source, missing_reason=f"{label} left blank")
    return Tagged(Money(number(label, text), currency), provenance, source=source)


def compute_qoe(reported: str, adjustments: list[dict[str, str]], months: list[str], closing_nwc: str,
                currency: str, source: str) -> QualityOfEarnings:
    """Raises ValueError on text that isn't a number or a bad currency code."""
    source = source.strip() or "typed by user"
    rows = [a for a in adjustments if (a.get("label") or "").strip() or (a.get("amount") or "").strip()]
    adj = [Adjustment((a.get("label") or "").strip() or f"Adjustment {i}",
                      _typed(f"Adjustment {i}", a.get("amount") or "", currency, Provenance.ESTIMATED, None))
           for i, a in enumerate(rows, 1)]
    ebitda = normalised_ebitda(_typed("Reported EBITDA", reported, currency, Provenance.SOURCED, source), adj)
    # all twelve blank = no NWC section; some blank = those months are missing
    month_ends = [] if not any(m.strip() for m in months) else [
        _typed(f"Month {i}", m, currency, Provenance.SOURCED, source) for i, m in enumerate(months, 1)]
    peg = nwc_peg(month_ends)
    closing = _typed("Closing NWC", closing_nwc, currency, Provenance.ESTIMATED, None)
    if peg.value is None or closing.value is None:
        adjust = Tagged(None, Provenance.CALCULATED, missing_reason=peg.missing_reason or closing.missing_reason)
    else:
        adjust = Tagged(completion_adjustment(closing.value, peg.value), Provenance.CALCULATED)
    return QualityOfEarnings(ebitda, month_ends, peg, closing, adjust)
