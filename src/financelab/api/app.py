"""HTTP layer for the Next.js frontend: JSON in, call services, JSON out. No calculations here.

Numbers travel as strings ("0.21"), never JSON numbers, which browsers read as floats.
Run: .venv/bin/uvicorn financelab.api.app:app --port 8010
"""

import base64
from typing import Literal
import dataclasses
import os
from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from functools import cache
from io import BytesIO

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.exc import UnboundExecutionError
from sqlalchemy.orm import Session, sessionmaker

from financelab.core.valuation import GROWTH_STEPS, WACC_STEPS
from financelab.core.values import Money, Tagged
from financelab.db.session import get_sessionmaker
from financelab.reports.credit_workbook import credit_workbook
from financelab.reports.dcf_workbook import dcf_workbook
from financelab.reports.scenarios_workbook import scenarios_workbook
from financelab.reports.football_field_workbook import football_field_workbook
from financelab.reports.risk_workbook import risk_workbook
from financelab.reports.portfolio_report_workbook import portfolio_report_workbook
from financelab.core.attribution import brinson
from financelab.core.stress import stress
from financelab.reports.cpb_forecasts_workbook import cpb_forecasts_workbook
from financelab.services.macro_memo import macro_memo
from financelab.ingestion.cpb import LICENCE as CPB_LICENCE
from financelab.services.company_snapshot import company_snapshot
from financelab.services.comps import compute_comps
from financelab.services.credit import CreditReport, credit_report
from financelab.services.data_quality import data_inventory, price_quality_report, recent_imports
from financelab.services.factors import factor_regression
from financelab.services.bonds import price_bond
from financelab.services.hedging import hedge_report
from financelab.services.housing import dutch_house_prices
from financelab.services.football_field import football_field
from financelab.services.peer_sets import peer_sets
from financelab.services.attribution import compute_attribution, parse_attribution
from financelab.services.pension import compute_stress, parse_stress
from financelab.services.sotp import value_sotp
from financelab.services.earnings import compute_qoe
from financelab.services.company_valuation import fetch_company, overrides_from_text, value_company
from financelab.services.macro import (
    dutch_inflation, dutch_period_inflation, euro_real_policy_rate, euro_yield_curve, nl_vs_euro_area,
    taylor_vs_ecb, real_long_rates, debt_dynamics, cpb_forecast_accuracy, term_spread_history, CURVE_SOURCE,
)
from financelab.core.lbo import lbo
from financelab.reports.comps_workbook import comps_workbook
from financelab.reports.funding_workbook import funding_workbook
from financelab.reports.lbo_workbook import lbo_workbook
from financelab.services.lbo import compute_lbo, parse_lbo_inputs
from financelab.services.parsing import number
from financelab.services.pension import compute_funding, compute_funding_on_curve, funding_curve_risk, funding_export
from financelab.services.rebalance import compute_rebalance
from financelab.services.scenarios import dcf_scenarios
from financelab.core.spending import Rule
from financelab.reports.spending_workbook import spending_workbook
from financelab.services.spending import (
    MAX_STATEMENT_BYTES, analyze_statement, statement_rows, suggest_with_kvk,
)
from financelab.services.tracking import tracking_report
from financelab.services.risk import frontier, minimum_variance, risk_export, risk_metrics, rolling_risk
from financelab.services.returns import compute_real_return, compute_returns, compute_twr_vs_mwr, compute_xirr
from financelab.services.valuation import compute_dcf

app = FastAPI(title="FinanceLab API")


@app.exception_handler(UnboundExecutionError)
def _no_database(request: Request, exc: UnboundExecutionError) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": "No database configured: set DATABASE_URL (see .env.example)"})


class TaggedOut(BaseModel):
    value: str | None
    display: str | None  # rounded for showing only, e.g. "21.00%"
    provenance: str
    missing_reason: str | None


def _percent(t: Tagged) -> TaggedOut:
    if t.value is not None and t.value.is_zero():
        t = dataclasses.replace(t, value=t.value.copy_abs())  # -0E-10 from bisection would show as "-0.00%"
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


class CashFlowIn(BaseModel):
    date: str  # YYYY-MM-DD
    amount: str  # money in negative, money out positive


class XirrIn(BaseModel):
    flows: list[CashFlowIn]
    currency: str


class XirrOut(BaseModel):
    xirr: TaggedOut


@app.post("/api/returns/xirr")
def returns_xirr(body: XirrIn) -> XirrOut:
    try:
        r = compute_xirr([(f.date, f.amount) for f in body.flows], body.currency)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return XirrOut(xirr=_percent(r))


class ValuationIn(BaseModel):
    date: str  # YYYY-MM-DD
    value: str  # portfolio value just before that day's flow
    flow: str = "0"  # money added positive, withdrawn negative (the portfolio's view)


class TwrVsMwrIn(BaseModel):
    rows: list[ValuationIn]
    currency: str


class TwrVsMwrOut(BaseModel):
    twr_total: TaggedOut
    twr: TaggedOut
    mwr: TaggedOut
    gap: TaggedOut


@app.post("/api/returns/twr-vs-mwr")
def returns_twr_vs_mwr(body: TwrVsMwrIn) -> TwrVsMwrOut:
    try:
        r = compute_twr_vs_mwr([(x.date, x.value, x.flow) for x in body.rows], body.currency)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    fields = ("twr_total", "twr", "mwr", "gap")
    if r.value is None:
        return TwrVsMwrOut(**{f: _percent(Tagged(None, r.provenance, missing_reason=r.missing_reason)) for f in fields})
    return TwrVsMwrOut(**{f: _percent(Tagged(getattr(r.value, f), r.provenance)) for f in fields})


class RealReturnIn(BaseModel):
    nominal: str  # percent, e.g. "10.25"
    inflation: str  # percent, same period as nominal


