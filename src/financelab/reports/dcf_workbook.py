"""DCF as an Excel workbook with live formulas: change an input and every figure recalculates.

Three sheets, as in an analyst's model: Inputs (blue: values typed in, with provenance),
DCF (black: formulas only) and Sensitivity (value per share over WACC x terminal growth).
The formulas mirror core.valuation.dcf; a Check cell ties the sheet to FinanceLab's own answer.
"""

from datetime import date
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.workbook.defined_name import DefinedName

from financelab.core.valuation import GROWTH_STEPS, WACC_STEPS, DCFResult
from financelab.core.values import Money, Tagged

INPUT = Font(color="0000FF")  # banker convention: blue = typed in, black = formula
BOLD = Font(bold=True)
PCT, NUM = "0.00%", "#,##0.00"


def _name(wb: Workbook, name: str, ref: str) -> None:
    wb.defined_names[name] = DefinedName(name, attr_text=ref)


def dcf_workbook(
    company: str, currency: str, as_of: date,
    forecast: Tagged[list[Money]], wacc: Tagged[Decimal], terminal_growth: Tagged[Decimal],
    net_debt: Tagged[Money], minority_interest: Tagged[Money], associates: Tagged[Money],
    diluted_shares: Tagged[Decimal], mid_year: bool, elapsed_years: Decimal, result: DCFResult,
) -> Workbook:
    """Build the workbook from the same inputs core.valuation.dcf was given, plus its result."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Inputs"
    ws.append([f"{company}: DCF inputs", None, None, None, f"as of {as_of}; amounts in {currency}"])
    ws["A1"].font = BOLD
    ws.append(["Input", "Value", "Unit", "Provenance", "Source"])
    for c in ws[2]:
        c.font = BOLD
    money = lambda t: t.value.amount  # noqa: E731
    rows = [  # (label, defined name, value, unit, format, tagged)
        ("WACC", "WACC", wacc.value, "%", PCT, wacc),
        ("Terminal growth", "Growth", terminal_growth.value, "%", PCT, terminal_growth),
        ("Net debt", "NetDebt", money(net_debt), currency, NUM, net_debt),
        ("Minority interest", "Minority", money(minority_interest), currency, NUM, minority_interest),
        ("Associates", "Associates", money(associates), currency, NUM, associates),
        ("Diluted shares", "Shares", diluted_shares.value, "shares", "#,##0", diluted_shares),
    ]
    for label, name, value, unit, fmt, t in rows:
        ws.append([label, value, unit, t.provenance.value, t.source])
        cell = ws.cell(ws.max_row, 2)
        cell.font, cell.number_format = INPUT, fmt
        _name(wb, name, f"Inputs!$B${ws.max_row}")
    # The model's timing choices, not market inputs: dcf() discounts year t at t - MidYear - Elapsed, the TV at N - MidYear - Elapsed.
    ws.append(["Mid-year adjustment", Decimal("0.5") if mid_year else 0, "years", "ASSUMPTION",
               "0.5 = cash arrives through the year; 0 = at year-end"])
    _name(wb, "MidYear", f"Inputs!$B${ws.max_row}")
    ws.append(["Years since fiscal year-end", elapsed_years, "years", "CALCULATED",
               "valuation date minus the last fiscal year-end, / 365"])
    _name(wb, "Elapsed", f"Inputs!$B${ws.max_row}")
    for r in (ws.max_row - 1, ws.max_row):
        ws.cell(r, 2).font, ws.cell(r, 2).number_format = INPUT, "0.000"

    ws.append([])
    ws.append(["Forecast year", "FCFF", "Unit", "Provenance", "Source"])
    for c in ws[ws.max_row]:
        c.font = BOLD
    first = ws.max_row + 1
    for t, f in enumerate(forecast.value, start=1):
        ws.append([t, f.amount, currency, forecast.provenance.value, forecast.source])
        ws.cell(ws.max_row, 2).font, ws.cell(ws.max_row, 2).number_format = INPUT, NUM
    last = ws.max_row
    _name(wb, "Years", f"Inputs!$A${first}:$A${last}")
    _name(wb, "FCFF", f"Inputs!$B${first}:$B${last}")
    for col, width in zip("ABCDE", (28, 22, 10, 14, 60)):
        ws.column_dimensions[col].width = width

    d = wb.create_sheet("DCF")
    d.append([f"{company}: DCF ({currency})"])
    d["A1"].font = BOLD
    d.append(["Year", "FCFF", "Discount exponent", "Discount factor", "PV of FCFF"])
    for c in d[2]:
        c.font = BOLD
    top = d.max_row + 1
    for i in range(last - first + 1):
        r = d.max_row + 1
        d.append([f"=Inputs!A{first + i}", f"=Inputs!B{first + i}", f"=A{r}-MidYear-Elapsed",
                  f"=1/(1+WACC)^C{r}", f"=B{r}*D{r}"])
        for col, fmt in zip("BCDE", (NUM, "0.000", "0.0000", NUM)):
            d[f"{col}{r}"].number_format = fmt
    bottom = d.max_row
    d.append([])  # blank row; openpyxl doesn't count it in max_row, so don't derive rows from max_row here
    s = bottom + 2  # first summary row
    summary = [
        ("Sum of PV of FCFF", f"=SUM(E{top}:E{bottom})", NUM),
        ("Terminal value (end of last year)", f"=INDEX(FCFF,ROWS(FCFF))*(1+Growth)/(WACC-Growth)", NUM),
        ("PV of terminal value", f"=B{s + 1}/(1+WACC)^(ROWS(FCFF)-MidYear-Elapsed)", NUM),
        ("Enterprise value", f"=B{s}+B{s + 2}", NUM),
        ("Less: net debt", "=-NetDebt", NUM),
        ("Less: minority interest", "=-Minority", NUM),
        ("Add: associates", "=Associates", NUM),
        ("Equity value", f"=SUM(B{s + 3}:B{s + 6})", NUM),
        ("Diluted shares", "=Shares", "#,##0"),
        ("Value per share", f"=B{s + 7}/B{s + 8}", NUM),
        ("Terminal value share of EV", f"=B{s + 2}/B{s + 3}", PCT),
        ("FinanceLab value per share", result.value_per_share.amount, NUM),
        # Tolerance of half a cent: the app rounds nothing, so any bigger gap means the sheet's formulas drifted.
        ("Check", f'=IF(ABS(B{s + 9}-B{s + 11})<0.005,"OK","CHECK: sheet differs from FinanceLab")', None),
    ]
    for label, value, fmt in summary:
        d.append([label, value])
        if fmt:
            d.cell(d.max_row, 2).number_format = fmt
    for r in (s + 3, s + 7, s + 9):
        d.cell(r, 1).font = d.cell(r, 2).font = BOLD
    d.cell(s + 11, 2).font = INPUT  # pasted from the app, so it doesn't move with the inputs
    for col, width in zip("ABCDE", (34, 22, 18, 16, 22)):
        d.column_dimensions[col].width = width

    g = wb.create_sheet("Sensitivity")
    g.append([f"{company}: value per share ({currency}) by WACC (rows) and terminal growth (columns)"])
    g["A1"].font = BOLD
    g.append(["Every cell re-runs the full DCF from the Inputs sheet; n/a where growth is not below WACC."])
    g.append([])
    g.append(["WACC \\ growth"] + [f"=Growth{step:+}" for step in GROWTH_STEPS])
    for i, dw in enumerate(WACC_STEPS):
        r = 5 + i
        cells = [f"=WACC{dw:+}"]
        for j in range(len(GROWTH_STEPS)):
            col = chr(ord("B") + j)
            w, gr = f"$A{r}", f"{col}$4"
            cells.append(
                f'=IF({gr}>={w},"n/a",(SUMPRODUCT(FCFF/(1+{w})^(Years-MidYear-Elapsed))'
                f"+INDEX(FCFF,ROWS(FCFF))*(1+{gr})/({w}-{gr})/(1+{w})^(ROWS(FCFF)-MidYear-Elapsed)"
                f"-NetDebt-Minority+Associates)/Shares)"
            )
        g.append(cells)
    for row in g.iter_rows(min_row=4, max_row=4 + len(WACC_STEPS)):
        for c in row:
            c.number_format = PCT if c.row == 4 or c.column == 1 else NUM
            if c.row == 4 or c.column == 1:
                c.font = BOLD
    g.column_dimensions["A"].width = 16
    return wb
