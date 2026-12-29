"""Credit view of a stored company: leverage, cover and covenant headroom. Formulas in core.credit.

Figures come from the annual reports; the user may replace the latest year's EBITDA, net debt or interest
(needed when a report lacks one). Covenant limits are never in the filings, so they are always typed.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from financelab.core.company import YearFigures, net_debt
from financelab.core.credit import CovenantTest, cover, cover_covenant, debt_room, leverage, leverage_covenant, tighter
from financelab.core.values import Money, Provenance, Tagged
from financelab.services.company_valuation import company_history, find_company
from financelab.services.parsing import number


@dataclass(frozen=True)
class CreditYear:
    period_end: date
    ebit: Tagged[Money]
    d_and_a: Tagged[Money]
    ebitda: Tagged[Money]
    net_debt: Tagged[Money]
    interest: Tagged[Money]
    net_debt_to_ebitda: Tagged[Decimal]
    ebitda_cover: Tagged[Decimal]
    ebit_cover: Tagged[Decimal]


@dataclass(frozen=True)
class CreditReport:
    ticker: str
    name: str
    currency: str
    years: list[CreditYear]  # oldest first; the covenants are tested on the last
    max_leverage: Tagged[Decimal]
    min_cover: Tagged[Decimal]
    leverage_test: CovenantTest | None  # None when no limit was typed
    cover_test: CovenantTest | None
    tighter: str | None  # "leverage" or "cover", only when both are tested
    debt_room: Tagged[Money] | None


def _typed(label: str, text: str | None) -> Tagged[Decimal] | None:
    if not (text or "").strip():
        return None
    return Tagged(number(label, text), Provenance.ASSUMPTION, source="your input")


def _typed_amount(label: str, text: str | None, currency: str) -> Tagged[Money] | None:
    """Amounts are typed in millions of the reporting currency, as the page shows them."""
    t = _typed(label, text)
    return None if t is None else Tagged(Money(t.value * 1_000_000, currency), t.provenance, source=t.source)


def _limit(label: str, text: str | None) -> Tagged[Decimal]:
    t = _typed(label, text)
    if t is None:
        return Tagged(None, Provenance.ASSUMPTION, missing_reason=f"no {label.lower()} typed")
    if t.value <= 0:
        raise ValueError(f"{label}: must be above 0")
    return t


def _money(y: YearFigures, item: str) -> Tagged[Money]:
    t = y[item]
    return t if t.value is None else Tagged(Money(t.value, y.currency), t.provenance, source=t.source)


def _ebitda(ebit: Tagged[Money], d_and_a: Tagged[Money]) -> Tagged[Money]:
    for name, t in (("EBIT", ebit), ("D&A", d_and_a)):
        if t.value is None:
            return Tagged(None, Provenance.CALCULATED, missing_reason=f"{name}: {t.missing_reason}; enter EBITDA yourself")
    return Tagged(ebit.value + d_and_a.value, Provenance.CALCULATED, source="EBIT + D&A")


def _year(y: YearFigures, typed: dict[str, Tagged[Money] | None]) -> CreditYear:
    ebit, d_and_a = _money(y, "ebit"), _money(y, "d_and_a")
    ebitda = typed.get("ebitda") or _ebitda(ebit, d_and_a)
    nd = typed.get("net_debt") or net_debt(y)
    interest = typed.get("interest") or _money(y, "interest_expense")
    return CreditYear(y.period_end, ebit, d_and_a, ebitda, nd, interest, leverage(nd, ebitda), cover(ebitda, interest),
                      cover(ebit, interest))


def credit_report(session: Session, ticker: str, text: dict[str, str | None]) -> CreditReport:
    """`text`: ebitda, net_debt, interest (latest year, millions), max_leverage, min_cover; blank = no input."""
    company = find_company(session, ticker)
    if company is None:
        raise LookupError(f"no data for {ticker.strip().upper()}; fetch it first")
    hist = company_history(session, company)
    if not hist:
        raise LookupError(f"no annual figures stored for {company.ticker}; fetch it again")
    typed = {key: _typed_amount(label, text.get(key), company.currency)
             for key, label in (("ebitda", "EBITDA"), ("net_debt", "Net debt"), ("interest", "Interest expense"))}
    if typed["interest"] and typed["interest"].value.amount < 0:
        raise ValueError("Interest expense: type it as a positive number")
    max_leverage, min_cover = _limit("Maximum leverage", text.get("max_leverage")), _limit("Minimum cover", text.get("min_cover"))
    years = [_year(y, {}) for y in hist[:-1]] + [_year(hist[-1], typed)]
    last = years[-1]
    lev = room = cov = None
    if max_leverage.value is not None:
        lev = leverage_covenant(last.net_debt, last.ebitda, max_leverage.value)
        room = debt_room(last.net_debt, last.ebitda, max_leverage.value)
    if min_cover.value is not None:
        cov = cover_covenant(last.ebitda, last.interest, min_cover.value)
    return CreditReport(company.ticker, company.name, company.currency, years, max_leverage, min_cover, lev, cov,
                        tighter(lev, cov) if lev and cov else None, room)