class RealReturnOut(BaseModel):
    real_return: TaggedOut


@app.post("/api/returns/real")
def returns_real(body: RealReturnIn) -> RealReturnOut:
    try:
        r = compute_real_return(body.nominal, body.inflation)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return RealReturnOut(real_return=_percent(r))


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


class LboIn(BaseModel):
    entry_ebitda: str
    entry_multiple: str  # x EBITDA
    leverage: str  # net debt / EBITDA at entry
    interest_rate: str  # percent
    ebitda_growth: str  # percent per year
    cash_conversion: str  # percent of EBITDA
    tax_rate: str  # percent
    exit_multiple: str  # x EBITDA
    years: str
    interest_cap: str = ""  # percent of EBITDA; blank = all interest deductible
    currency: str = "EUR"


@app.post("/api/valuation/lbo")
def valuation_lbo(body: LboIn) -> dict:
    """A simple LBO on typed assumptions: year-by-year debt paydown, MOIC, IRR, value-creation bridge, IRR grid."""
    try:
        return _jsonable(compute_lbo(body.model_dump(exclude={"currency"}), body.currency))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


class QoeIn(BaseModel):
    reported_ebitda: str = ""
    adjustments: list[dict[str, str]] = Field(default_factory=list)  # {label, amount}: + adds back a cost
    months: list[str] = Field(default_factory=list)  # month-end NWC, oldest first
    closing_nwc: str = ""
    source: str = ""  # where the reported figures come from
    currency: str = "EUR"


@app.post("/api/valuation/qoe")
def valuation_qoe(body: QoeIn) -> dict:
    """Quality of earnings: reported to normalised EBITDA, the NWC peg and the completion adjustment."""
    try:
        return _jsonable(compute_qoe(body.reported_ebitda, body.adjustments, body.months, body.closing_nwc,
                                     body.currency, body.source))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@app.post("/api/valuation/lbo.xlsx")
def valuation_lbo_xlsx(body: LboIn) -> Response:
    """The same LBO as an Excel model with live formulas: inputs, debt schedule, bridge, checks, IRR grid."""
    try:
        i = parse_lbo_inputs(body.model_dump(exclude={"currency"}), body.currency)  # Money rejects a bad currency code
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    r = lbo(i)
    if r.value is None:
        raise HTTPException(status_code=409, detail=f"no LBO to export: {r.missing_reason}")
    buf = BytesIO()
    lbo_workbook(i, r.value).save(buf)
    return Response(buf.getvalue(), media_type=XLSX, headers={"Content-Disposition": 'attachment; filename="lbo-model.xlsx"'})


# --- company valuation -------------------------------------------------------


@cache
def _sessions():
    # No DATABASE_URL: an unbound session, so endpoints that never query (a typed yield) still work;
    # the first query raises UnboundExecutionError, answered as a 503 below.
    if not os.environ.get("DATABASE_URL"):
        return sessionmaker()
    return get_sessionmaker()  # one engine per process, not per request


# scope="function" at each use: commit before the response is sent, so the next request sees the data.
def get_session() -> Iterator[Session]:
    """One transaction per request: committed if the endpoint succeeds, rolled back if it raises."""
    with _sessions().begin() as session:
        yield session


# Rates get a percent display, beta three decimals, everything else money-style.
RATE_KEYS = {"figure", "breakeven", "nominal", "nl_nominal", "euro_area_nominal", "nl_real", "euro_area_real", "rule_high", "rule_rate_high", "neutral_rate_high", "target_return", "weights", "mean_return", "allocation", "selection", "interaction", "effect", "portfolio_return", "benchmark_return", "erp", "terminal_growth", "start_growth", "ebit_margin", "tax_rate", "d_and_a_pct", "capex_pct",
             "nwc_pct_of_change", "risk_free", "country_risk_premium", "cost_of_equity", "cost_of_debt", "wacc", "r_squared",
             "terminal_share_of_ev", "revenue_growth_3y", "upside", "simple", "cagr", "implied_growth", "implied_wacc", "policy_rate", "expected_inflation", "real_rate", "spot", "inflation", "inflation_target", "neutral_rate", "output_gap", "rule", "rule_rate", "actual", "actual_rate", "debt_ratio", "interest_rate", "growth", "primary_balance", "stabilising_balance", "volatility", "depth", "var", "expected_shortfall", "confidence", "weight", "portfolio_volatility", "irr", "irr_grid", "move", "funding_ratio", "hedge_ratio", "tracking_error", "active_return", "target", "turnover", "cumulative", "annualised", "currency_effect", "hedge_carry", "savings_rate", "categorised_share", "fixed_share", "ours", "real", "ytm", "price_change", "duration_only", "with_convexity", "share", "value_change", "estimate", "headroom"}
BETA_KEYS = {"beta", "beta_used", "convexity", "dv01", "correlation"}  # three decimals
PLAIN_KEYS = {"price_per_100", "repriced"}  # bare Decimals shown money-style, 2 decimals
YEAR_KEYS = {"liability_duration", "macaulay", "modified", "key_rate_duration", "total_duration"}  # durations: 12.3456 -> "12.35 years"
BP_KEYS = {"slope_10y_2y", "actual_minus_rule", "rate_shock"}  # spreads in basis points: 0.0052 -> "+52 bp"
PP_KEYS = {"gap": 1, "r_minus_g": 2, "change": 2, "snowball": 2, "stock_flow": 2, "error_first": 1, "error_latest": 1, "naive_error": 1,
           "mean_error": 2, "mean_absolute_error": 2, "rmse": 2, "drift": 1, "band": 1, "funding_change": 2}  # percentage points, to n decimals
