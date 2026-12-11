"""Bear / base / bull as one Excel sheet with live formulas: change a driver and the value per share follows.

Layout like an analyst's scenario tab: shared inputs (blue, typed), the two scenario drivers per case
(blue), then the forecast and DCF per case in formulas only. The formulas mirror core.company.forecast
(growth fades in a straight line from the starting growth to terminal growth) and core.valuation.dcf.
A Check row ties each case to FinanceLab's own answer.
"""

from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from financelab.reports.dcf_workbook import BOLD, INPUT, NUM, PCT, _name
from financelab.services.company_valuation import CompanyValuation
from financelab.services.scenarios import Scenario


def scenarios_workbook(v: CompanyValuation, cases: list[Scenario], mid_year: bool) -> Workbook:
    """v: the base-case valuation (its forecast must be present); cases: bear, base, bull from dcf_scenarios."""
    n = len(v.forecast.value)
    wb = Workbook()
    ws = wb.active
    ws.title = "Scenarios"
    ws.append([f"{v.name}: scenarios (amounts in {v.currency})", None, None, None, f"as of {v.as_of}"])
    ws["A1"].font = BOLD
    ws.append(["Blue = typed input, black = formula. Bull adds your shifts to starting growth and EBIT margin, bear takes them off."])

    ws.append([])
    ws.append(["Shared input", "Value", None, None, "Provenance / source"])
    for c in ws[ws.max_row]:
        c.font = BOLD
    d, last = v.drivers, v.history[-1]["revenue"]
    shared = [  # (label, name, value, format, tagged)
        ("Last fiscal year revenue", "Revenue0", last.value, NUM, last),
        ("Terminal growth", "Growth", v.terminal_growth.value, PCT, v.terminal_growth),
        ("WACC", "WACC", v.wacc.value, PCT, v.wacc),
        ("Tax rate", "Tax", d.tax_rate.value, PCT, d.tax_rate),
        ("D&A % of revenue", "DA", d.d_and_a_pct.value, PCT, d.d_and_a_pct),
        ("CapEx % of revenue", "Capex", d.capex_pct.value, PCT, d.capex_pct),
        ("NWC % of revenue change", "NWC", d.nwc_pct_of_change.value, PCT, d.nwc_pct_of_change),
        ("Net debt", "NetDebt", v.net_debt.value.amount, NUM, v.net_debt),
        ("Minority interest", "Minority", v.minority_interest.value.amount, NUM, v.minority_interest),
        ("Associates", "Associates", v.associates.value.amount, NUM, v.associates),
        ("Diluted shares", "Shares", v.diluted_shares.value, "#,##0", v.diluted_shares),
    ]
    for label, name, value, fmt, t in shared:
        ws.append([label, value, None, None, f"{t.provenance.value}: {t.source or ''}"])
        ws.cell(ws.max_row, 2).font, ws.cell(ws.max_row, 2).number_format = INPUT, fmt
        _name(wb, name, f"Scenarios!$B${ws.max_row}")
    ws.append(["Discount offset (mid-year + years since FY-end)", (0.5 if mid_year else 0) + float(v.elapsed_years), None, None,
               "ASSUMPTION / CALCULATED: year t is discounted at t minus this"])
    ws.cell(ws.max_row, 2).font, ws.cell(ws.max_row, 2).number_format = INPUT, "0.000"
    _name(wb, "Offset", f"Scenarios!$B${ws.max_row}")

    ws.append([])
    ws.append(["Case"] + [c.name.capitalize() for c in cases])
    for c in ws[ws.max_row]:
        c.font = BOLD
    cols = [get_column_letter(2 + i) for i in range(len(cases))]
    ws.append(["Starting revenue growth"] + [c.start_growth.value for c in cases])
    g0 = ws.max_row
    ws.append(["EBIT margin"] + [c.ebit_margin.value for c in cases])
    m0 = ws.max_row
    for r in (g0, m0):
        for col in cols:
            ws[f"{col}{r}"].font, ws[f"{col}{r}"].number_format = INPUT, PCT

    def block(label: str, formula, fmt: str) -> list[int]:
        """One row per forecast year; formula(col, year, row) -> Excel formula. Returns the rows."""
        rows = []
        for t in range(1, n + 1):
            ws.append([f"{label}, year {t}"] + [formula(col, t, ws.max_row + 1) for col in cols])
            for col in cols:
                ws[f"{col}{ws.max_row}"].number_format = fmt
            rows.append(ws.max_row)
        return rows

    ws.append([])
    fade = lambda col, t: f"Growth" if n == 1 else f"{col}${g0}+(Growth-{col}${g0})*{t - 1}/{n - 1}"  # noqa: E731
    growth = block("Revenue growth", lambda col, t, r: f"={fade(col, t)}", PCT)
    revenue = block("Revenue", lambda col, t, r: f"={'Revenue0' if t == 1 else f'{col}{r - 1}'}*(1+{col}{growth[t - 1]})", NUM)
    prev = lambda col, t: "Revenue0" if t == 1 else f"{col}{revenue[t - 2]}"  # noqa: E731
    fcff = block("FCFF", lambda col, t, r: (
        f"={col}${m0}*{col}{revenue[t - 1]}*(1-Tax)+DA*{col}{revenue[t - 1]}-Capex*{col}{revenue[t - 1]}"
        f"-NWC*({col}{revenue[t - 1]}-{prev(col, t)})"), NUM)
    pv = block("PV of FCFF", lambda col, t, r: f"={col}{fcff[t - 1]}/(1+WACC)^({t}-Offset)", NUM)

    ws.append([])  # openpyxl doesn't count a blank row in max_row, so anchor on the last PV row
    s = pv[-1] + 2
    summary = [
        ("Sum of PV of FCFF", lambda col: f"=SUM({col}{pv[0]}:{col}{pv[-1]})", NUM),
        ("PV of terminal value", lambda col: f"={col}{fcff[-1]}*(1+Growth)/(WACC-Growth)/(1+WACC)^({n}-Offset)", NUM),
        ("Enterprise value", lambda col: f"={col}{s}+{col}{s + 1}", NUM),
        ("Equity value", lambda col: f"={col}{s + 2}-NetDebt-Minority+Associates", NUM),
        ("Value per share", lambda col: f"={col}{s + 3}/Shares", NUM),
    ]
    for label, f, fmt in summary:
        ws.append([label] + [f(col) for col in cols])
        for col in cols:
            ws[f"{col}{ws.max_row}"].number_format = fmt
    ws.cell(s + 4, 1).font = BOLD
    ws.append(["FinanceLab value per share"] + [c.value_per_share.value.amount if c.value_per_share.value else None for c in cases])
    for col in cols:
        ws[f"{col}{ws.max_row}"].font, ws[f"{col}{ws.max_row}"].number_format = INPUT, NUM
    # half a cent: any bigger gap means the sheet's formulas drifted from the app's
    ws.append(["Check"] + [f'=IF(ISNUMBER({col}{s + 5}),IF(ABS({col}{s + 4}-{col}{s + 5})<0.005,"OK","CHECK"),"n/a")' for col in cols])
    for col, width in zip("ABCDE", (44, 18, 18, 18, 60)):
        ws.column_dimensions[col].width = width
    return wb
