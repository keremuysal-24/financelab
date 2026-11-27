"""HTTP layer for the Next.js frontend: JSON in, call services, JSON out. No calculations here.

Numbers travel as strings ("0.21"), never JSON numbers, which browsers read as floats.
Run: .venv/bin/uvicorn financelab.api.app:app --port 8010
"""

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from financelab.core.values import Money, Tagged
from financelab.services.returns import compute_returns
from financelab.services.valuation import compute_dcf

app = FastAPI(title="FinanceLab API")


class TaggedOut(BaseModel):
    value: str | None
    display: str | None  # rounded for showing only, e.g. "21.00%"
    provenance: str
    missing_reason: str | None


def _percent(t: Tagged) -> TaggedOut:
    return TaggedOut(
        value=None if t.value is None else f"{t.value.normalize():f}",  # 0.1000… → "0.1", 100 → "100" (not "1E+2")
        display=None if t.value is None else f"{t.value:.2%}",
        provenance=str(t.provenance),
        missing_reason=t.missing_reason,
    )


class ReturnsIn(BaseModel):
    start: str
    end: str
    years: str
    currency: str


class ReturnsOut(BaseModel):
    simple_return: TaggedOut
    cagr: TaggedOut


@app.post("/api/returns")
def returns(body: ReturnsIn) -> ReturnsOut:
    try:
        r = compute_returns(body.start, body.end, body.years, body.currency)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return ReturnsOut(simple_return=_percent(r.simple_return), cagr=_percent(r.cagr))


class AmountOut(BaseModel):
    value: str
    display: str  # rounded for showing only, e.g. "1,200.00"


def _amount(m: Money) -> AmountOut:
    return AmountOut(value=f"{m.amount.normalize():f}", display=f"{m.amount:,.2f}")


class DCFIn(BaseModel):
    fcffs: str  # space-separated, year 1 first
    wacc: str  # percent
    growth: str  # percent
    net_debt: str
    minority_interest: str
    diluted_shares: str
    currency: str
    mid_year: bool = False


class DCFOut(BaseModel):
    currency: str
    provenance: str
    missing_reason: str | None
    pv_fcffs: list[AmountOut] | None = None
    terminal_value: AmountOut | None = None
    pv_terminal_value: AmountOut | None = None
    enterprise_value: AmountOut | None = None
    equity_value: AmountOut | None = None
    value_per_share: AmountOut | None = None
    terminal_share_of_ev: TaggedOut | None = None


@app.post("/api/valuation/dcf")
def valuation_dcf(body: DCFIn) -> DCFOut:
    try:
        r = compute_dcf(
            body.fcffs, body.wacc, body.growth, body.net_debt, body.minority_interest,
            body.diluted_shares, body.currency, body.mid_year,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    out = DCFOut(currency=body.currency, provenance=str(r.provenance), missing_reason=r.missing_reason)
    if (d := r.value) is None:
        return out
    return out.model_copy(update=dict(
        pv_fcffs=[_amount(m) for m in d.pv_fcffs],
        terminal_value=_amount(d.terminal_value),
        pv_terminal_value=_amount(d.pv_terminal_value),
        enterprise_value=_amount(d.enterprise_value),
        equity_value=_amount(d.equity_value),
        value_per_share=_amount(d.value_per_share),
        terminal_share_of_ev=_percent(Tagged(d.terminal_share_of_ev, r.provenance)),
    ))