ONE_DP_KEYS = {"nl", "euro_area", "forecast", "outcome_first", "outcome_latest", "naive", "published"}  # Eurostat publishes rates to 0.1 point: 0.03 -> "3.0%"
MULTIPLE_KEYS = {"net_debt_to_ebitda", "ev_ebitda", "ev_ebit", "pe", "moic", "ev_ebitda_ifrs16", "ebitda_cover", "ebit_cover", "max_leverage", "min_cover",
                 "low", "q1", "median", "q3", "high"}  # the last five: PeerStats fields (ValueRange low/high are Money)


def _display(x: Decimal, key: str | None) -> str:
    if key in RATE_KEYS:
        return f"{x:.2%}"
    if key in BP_KEYS:
        return f"{x * 10000:+.0f} bp"
    if key in PP_KEYS:
        return f"{x * 100:+.{PP_KEYS[key]}f} pp"
    if key in ONE_DP_KEYS:
        return f"{x:.1%}"
    if key in BETA_KEYS:
        return f"{x:.3f}"
    if key in YEAR_KEYS:
        return f"{x:.2f} years"
    if key in MULTIPLE_KEYS:
        return f"{x:.2f}x"
    return f"{x:,.2f}"


def _jsonable(obj, key: str | None = None):
    """Valuation results as JSON-safe data: every Decimal becomes a string (never a float)."""
    if isinstance(obj, Tagged):
        return {"value": _jsonable(obj.value, key),
                "display": None if obj.value is None else _show(obj.value, key),
                "provenance": str(obj.provenance), "source": obj.source, "missing_reason": obj.missing_reason}
    if isinstance(obj, Money):
        return {"value": f"{obj.amount.normalize():f}", "display": f"{obj.amount:,.2f}", "currency": obj.currency}
    if isinstance(obj, Decimal):
        return f"{obj.normalize():f}"
    if isinstance(obj, date):
        return obj.isoformat()
    if dataclasses.is_dataclass(obj):
        return {f.name: _field(getattr(obj, f.name), f.name) for f in dataclasses.fields(obj)}
    if isinstance(obj, dict):
        return {k: _jsonable(v, k) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v, key) for v in obj]
    return obj  # str, bool, int count, None


def _field(value, name: str):
    """A bare rate or beta inside a result (R², terminal share of EV) still gets a display string."""
    if isinstance(value, Decimal) and name in RATE_KEYS | BETA_KEYS | PLAIN_KEYS | MULTIPLE_KEYS | BP_KEYS | YEAR_KEYS | PP_KEYS.keys():
        return {"value": _jsonable(value), "display": _display(value, name)}
    return _jsonable(value, name)


def _show(value, key: str | None) -> str | None:
    if isinstance(value, Decimal):
        return _display(value, key)
    if isinstance(value, Money):
        return f"{value.amount:,.2f}"
    return None  # structured values (beta result, DCF result, forecast) carry their own displays


@app.get("/api/peer-sets")
def get_peer_sets(session: Session = Depends(get_session, scope="function")) -> dict:
    """Preset peer groups for AEX companies, with which members are stored and how to load the others."""
    about, sets = peer_sets(session)
    return {"about": about, "sets": _jsonable(sets)}


@app.post("/api/companies/{ticker}/fetch")
def company_fetch(ticker: str, session: Session = Depends(get_session, scope="function")) -> dict:
    try:
        return fetch_company(session, ticker, date.today())
    except ValueError as e:  # refused: unknown ticker, bank, unstored IFRS filer, mixed currencies
        raise HTTPException(status_code=422, detail=str(e))
    except RuntimeError as e:  # setup problem, e.g. SEC_USER_AGENT missing
        raise HTTPException(status_code=500, detail=str(e))
    except OSError as e:  # network
        raise HTTPException(status_code=502, detail=f"could not reach the filings source: {getattr(e, 'reason', e)}")


class OverridesIn(BaseModel):
    """Percent strings for rates ("5" = 5%), as on the DCF form; blank means "no input"."""

    erp: str | None = None
    terminal_growth: str | None = None
    start_growth: str | None = None
    ebit_margin: str | None = None
    tax_rate: str | None = None
    d_and_a_pct: str | None = None
    capex_pct: str | None = None
    nwc_pct_of_change: str | None = None
    cost_of_debt: str | None = None
    credit_spread: str | None = None
    country_risk_premium: str | None = None
    risk_free: str | None = None
    beta: str | None = None
    price: str | None = None
    minority_interest: str | None = None  # amounts in USD millions, as the page shows them
    net_debt: str | None = None
    diluted_shares: str | None = None  # millions of shares
    adjusted_beta: bool = False
    mid_year: bool = False
    years: int = 5
    today: date | None = None  # valuation date; defaults to today


def _overrides(body: OverridesIn):
    flags = {"adjusted_beta", "mid_year", "years", "today"}
    try:
        return overrides_from_text(body.model_dump(exclude=flags), body.adjusted_beta, body.mid_year, body.years)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@app.post("/api/companies/{ticker}/valuation")
