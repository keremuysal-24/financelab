"""Monthly portfolio report as one Excel workbook with live formulas (Guide: combined portfolio report).

Summary first (answer first), then Risk + Prices (from risk_workbook), Attribution (Brinson) and Stress. Inputs are
blue, everything else is a formula; FinanceLab's own answer sits next to each key formula with a Check cell.
The Attribution and Stress formulas mirror core.attribution and core.stress.
"""

from decimal import Decimal

from openpyxl import Workbook

from financelab.core.attribution import Attribution, SectorInput
from financelab.core.stress import Fund, Outcome, Shocks
from financelab.core.values import Tagged
from financelab.reports.dcf_workbook import BOLD, INPUT, NUM, PCT
from financelab.reports.risk_workbook import risk_workbook

CHECK = '=IF(ISNUMBER({c}),IF(ABS({x}-{c})<0.00005,"OK","CHECK"),"n/a")'


def _header(ws, row: list) -> None:
    ws.append(row)
    for c in ws[ws.max_row]:
        c.font = BOLD


def _attribution_sheet(wb: Workbook, rows: list[SectorInput], result: Tagged[Attribution]) -> None:
    a = wb.create_sheet("Attribution")
    a.append(["Brinson attribution for one period: allocation (wP - wB) x RB, selection wB x (RP - RB), "
              "interaction (wP - wB) x (RP - RB). Blue = your input."])
    a["A1"].font = BOLD
    a.append([])
    _header(a, ["Sector", "Portfolio weight", "Portfolio return", "Benchmark weight", "Benchmark return",
                "Allocation", "Selection", "Interaction", "Effect"])
    first = 4
    for i, r in enumerate(rows, start=first):
        a.append([r.sector, r.portfolio_weight, r.portfolio_return, r.benchmark_weight, r.benchmark_return,
                  f"=(B{i}-D{i})*E{i}", f"=D{i}*(C{i}-E{i})", f"=(B{i}-D{i})*(C{i}-E{i})", f"=F{i}+G{i}+H{i}"])
        for col in "BCDE":
            a[f"{col}{i}"].font = INPUT
    last = first + len(rows) - 1
    t = last + 1
    a.append(["Total", f"=SUM(B{first}:B{last})", None, f"=SUM(D{first}:D{last})", None,
              *(f"=SUM({c}{first}:{c}{last})" for c in "FGHI")])
    a[f"A{t}"].font = BOLD
    for row in range(first, t + 1):
        for col in "BCDEFGHI":
            a[f"{col}{row}"].number_format = PCT
    v = result.value
    a.append([])
    _header(a, ["Check", "Excel", "FinanceLab", "Check"])
    checks = [("Portfolio return RP", f"=SUMPRODUCT(B{first}:B{last},C{first}:C{last})", v and v.portfolio_return),
              ("Benchmark return RB", f"=SUMPRODUCT(D{first}:D{last},E{first}:E{last})", v and v.benchmark_return),
              ("Active return RP - RB", f"=B{t + 3}-B{t + 4}", v and v.active_return),
              ("Effects sum to active return", f'=IF(ABS(I{t}-B{t + 5})<0.0000001,"OK","CHECK")', None),
              ("Weights sum to 100%", f'=IF(AND(ABS(B{t}-1)<0.0001,ABS(D{t}-1)<0.0001),"OK","CHECK")', None)]
    for k, (label, formula, value) in enumerate(checks, start=t + 3):
        a.append([label, formula, value, CHECK.format(c=f"C{k}", x=f"B{k}") if value is not None else None])
        a[f"B{k}"].number_format = a[f"C{k}"].number_format = PCT
        a[f"C{k}"].font = INPUT
    if v is None:
        a.append([f"FinanceLab could not attribute: {result.missing_reason}"])
    for col, w in zip("ABCDEFGHI", (28, 16, 16, 16, 16, 12, 12, 12, 12)):
        a.column_dimensions[col].width = w


