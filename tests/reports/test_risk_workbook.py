"""Risk export. Illustrative closes 100, 110, 99, 108.9: returns +10%, -10%, +10%; running peak 110, so max drawdown -10%.
At 70% confidence k = ceil(3 x 0.3) = 1: VaR = ES = 10%."""

from datetime import date
from decimal import Decimal as D
from io import BytesIO

from openpyxl import load_workbook

from financelab.core.beta import simple_returns
from financelab.core.risk import historical_tail_risk, max_drawdown, sharpe, volatility
from financelab.core.values import Provenance, Tagged
from financelab.reports.risk_workbook import risk_workbook
from financelab.services.risk import RiskMetrics

CLOSES = [(date(2000, 1, 3), D(100)), (date(2000, 1, 10), D(110)), (date(2000, 1, 17), D(99)), (date(2000, 1, 24), D("108.9"))]


def _book():
    rets = simple_returns([c for _, c in CLOSES])
    rf = Tagged(D("0.02"), Provenance.ASSUMPTION, source="illustrative")
    m = RiskMetrics("EXA", CLOSES[0][0], CLOSES[-1][0], len(rets), volatility(rets, 52), rf, sharpe(rets, rf.value, 52),
                    max_drawdown(dict(CLOSES)), D("0.7"), historical_tail_risk(rets, D("0.7")), "EUR")
    buf = BytesIO()
    risk_workbook(m, CLOSES).save(buf)
    return m, load_workbook(BytesIO(buf.getvalue()))


def test_prices_sheet_is_closes_in_and_formulas_out():
    _, wb = _book()
    p = wb["Prices"]
    assert [p[f"B{i}"].value for i in range(2, 6)] == [100, 110, 99, 108.9]
    assert (p["C2"].value, p["C3"].value, p["D5"].value, p["E5"].value) == (None, "=B3/B2-1", "=MAX($B$2:B5)", "=B5/D5-1")
    assert wb.defined_names["Returns"].attr_text == "Prices!$C$3:$C$5"


def test_risk_sheet_formulas_next_to_financelab_values():
    m, wb = _book()
    r = wb["Risk"]
    rows = {r[f"A{i}"].value: i for i in range(10, 17)}
    assert r[f"B{rows['Volatility (per year)']}"].value == "=_xlfn.STDEV.S(Returns)*SQRT(Periods)"
    assert r[f"C{rows['Maximum drawdown']}"].value == -0.1 and m.max_drawdown.value.depth == D("-0.1")
    assert r[f"C{rows['One-week VaR']}"].value == r[f"C{rows['One-week expected shortfall']}"].value == 0.1
    assert r[f"D{rows['Sharpe ratio']}"].value.startswith("=IF(ISNUMBER(")
    assert (r["B5"].value, r["B6"].value) == (0.02, 0.7)