def company_valuation(ticker: str, body: OverridesIn, session: Session = Depends(get_session, scope="function")) -> dict:
    overrides = _overrides(body)
    try:
        v = value_company(session, ticker, overrides, body.today or date.today())
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    out = _jsonable(v)
    w = v.wacc.value
    out["sensitivity_axes"] = None if w is None or v.terminal_growth.value is None else {
        "wacc": [f"{w + d:.2%}" for d in WACC_STEPS],
        "growth": [f"{v.terminal_growth.value + d:.2%}" for d in GROWTH_STEPS],
    }
    return out


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@app.post("/api/companies/{ticker}/valuation.xlsx")
def company_valuation_xlsx(ticker: str, body: OverridesIn,
                           session: Session = Depends(get_session, scope="function")) -> Response:
    """The same valuation as /valuation, as an Excel model with live formulas."""
    overrides = _overrides(body)
    try:
        v = value_company(session, ticker, overrides, body.today or date.today())
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    if v.dcf.value is None:
        raise HTTPException(status_code=409, detail=f"no DCF value to export: {v.dcf.missing_reason}")
    wb = dcf_workbook(v.name, v.currency, v.as_of, v.forecast, v.wacc, v.terminal_growth, v.net_debt,
                      v.minority_interest, v.associates, v.diluted_shares, overrides.mid_year, v.elapsed_years,
                      v.dcf.value)
    buf = BytesIO()
    wb.save(buf)
    name = f"{v.ticker.replace('.', '-')}-dcf-{v.as_of}.xlsx"
    return Response(buf.getvalue(), media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="{name}"'})


class ScenariosIn(OverridesIn):
    growth_shift: str = "2"  # percentage points added (bull) and taken off (bear)
    margin_shift: str = "2"


@app.post("/api/companies/{ticker}/scenarios.xlsx")
def company_scenarios_xlsx(ticker: str, body: ScenariosIn,
                           session: Session = Depends(get_session, scope="function")) -> Response:
    """Bear / base / bull as an Excel sheet with live formulas."""
    overrides = _overrides(body)
    today = body.today or date.today()
    try:
        shifts = [number(label, text) / 100 for label, text in (("Growth shift", body.growth_shift), ("Margin shift", body.margin_shift))]
        if any(x < 0 for x in shifts):
            raise ValueError("Shifts: type a positive number of points; bull adds it, bear takes it off")
        v = value_company(session, ticker, overrides, today)
        if v.forecast.value is None or v.dcf.value is None:
            raise HTTPException(status_code=409, detail=f"no base-case DCF to export: {v.dcf.missing_reason or v.forecast.missing_reason}")
        wb = scenarios_workbook(v, dcf_scenarios(session, ticker, overrides, today, *shifts), overrides.mid_year)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    buf = BytesIO()
    wb.save(buf)
    name = f"{v.ticker.replace('.', '-')}-scenarios-{v.as_of}.xlsx"
    return Response(buf.getvalue(), media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.post("/api/companies/{ticker}/scenarios")
def company_scenarios(ticker: str, body: ScenariosIn, session: Session = Depends(get_session, scope="function")) -> list:
    """Bear / base / bull: the DCF with starting growth and EBIT margin shifted down and up by the typed points."""
    overrides = _overrides(body)
    try:
        shifts = [number(label, text) / 100 for label, text in (("Growth shift", body.growth_shift), ("Margin shift", body.margin_shift))]
        if any(s < 0 for s in shifts):
            raise ValueError("Shifts: type a positive number of points; bull adds it, bear takes it off")
        return _jsonable(dcf_scenarios(session, ticker, overrides, body.today or date.today(), *shifts))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/api/companies/{ticker}/snapshot")
def company_snapshot_endpoint(ticker: str, body: OverridesIn,
                              session: Session = Depends(get_session, scope="function")) -> dict:
    overrides = _overrides(body)
    try:
        return _jsonable(company_snapshot(session, ticker, overrides, body.today or date.today()))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))


class CreditIn(BaseModel):
    """Blank means "no input". Amounts replace the latest year's, in millions of the reporting currency."""

    ebitda: str | None = None
    net_debt: str | None = None
    interest: str | None = None
    max_leverage: str | None = None  # covenant: net debt / EBITDA may not exceed this
    min_cover: str | None = None  # covenant: EBITDA / interest may not drop below this


def _credit(session: Session, ticker: str, body: CreditIn) -> CreditReport:
    try:
        return credit_report(session, ticker, body.model_dump())
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/api/companies/{ticker}/credit")
def company_credit(ticker: str, body: CreditIn, session: Session = Depends(get_session, scope="function")) -> dict:
    """Leverage and interest cover per year, and the headroom on typed covenant limits."""
    return _jsonable(_credit(session, ticker, body))


@app.post("/api/companies/{ticker}/credit.xlsx")
def company_credit_xlsx(ticker: str, body: CreditIn,
                        session: Session = Depends(get_session, scope="function")) -> Response:
    """The same credit view as an Excel model with live formulas."""
    report = _credit(session, ticker, body)
    buf = BytesIO()
    credit_workbook(report).save(buf)
    name = f"{report.ticker.replace('.', '-')}-credit-{report.years[-1].period_end}.xlsx"
    return Response(buf.getvalue(), media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="{name}"'})


class CompsIn(BaseModel):
    peers: list[str]
    today: date | None = None  # price date; defaults to today
    net_debt: dict[str, str] = {}  # ticker -> net debt in USD millions, as the page shows it; replaces the 10-K's
    shares: dict[str, str] = {}  # ticker -> diluted shares in millions, for reports with no usable share count


def _typed_shares(text: dict[str, str]) -> dict[str, Decimal]:
    """ticker -> diluted shares typed in millions; blank entries are dropped."""
    try:
        out = {t: number(f"Diluted shares for {t.upper()}", v) * 1_000_000 for t, v in text.items() if v.strip()}
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if any(n <= 0 for n in out.values()):
        raise HTTPException(status_code=422, detail="Diluted shares: must be above 0")
    return out


def _typed_net_debt(text: dict[str, str]) -> dict[str, Decimal]:
    """ticker -> net debt typed in USD millions, as USD; blank entries are dropped."""
    try:
        return {t: number(f"Net debt for {t.upper()}", v) * 1_000_000 for t, v in text.items() if v.strip()}
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@app.post("/api/companies/{ticker}/comps")
def company_comps(ticker: str, body: CompsIn, session: Session = Depends(get_session, scope="function")) -> dict:
    typed = _typed_net_debt(body.net_debt)
    try:
        return _jsonable(compute_comps(session, ticker, body.peers, body.today or date.today(), typed, _typed_shares(body.shares)))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/api/companies/{ticker}/comps.xlsx")
def company_comps_xlsx(ticker: str, body: CompsIn, session: Session = Depends(get_session, scope="function")) -> Response:
    """The same comps as an Excel sheet: figures as inputs, multiples, MEDIAN/QUARTILE and implied value as formulas."""
    typed = _typed_net_debt(body.net_debt)
    try:
        c = compute_comps(session, ticker, body.peers, body.today or date.today(), typed, _typed_shares(body.shares))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    buf = BytesIO()
    comps_workbook(c).save(buf)
    name = f"{c.target.ticker.replace('.', '-')}-comps-{c.as_of}.xlsx"
    return Response(buf.getvalue(), media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="{name}"'})


class FootballFieldIn(OverridesIn):
    """The DCF inputs as on the company DCF form, plus the comps peer set."""

    peers: list[str] = []
    peer_net_debt: dict[str, str] = {}  # as CompsIn.net_debt: USD millions per ticker


@app.post("/api/companies/{ticker}/football-field")
def company_football_field(ticker: str, body: FootballFieldIn,
                           session: Session = Depends(get_session, scope="function")) -> dict:
    overrides = _overrides(body)
    typed = _typed_net_debt(body.peer_net_debt)
    try:
        return _jsonable(football_field(session, ticker, overrides, body.peers, typed, body.today or date.today()))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))


