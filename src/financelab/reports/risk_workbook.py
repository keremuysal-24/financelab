"""Risk report as an Excel workbook with live formulas: the weekly closes in, every risk figure computed by Excel.

Prices sheet: close (blue, from FinanceLab), weekly return, running peak and drawdown (formulas).
Risk sheet: the inputs (risk-free rate, confidence) in blue, each figure as a formula over the Prices sheet,
FinanceLab's own answer next to it and a Check cell. The formulas mirror core.risk.
"""

from datetime import date
from decimal import Decimal

from openpyxl import Workbook

from financelab.reports.dcf_workbook import BOLD, INPUT, PCT, _name
from financelab.services.risk import RiskMetrics


def risk_workbook(m: RiskMetrics, closes: list[tuple[date, Decimal]]) -> Workbook:
    wb = Workbook()
    p = wb.active
    p.title = "Prices"
    p.append(["Week", f"Adjusted close ({m.currency})", "Weekly return", "Running peak", "Drawdown"])
    for c in p[1]:
        c.font = BOLD
    for i, (d, close) in enumerate(closes, start=2):
        p.append([d, close, None if i == 2 else f"=B{i}/B{i - 1}-1", f"=MAX($B$2:B{i})", f"=B{i}/D{i}-1"])
        p[f"B{i}"].font = INPUT
        p[f"A{i}"].number_format = "yyyy-mm-dd"
        for col in "CE":
            p[f"{col}{i}"].number_format = PCT
    last = len(closes) + 1
    _name(wb, "Returns", f"Prices!$C$3:$C${last}")
    _name(wb, "Drawdowns", f"Prices!$E$2:$E${last}")
    for col, width in zip("ABCDE", (12, 20, 14, 14, 12)):
        p.column_dimensions[col].width = width

    r = wb.create_sheet("Risk", 0)
    r.append([f"{m.symbol}: risk report, weekly total returns in {m.currency}, {m.start_date} to {m.end_date}"])
    r["A1"].font = BOLD
    r.append(["Blue = input, black = formula. Past data, not a forecast."])
    r.append([])
    r.append(["Input", "Value", None, "Source"])
    for c in r[4]:
        c.font = BOLD
    rf = m.risk_free
    r.append(["Risk-free rate (per year)", rf.value, None, rf.source or rf.missing_reason])
    _name(wb, "RiskFree", "Risk!$B$5")
    r.append(["Confidence", m.confidence, None, "your choice"])
    _name(wb, "Confidence", "Risk!$B$6")
    r.append(["Periods per year", 52, None, "weekly bars"])
    _name(wb, "Periods", "Risk!$B$7")
    for row, fmt in ((5, PCT), (6, PCT), (7, "0")):
        r.cell(row, 2).font, r.cell(row, 2).number_format = INPUT, fmt
    r.append([])
    r.append(["Figure", "Excel", "FinanceLab", "Check", "Formula"])
    for c in r[9]:
        c.font = BOLD
    t = m.tail.value
    dd = m.max_drawdown.value
    tail_k = '_xlfn.CEILING.MATH(ROUND(B10*(1-Confidence),9))'
    figures = [  # (label, formula, FinanceLab value, format, explanation)
        ("Weekly returns (n)", "=COUNT(Returns)", m.observations, "0", "count of weekly returns"),
        ("Volatility (per year)", "=_xlfn.STDEV.S(Returns)*SQRT(Periods)", m.volatility.value, PCT, "sample sd x sqrt(52)"),
        ("Sharpe ratio", "=(AVERAGE(Returns)-RiskFree/Periods)/_xlfn.STDEV.S(Returns)*SQRT(Periods)", m.sharpe.value, "0.00",
         "(mean - rf / 52) / sd x sqrt(52)"),
        ("Maximum drawdown", "=MIN(Drawdowns)", dd.depth if dd else None, PCT, "worst close / running peak - 1"),
        ("Tail size k", f"={tail_k}", t.tail_observations if t else None, "0", "ceil(n x (1 - confidence))"),
        ("One-week VaR", "=-SMALL(Returns,B14)", t.var if t else None, PCT, "minus the k-th worst return"),
        ("One-week expected shortfall", '=-SUMPRODUCT(SMALL(Returns,ROW(INDIRECT("1:"&B14))))/B14',
         t.expected_shortfall if t else None, PCT, "minus the mean of the k worst returns"),
    ]
    for i, (label, formula, value, fmt, why) in enumerate(figures, start=10):
        r.append([label, formula, value, f'=IF(ISNUMBER(C{i}),IF(ABS(B{i}-C{i})<0.00005,"OK","CHECK"),"n/a")', why])
        r.cell(i, 2).number_format = r.cell(i, 3).number_format = fmt
        r.cell(i, 3).font = INPUT
    if m.conversion:
        r.append([])
        r.append([m.conversion])
    for col, width in zip("ABCDE", (30, 14, 14, 10, 44)):
        r.column_dimensions[col].width = width
    return wb
