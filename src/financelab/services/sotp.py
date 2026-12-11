"""Sum of the parts: segment values typed in by the user, plus the company's own equity bridge. Formulas in core.

Segment EBITDA is not in the standard XBRL tags, so each segment's metric and multiple are the user's inputs
(ASSUMPTION), typed in millions of the reporting currency. The bridge comes from value_company, as for the DCF.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from financelab.core.company import net_debt_lines
from financelab.core.returns import simple_return
from financelab.core.valuation import BridgeLine, Segment, SOTPResult, claim, sotp
from financelab.core.values import Money, Provenance, Tagged
from financelab.services.company_valuation import Overrides, value_company
from financelab.services.parsing import number


@dataclass(frozen=True)
class SOTP:
    ticker: str
    name: str
    currency: str
    as_of: date
    segments: list[Segment]  # all ASSUMPTION: your inputs
    result: Tagged[SOTPResult]
    price: Tagged[Money]
    upside: Tagged[Decimal]  # SOTP value per share / price - 1


def parse_segments(rows: list[dict[str, str]], currency: str) -> list[Segment]:
    """Rows of {name, ebitda (millions), multiple} as typed; blank rows are skipped. Raises ValueError on bad input."""
    out = []
    for i, r in enumerate(rows, start=1):
        name = (r.get("name") or "").strip() or f"Segment {i}"
        if not (r.get("ebitda") or "").strip() and not (r.get("multiple") or "").strip():
            continue
        out.append(Segment(name, Money(number(f"{name} EBITDA", r.get("ebitda") or "") * 1_000_000, currency),
                           number(f"{name} multiple", r.get("multiple") or "")))
    return out


def value_sotp(session: Session, ticker: str, rows: list[dict[str, str]], ov: Overrides, today: date) -> SOTP:
    """Raises LookupError if the company isn't stored, ValueError on bad segment input."""
    v = value_company(session, ticker, ov, today)
    segments = parse_segments(rows, v.currency)
    debt = [claim("net_debt", v.net_debt)] if ov.net_debt is not None else net_debt_lines(v.history[-1])
    lines = debt + [claim("minority_interest", v.minority_interest), BridgeLine("associates", v.associates)]
    shares = v.diluted_shares
    result = sotp(segments, lines, shares.value) if shares.value is not None else Tagged(
        None, Provenance.CALCULATED, missing_reason=f"diluted shares: {shares.missing_reason}")
    if result.value is None or v.price.value is None:
        upside = Tagged(None, Provenance.CALCULATED, missing_reason=result.missing_reason or v.price.missing_reason)
    else:
        upside = simple_return(v.price.value, result.value.bridge.value_per_share)
    return SOTP(v.ticker, v.name, v.currency, today, segments, result, v.price, upside)