# --- macro -------------------------------------------------------------------


def _one_decimal(t: Tagged) -> TaggedOut:
    """Inflation shown as CBS publishes it, to 0.1 point; the exact value travels in `value`."""
    return _percent(t).model_copy(update={"display": None if t.value is None else f"{t.value:.1%}"})


@app.get("/api/macro/inflation")
def macro_inflation(session: Session = Depends(get_session, scope="function")) -> dict:
    try:
        r = dutch_inflation(session)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return {
        "source": r.source, "unit": r.unit, "loaded_at": r.loaded_at.isoformat(),
        "months": [{
            "month": m.month.isoformat()[:7],
            "cpi": _percent(m.cpi).model_copy(update={"display": None if m.cpi.value is None else f"{m.cpi.value:.2f}"}),
            "published": _one_decimal(m.published), "ours": _one_decimal(m.ours), "agrees": m.agrees,
        } for m in r.months],
    }


@app.get("/api/macro/house-prices")
def macro_house_prices(session: Session = Depends(get_session, scope="function")) -> dict:
    """Dutch existing-home prices (CBS 85773NED): last 13 months, nominal vs real growth, worst falls on record."""
    try:
        return _jsonable(dutch_house_prices(session))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/api/macro/inflation/period")
def macro_period_inflation(start: str, end: str, session: Session = Depends(get_session, scope="function")) -> dict:
    """Dutch CPI inflation between two months (YYYY-MM), in total and per year."""
    try:
        source, r = dutch_period_inflation(session, start, end)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    if r.value is None:
        missing = _percent(r)
        return {"source": source, "months": None, "total": missing, "per_year": missing}
    tagged = lambda x: _percent(Tagged(x, r.provenance))
    return {"source": source, "months": r.value.months, "total": tagged(r.value.total), "per_year": tagged(r.value.per_year)}



@app.get("/api/macro/real-policy-rate")
def macro_real_policy_rate(today: date | None = None, session: Session = Depends(get_session, scope="function")) -> dict:
    """The ECB deposit rate, SPF expected inflation and the real rate between them, as known on `today`."""
    return _jsonable(euro_real_policy_rate(session, today or date.today()))


@app.get("/api/macro/real-long-rates")
def macro_real_long_rates(deflator: str = "survey", today: date | None = None,
                          session: Session = Depends(get_session, scope="function")) -> dict:
    """Dutch and euro area 10y yields, nominal and real, with history. deflator: "survey" (SPF longer term) or
    "market" (breakeven from the inflation-linked Bund)."""
    try:
        return _jsonable(real_long_rates(session, today or date.today(), deflator))
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except LookupError as e:
        raise HTTPException(404, str(e)) from e


@app.get("/api/macro/memo")
def macro_memo_endpoint(today: date | None = None, session: Session = Depends(get_session, scope="function")) -> dict:
    """One-page macro memo: three key messages, every figure with its period and source, and the assumptions."""
    return _jsonable(macro_memo(session, today or date.today()))


@app.get("/api/macro/yield-curve")
def macro_yield_curve(today: date | None = None, session: Session = Depends(get_session, scope="function")) -> dict:
    """The euro AAA spot curve (annually compounded) on the latest day on or before `today`, and a year earlier."""
    try:
        return _jsonable(euro_yield_curve(session, today or date.today()))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/api/macro/term-spread")
def macro_term_spread(start: date = date(2000, 1, 1),
                      session: Session = Depends(get_session, scope="function")) -> dict:
    """The euro AAA 10y - 2y spread at each month's end; negative = inverted curve."""
    try:
        months = term_spread_history(session, start)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return {"source": CURVE_SOURCE, "months": _jsonable(months)}


@app.get("/api/macro/nl-vs-euro-area")
def macro_nl_vs_euro_area(session: Session = Depends(get_session, scope="function")) -> list:
    """Inflation, unemployment and GDP growth for NL and the euro area (Eurostat), with the gap in pp."""
    try:
        return _jsonable(nl_vs_euro_area(session))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/api/macro/taylor-rule")
def macro_taylor_rule(neutral_rate: str = "0.5", output_gap: str = "0", measure: str = "headline", neutral_rate_high: str = "",
                      today: date | None = None,
                      session: Session = Depends(get_session, scope="function")) -> dict:
    """Taylor rule on the latest euro area inflation vs the ECB deposit rate; r* and the output gap typed in percent.

    The defaults (r* 0.5%, output gap 0%) are illustrative assumptions, not estimates.
    """
    try:
        return _jsonable(taylor_vs_ecb(session, today or date.today(), neutral_rate, output_gap, measure, neutral_rate_high))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/api/macro/debt-dynamics")