def _stress_sheet(wb: Workbook, f: Fund, s: Shocks, result: Tagged[list[Outcome]]) -> None:
    st = wb.create_sheet("Stress")
    ccy = f.equities.currency
    st.append([f"Stress scenarios: instantaneous shocks, amounts in {ccy}. Every shock is an assumption. Bonds by "
               "duration (no convexity); liabilities repriced on the shifted flat rate."])
    st["A1"].font = BOLD
    st.append([])
    _header(st, ["Input", "Value"])
    inputs = [("Equities", f.equities.amount, NUM), ("Share in unhedged USD", f.usd_share, PCT),
              ("Bonds", f.bonds.amount, NUM), ("Bond modified duration (years)", f.bond_duration, NUM),
              ("Pension payment per year", f.payment.amount, NUM), ("Years of payments", f.years, "0"),
              ("Discount rate (flat)", f.rate, PCT), ("Equity shock", s.equity, PCT),
              ("Rate shock (parallel)", s.rates, PCT), ("EUR/USD change", s.eurusd, PCT)]
    for i, (label, value, fmt) in enumerate(inputs, start=4):
        st.append([label, value])
        st[f"B{i}"].font, st[f"B{i}"].number_format = INPUT, fmt
    # B4 equities, B5 usd share, B6 bonds, B7 duration, B8 payment, B9 years, B10 rate, B11-B13 shocks
    st.append([])
    _header(st, ["Scenario", "Equity shock", "Rate shock", "EUR/USD", "Equities", "Bonds", "Assets", "Liabilities",
                 "Funding ratio", "Change vs base", "FinanceLab ratio", "Check"])
    runs = [("base", "0", "0", "0"), ("combined", "$B$11", "$B$12", "$B$13"), ("equities only", "$B$11", "0", "0"),
            ("rates only", "0", "$B$12", "0"), ("EUR/USD only", "0", "0", "$B$13")]
    outs = {o.scenario: o for o in result.value or []}
    base = 16
    for i, (name, se, sr, fx) in enumerate(runs, start=base):
        z = f"($B$10+C{i})"
        o = outs.get(name)
        st.append([name, f"={se}", f"={sr}", f"={fx}",
                   f"=$B$4*(1+B{i})*((1-$B$5)+$B$5/(1+D{i}))", f"=$B$6*(1-$B$7*C{i})", f"=E{i}+F{i}",
                   f"=IF({z}=0,$B$8*$B$9,$B$8*(1-(1+{z})^-$B$9)/{z})", f"=G{i}/H{i}", f"=I{i}-$I${base}",
                   o.funding_ratio if o else None, CHECK.format(c=f"K{i}", x=f"I{i}")])
        for col in "BCDIJK":
            st[f"{col}{i}"].number_format = PCT
        for col in "EFGH":
            st[f"{col}{i}"].number_format = NUM
        st[f"K{i}"].font = INPUT
    if result.value is None:
        st.append([f"FinanceLab could not stress: {result.missing_reason}"])
    for col, w in zip("ABCDEFGHIJKL", (30, 13, 12, 10, 12, 12, 12, 12, 13, 14, 15, 8)):
        st.column_dimensions[col].width = w


def portfolio_report_workbook(m, closes, attribution: tuple[list[SectorInput], Tagged[Attribution]] | None = None,
                              stress: tuple[Fund, Shocks, Tagged[list[Outcome]]] | None = None) -> Workbook:
    wb = risk_workbook(m, closes)
    if attribution:
        _attribution_sheet(wb, *attribution)
    if stress:
        _stress_sheet(wb, *stress)

    s = wb.create_sheet("Summary", 0)
    s.append([f"Portfolio report: {m.symbol}, {m.start_date} to {m.end_date}, {m.currency}"])
    s["A1"].font = BOLD
    s.append(["Answer first: every figure below is a formula pointing at its sheet. Past data and typed "
              "assumptions, not a forecast or advice."])
    s.append([])
    _header(s, ["Figure", "Value", "Sheet"])
    n_att = len(attribution[0]) if attribution else 0
    t = 4 + n_att  # Attribution total row
    lines = [("Volatility (per year)", "=Risk!B11", PCT, "Risk"), ("Sharpe ratio", "=Risk!B12", "0.00", "Risk"),
             ("Maximum drawdown", "=Risk!B13", PCT, "Risk"), ("One-week VaR", "=Risk!B15", PCT, "Risk"),
             ("One-week expected shortfall", "=Risk!B16", PCT, "Risk")]
    if attribution:
        lines += [("Active return vs benchmark", f"=Attribution!B{t + 5}", PCT, "Attribution"),
                  ("of which allocation", f"=Attribution!F{t}", PCT, "Attribution"),
                  ("of which selection", f"=Attribution!G{t}", PCT, "Attribution"),
                  ("of which interaction", f"=Attribution!H{t}", PCT, "Attribution")]
    if stress:
        lines += [("Funding ratio, base", "=Stress!I16", PCT, "Stress"),
                  ("Funding ratio, combined shock", "=Stress!I17", PCT, "Stress"),
                  ("Largest single-shock fall in funding ratio", "=MIN(Stress!J18:J20)", PCT, "Stress")]
    for i, (label, formula, fmt, sheet) in enumerate(lines, start=5):
        s.append([label, formula, sheet])
        s[f"B{i}"].number_format = fmt
    s.append([])
    s.append(["Not included: " + ", ".join(x for x, on in (("attribution", attribution), ("stress", stress)) if not on)]
             if not (attribution and stress) else ["Blue = input, black = formula; Check cells compare Excel with FinanceLab."])
    s.column_dimensions["A"].width, s.column_dimensions["B"].width = 44, 14
    return wb
