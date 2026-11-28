"""One-page quick screen for a stored company: the valuation plus returns, growth and leverage. No formulas here.

Business and balance-sheet figures come from the 10-K history as filed; the visitor's overrides only
change the valuation.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from financelab.core.company import ebit_margin, net_debt, net_debt_to_ebitda, revenue_cagr
from financelab.core.returns import PeriodReturn, period_return, simple_return
from financelab.core.valuation import ValueRange, value_range
from financelab.core.values import Money, Provenance, Tagged
from financelab.services.company_valuation import CompanyValuation, Overrides, _adjusted, value_company


@dataclass(frozen=True)
class CompanySnapshot:
    valuation: CompanyValuation
    return_1y: Tagged[PeriodReturn]  # total return: adjusted closes include dividends
    cagr_5y: Tagged[PeriodReturn]
    revenue_growth_3y: Tagged[Decimal]
    ebit_margin: Tagged[Decimal]  # latest fiscal year
    reported_net_debt: Tagged[Money]  # as filed, never the override
    net_debt_to_ebitda: Tagged[Decimal]
    value_range: Tagged[ValueRange] | None  # None when there is no sensitivity grid
    upside: Tagged[Decimal]  # value per share / price - 1


def _upside(v: CompanyValuation) -> Tagged[Decimal]:
    if v.dcf.value is None or v.price.value is None:
        return Tagged(None, Provenance.CALCULATED, missing_reason="needs a DCF value and a share price")
    return simple_return(v.price.value, v.dcf.value.value_per_share)


def company_snapshot(session: Session, ticker: str, ov: Overrides, today: date) -> CompanySnapshot:
    v = value_company(session, ticker, ov, today)
    closes = _adjusted(session, v.ticker)
    last = v.history[-1]
    return CompanySnapshot(
        valuation=v,
        return_1y=period_return(closes, today, 1),
        cagr_5y=period_return(closes, today, 5),
        revenue_growth_3y=revenue_cagr(v.history, 3),
        ebit_margin=ebit_margin(last),
        reported_net_debt=net_debt(last),
        net_debt_to_ebitda=net_debt_to_ebitda(last),
        value_range=None if v.sensitivity is None else value_range(v.sensitivity),
        upside=_upside(v),
    )