def macro_debt_dynamics(geo: str = "NL", r: str = "", g: str = "", pb: str = "",
                        session: Session = Depends(get_session, scope="function")) -> dict:
    """Debt ratio history split into snowball, primary balance and stock-flow, and a 10-year projection.

    r, g, pb typed in percent; blank = last year's value held constant (an assumption).
    """
    try:
        return _jsonable(debt_dynamics(session, geo, r, g, pb))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/api/macro/cpb-forecasts")
def macro_cpb_forecasts(session: Session = Depends(get_session, scope="function")) -> list:
    """CPB September forecasts vs outcomes (first published and latest), with ME, MAE and RMSE per horizon."""
    try:
        return _jsonable(cpb_forecast_accuracy(session))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))

@app.get("/api/macro/cpb-forecasts.xlsx")
def macro_cpb_forecasts_xlsx(session: Session = Depends(get_session, scope="function")) -> Response:
    """The CPB forecast track record as an Excel workbook: errors, ME, MAE, RMSE and Theil's U as formulas."""
    try:
        tracks = cpb_forecast_accuracy(session)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    buf = BytesIO()
    cpb_forecasts_workbook(tracks, f"Forecasts: CPB September rounds; outcomes: CBS via CPB ({CPB_LICENCE}).").save(buf)
    return Response(buf.getvalue(), media_type=XLSX,
                    headers={"Content-Disposition": 'attachment; filename="cpb-forecast-accuracy.xlsx"'})


# --- data --------------------------------------------------------------------


@app.get("/api/data/quality")
def data_quality(symbol: str = "", today: date | None = None, session: Session = Depends(get_session, scope="function")) -> list:
    """Gaps, stale runs, outliers, feed age, currencies and last load time for every stored price series (or one symbol)."""
    try:
        return _jsonable(price_quality_report(session, today or date.today(), symbol or None))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))



@app.get("/api/data/imports")
def data_imports(session: Session = Depends(get_session, scope="function")) -> list:
    """The latest 50 import runs, newest first."""
    return [{"dataset": r.dataset, "status": r.status, "rows": r.rows, "added": r.added, "error": r.error,
             "started_at": r.started_at.isoformat(), "finished_at": r.finished_at.isoformat()} for r in recent_imports(session)]


@app.get("/api/data/inventory")
def data_inventory_endpoint(session: Session = Depends(get_session, scope="function")) -> list:
    """Every stored rate and macro series: observations, first and last date, last load time, sources."""
    return _jsonable(data_inventory(session, date.today()))

# --- portfolio ---------------------------------------------------------------


@app.get("/api/portfolio/risk")
def portfolio_risk(symbol: str, years: int = 5, risk_free: str = "", confidence: str = "95", in_eur: bool = False, today: date | None = None,
                   session: Session = Depends(get_session, scope="function")) -> dict:
    """Risk metrics from stored weekly closes. risk_free and confidence are typed in percent; blank uses the stored 10y yield."""
    rf, c = _risk_inputs(years, risk_free, confidence)
    try:
        return _jsonable(risk_metrics(session, symbol, today or date.today(), years, rf, c, in_eur))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/api/portfolio/risk.xlsx")
def portfolio_risk_xlsx(symbol: str, years: int = 5, risk_free: str = "", confidence: str = "95", in_eur: bool = False,
                        today: date | None = None, session: Session = Depends(get_session, scope="function")) -> Response:
    """The same risk figures as /risk, as an Excel workbook whose figures are formulas over the weekly closes."""
    rf, c = _risk_inputs(years, risk_free, confidence)
    try:
        m, closes = risk_export(session, symbol, today or date.today(), years, rf, c, in_eur)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    buf = BytesIO()
    risk_workbook(m, closes).save(buf)
    name = f"{m.symbol.replace('.', '-').replace('^', '')}-risk-{m.end_date}.xlsx"
    return Response(buf.getvalue(), media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="{name}"'})


def _risk_inputs(years: int, risk_free: str, confidence: str) -> tuple[Decimal | None, Decimal]:
    """Years, risk-free rate and confidence as typed (percent); raises 422 on bad input."""
    try:
        if not 1 <= years <= 20:
            raise ValueError("Years: must be between 1 and 20")
        rf = number("Risk-free rate", risk_free) / 100 if risk_free.strip() else None
        c = number("Confidence", confidence) / 100
        if not Decimal("0.5") <= c < 1:
            raise ValueError("Confidence: must be at least 50 and below 100")
        return rf, c
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@app.get("/api/portfolio/tracking")
def portfolio_tracking(symbol: str, benchmark: str = "", years: int = 5, today: date | None = None,
                       session: Session = Depends(get_session, scope="function")) -> dict:
    """Tracking error, active return, information ratio and beta against a benchmark (default: the index for its currency)."""
    if not 1 <= years <= 20:
        raise HTTPException(status_code=422, detail="Years: must be between 1 and 20")
    try:
        return _jsonable(tracking_report(session, symbol, today or date.today(), benchmark or None, years))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/api/portfolio/bond")
def portfolio_bond(coupon: str, years: str, ytm: str = "", today: date | None = None,
                   session: Session = Depends(get_session, scope="function")) -> dict:
    """Price, yield, duration and convexity of an annual-coupon bond: at a typed yield, or on the stored ECB AAA curve."""
    try:
        return _jsonable(price_bond(session, today or date.today(), coupon, years, ytm))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/api/portfolio/funding-curve-risk")
def portfolio_funding_curve_risk(assets: str, asset_duration: str, payment: str, years: str, rate: str = "",
                                 currency: str = "EUR", discount: str = "flat", today: date | None = None,
                                 session: Session = Depends(get_session, scope="function")) -> dict:
    """Key-rate durations of the liabilities and the funding ratio under curve twists."""
    try:
        return _jsonable(funding_curve_risk(session, today or date.today(), assets, asset_duration, payment, years,
                                            rate, currency, discount == "curve"))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/api/portfolio/funding.xlsx")
def portfolio_funding_xlsx(assets: str, asset_duration: str, payment: str, years: str, rate: str = "",
                           currency: str = "EUR", discount: str = "flat", today: date | None = None,
                           session: Session = Depends(get_session, scope="function")) -> Response:
    """The funding ratio as an Excel sheet: one row per payment year, rate shocks re-priced with live formulas."""
    try:
        x = funding_export(session, today or date.today(), assets, asset_duration, payment, years, rate, currency,
                           discount == "curve")
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    buf = BytesIO()
    funding_workbook(x).save(buf)
    return Response(buf.getvalue(), media_type=XLSX, headers={"Content-Disposition": 'attachment; filename="funding-ratio.xlsx"'})


@app.get("/api/portfolio/funding-curve")
def portfolio_funding_curve(assets: str, asset_duration: str, payment: str, years: str, today: date | None = None,
                            session: Session = Depends(get_session, scope="function")) -> dict:
    """The same funding ratio with euro liabilities discounted on the stored ECB AAA curve instead of one flat rate."""
    try:
        return _jsonable(compute_funding_on_curve(session, today or date.today(), assets, asset_duration, payment, years))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/api/portfolio/funding")
def portfolio_funding(assets: str, asset_duration: str, payment: str, years: str, rate: str, currency: str = "EUR") -> dict:
    """Funding ratio of a level stream of pension payments, and its sensitivity to parallel rate shocks. rate in percent."""
    try:
        return _jsonable(compute_funding(assets, asset_duration, payment, years, rate, currency))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


class StressIn(BaseModel):
    """Every field as typed: amounts in `currency`, shares and shocks in percent, the rate shock in basis points."""

    equities: str
    usd_share: str = "0"
    bonds: str
    bond_duration: str
    payment: str
    years: str
    rate: str
    equity_shock: str = "-30"
    rate_shock: str = "-100"
    eurusd_shock: str = "10"
    currency: str = "EUR"


@app.post("/api/portfolio/stress")
def portfolio_stress(body: StressIn) -> dict:
    """The fund and its funding ratio under typed shocks: combined, then each shock alone. Every shock is an assumption."""
    try:
        return _jsonable(compute_stress(body.model_dump(exclude={"currency"}), body.currency))
    except ValueError as e:  # CurrencyMismatchError is a ValueError too
        raise HTTPException(status_code=422, detail=str(e))


class AttributionIn(BaseModel):
    rows: str  # one line per sector: "sector, portfolio weight %, portfolio return %, benchmark weight %, benchmark return %"


class PortfolioReportIn(BaseModel):
    """The risk form's fields, plus the attribution lines and stress inputs as typed on the page (either may be left out)."""

    symbol: str
    years: int = 5
    risk_free: str = ""
    confidence: str = "95"
    in_eur: bool = False
    attribution: str = ""
    stress: StressIn | None = None


@app.post("/api/portfolio/report.xlsx")
def portfolio_report_xlsx(body: PortfolioReportIn, today: date | None = None,
                          session: Session = Depends(get_session, scope="function")) -> Response:
    """Monthly report: Summary, Risk, Prices, Attribution and Stress sheets, every figure a live formula."""
    rf, c = _risk_inputs(body.years, body.risk_free, body.confidence)
    try:
        m, closes = risk_export(session, body.symbol, today or date.today(), body.years, rf, c, body.in_eur)
        rows = parse_attribution(body.attribution) if body.attribution.strip() else None
        st = parse_stress(body.stress.model_dump(exclude={"currency"}), body.stress.currency) if body.stress else None
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    buf = BytesIO()
    portfolio_report_workbook(m, closes, (rows, brinson(rows)) if rows else None,
                              (*st, stress(*st)) if st else None).save(buf)
    name = f"{m.symbol.replace('.', '-').replace('^', '')}-report-{m.end_date}.xlsx"
    return Response(buf.getvalue(), media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.post("/api/portfolio/attribution")
def portfolio_attribution(body: AttributionIn) -> dict:
    """Brinson allocation, selection and interaction per sector for one period, with a check that they sum to the active return."""
    try:
        return _jsonable(compute_attribution(body.rows))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


class RebalanceIn(BaseModel):
    holdings: str  # one line per holding: "name, value, target %"
    band: str = "5"  # percentage points
    currency: str = "EUR"


@app.post("/api/portfolio/rebalance")
def portfolio_rebalance(body: RebalanceIn) -> dict:
    """Drift from target weights, whether any holding is outside its band, and the trades back to target."""
    try:
        return _jsonable(compute_rebalance(body.holdings, body.band, body.currency))
    except ValueError as e:  # CurrencyMismatchError is a ValueError too
        raise HTTPException(status_code=422, detail=str(e))


@app.get("/api/portfolio/min-variance")
def portfolio_min_variance(symbols: str, years: int = 5, today: date | None = None,
                           session: Session = Depends(get_session, scope="function")) -> dict:
    """Minimum-variance weights for comma-separated tickers, from stored weekly closes."""
    if not 1 <= years <= 20:
        raise HTTPException(status_code=422, detail="Years: must be between 1 and 20")
    try:
        return _jsonable(minimum_variance(session, symbols.split(","), today or date.today(), years))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/api/portfolio/frontier")
def portfolio_frontier(symbols: str, years: int = 5, today: date | None = None,
                       session: Session = Depends(get_session, scope="function")) -> dict:
    """Efficient frontier (short sales allowed) for comma-separated tickers, from stored weekly closes."""
    if not 1 <= years <= 20:
        raise HTTPException(status_code=422, detail="Years: must be between 1 and 20")
    try:
        return _jsonable(frontier(session, symbols.split(","), today or date.today(), years))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/api/portfolio/rolling")
def portfolio_rolling(symbols: str, today: date | None = None, session: Session = Depends(get_session, scope="function")) -> dict:
    """Rolling 36-month volatility of two tickers and their rolling correlation, from stored weekly closes."""
    try:
        return _jsonable(rolling_risk(session, symbols.split(","), today or date.today()))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))


class HedgeIn(BaseModel):
    symbol: str = Field(min_length=1, max_length=16)


@app.post("/api/portfolio/hedging")  # POST: it downloads and stores data before calculating
def portfolio_hedging(body: HedgeIn, today: date | None = None, session: Session = Depends(get_session, scope="function")) -> dict:
    """A US-dollar share seen by a euro investor: dollar return, euro return unhedged, and with a rolling one-month hedge."""
    try:
        return _jsonable(hedge_report(session, body.symbol, today or date.today()))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


class FactorsIn(BaseModel):
    symbol: str = Field(min_length=1, max_length=16)


FACTOR_TERMS = ("Alpha, per month", "Market beta", "Size (SMB)", "Value (HML)")


@app.post("/api/portfolio/factors")  # POST: it downloads and stores data before calculating
def portfolio_factors(body: FactorsIn, today: date | None = None,
                      session: Session = Depends(get_session, scope="function")) -> dict:
    """Fama-French 3-factor regression on monthly returns."""
    try:
        r = factor_regression(session, body.symbol, today or date.today())
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    v = r.regression.value
    terms = [] if v is None else [
        {"name": name, "estimate": f"{b:.2%}" if i == 0 else f"{b:.2f}", "t_stat": None if t is None else f"{t:.2f}"}
        for i, (name, b, t) in enumerate(zip(FACTOR_TERMS, v.coefficients, v.t_stats))]
    return {
        "symbol": r.symbol, "currency": r.currency, "region": r.region,
        "start_month": r.start_month and r.start_month.isoformat()[:7],
        "end_month": r.end_month and r.end_month.isoformat()[:7],
        "observations": v and v.observations, "r_squared": v and f"{v.r_squared:.2f}", "terms": terms,
        "provenance": str(r.regression.provenance), "missing_reason": r.regression.missing_reason,
        "sources": r.sources, "warnings": r.warnings,
    }


# --- spending analyzer (personal finance; nothing is stored) ----------------------


class SpendingIn(BaseModel):
    statement: str = Field(default="", max_length=MAX_STATEMENT_BYTES)  # the CAMT.053 XML as text
    file_base64: str = Field(default="", max_length=MAX_STATEMENT_BYTES * 4 // 3 + 4)  # a binary file (.xls), base64
    budgets: dict[str, str] = {}  # category -> monthly budget, e.g. {"Groceries": "300"}
    own_accounts: list[str] = Field(default=[], max_length=10)  # names on your own other accounts
    rules: list[tuple[str, str]] = Field(default=[], max_length=1000)  # your own [category, pattern] rules, first


@app.post("/api/spending/analyze")
def spending_analyze(body: SpendingIn) -> dict:
    """Monthly income, spending per category, savings rate, recurring payments and budget vs actual. Not stored."""
    try:
        data = base64.b64decode(body.file_base64, validate=True) if body.file_base64 else body.statement.encode("utf-8")
        return _jsonable(analyze_statement(data, body.budgets, own_accounts=body.own_accounts,
                                           user_rules=[Rule(c[:60], p[:100]) for c, p in body.rules]))
    except ValueError as e:  # includes CurrencyMismatchError
        raise HTTPException(status_code=422, detail=str(e))


class SuggestIn(BaseModel):
    names: list[str] = Field(max_length=20)  # payee names only: no amounts, IBANs or dates leave this computer


@app.post("/api/spending/suggest")
def spending_suggest(body: SuggestIn) -> dict:
    """Opt-in KvK lookup for uncategorised payees: the register's SBI code mapped to a category (ESTIMATED)."""
    try:
        return _jsonable(suggest_with_kvk(body.names, os.environ.get("KVK_API_KEY")))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@app.post("/api/spending/analyze.xlsx")
def spending_analyze_xlsx(body: SpendingIn) -> Response:
    """Every transaction with its category and group, and the group and monthly totals as live Excel formulas. Not stored."""
    try:
        data = base64.b64decode(body.file_base64, validate=True) if body.file_base64 else body.statement.encode("utf-8")
        report, rows = statement_rows(data, body.own_accounts, [Rule(c[:60], p[:100]) for c, p in body.rules])
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    buf = BytesIO()
    spending_workbook(report, rows).save(buf)
    return Response(buf.getvalue(), media_type=XLSX, headers={"Content-Disposition": 'attachment; filename="spending.xlsx"'})


@app.post("/api/companies/{ticker}/football-field.xlsx")
def company_football_field_xlsx(ticker: str, body: FootballFieldIn,
                                session: Session = Depends(get_session, scope="function")) -> Response:
    """The football field's ranges as an Excel table with a native bar chart."""
    overrides = _overrides(body)
    typed = _typed_net_debt(body.peer_net_debt)
    try:
        f = football_field(session, ticker, overrides, body.peers, typed, body.today or date.today())
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    buf = BytesIO()
    football_field_workbook(f).save(buf)
    name = f"{f.ticker.replace('.', '-')}-football-field-{f.as_of}.xlsx"
    return Response(buf.getvalue(), media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="{name}"'})


class SotpIn(OverridesIn):
    """The DCF form's inputs (for the bridge overrides) plus the segments: name, EBITDA in millions, multiple."""

    segments: list[dict[str, str]] = []


@app.post("/api/companies/{ticker}/sotp")
def company_sotp(ticker: str, body: SotpIn, session: Session = Depends(get_session, scope="function")) -> dict:
    overrides = _overrides(body)
    try:
        return _jsonable(value_sotp(session, ticker, body.segments, overrides, body.today or date.today()))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
