"""LBO as an Excel workbook with live formulas: change an input and the debt schedule, IRR and grid recalculate.

Three sheets, as in an analyst's model: Inputs (blue: typed in, every one an ASSUMPTION), LBO (black: formulas
only: entry, debt schedule, exit, value-creation bridge, checks) and Sensitivity (IRR over entry x exit multiple).
The formulas mirror core.lbo.lbo; a Check cell ties the sheet to FinanceLab's own IRR.
"""

from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName

from financelab.core.lbo import MULTIPLE_STEPS, LboInputs, LboResult
from financelab.reports.dcf_workbook import BOLD, INPUT, NUM, PCT

MULT = '0.00"x"'


def _name(wb: Workbook, name: str, ref: str) -> None:
    wb.defined_names[name] = DefinedName(name, attr_text=ref)


def lbo_workbook(i: LboInputs, result: LboResult) -> Workbook:
    ccy = i.entry_ebitda.currency
    wb = Workbook()
    ws = wb.active
    ws.title = "Inputs"
    ws.append([f"LBO inputs (amounts in {ccy})", None, None, "Every input is your assumption; illustrative, not advice."])
    ws["A1"].font = BOLD
    ws.append(["Input", "Value", "Unit", "Provenance"])
    for c in ws[2]:
        c.font = BOLD
    rows = [  # (label, defined name, value, unit, format)
        ("Entry EBITDA", "EntryEBITDA", i.entry_ebitda.amount, ccy, NUM),
        ("Entry multiple", "EntryMultiple", i.entry_multiple, "x EBITDA", MULT),
        ("Debt at entry", "Leverage", i.leverage, "x EBITDA", MULT),
        ("Interest rate", "InterestRate", i.interest_rate, "% a year", PCT),
        ("EBITDA growth", "Growth", i.ebitda_growth, "% a year", PCT),
        ("Cash conversion", "CashConversion", i.cash_conversion, "% of EBITDA", PCT),
        ("Tax rate", "TaxRate", i.tax_rate, "%", PCT),
        ("Exit multiple", "ExitMultiple", i.exit_multiple, "x EBITDA", MULT),
        # "none" = all interest deductible; 24.5% = the Dutch earnings-stripping rule (art. 15b Wet Vpb, from 2025)
        ("Interest deduction cap", "InterestCap", "none" if i.interest_cap is None else i.interest_cap, "% of EBITDA", PCT),
    ]
    for label, name, value, unit, fmt in rows:
        ws.append([label, value, unit, "ASSUMPTION"])
        ws.cell(ws.max_row, 2).font, ws.cell(ws.max_row, 2).number_format = INPUT, fmt
        _name(wb, name, f"Inputs!$B${ws.max_row}")
    # Not typed in: it counts the debt schedule's year columns, so it can't disagree with them.
    last = get_column_letter(i.years + 2)
    ws.append(["Holding period", f"=COLUMNS(LBO!C7:{last}7)", "years", "CALCULATED"])
    _name(wb, "Years", f"Inputs!$B${ws.max_row}")
    ws.append(["The debt schedule has one column per year: change the holding period in FinanceLab and download again."])
    for col, width in zip("ABCD", (22, 14, 14, 50)):
        ws.column_dimensions[col].width = width

    s = wb.create_sheet("LBO")
    s.append([f"LBO ({ccy})"])
    s["A1"].font = BOLD
    s.append(["Entry"])
    s["A2"].font = BOLD
    s.append(["Enterprise value", "=EntryMultiple*EntryEBITDA"])
    s.append(["Net debt", "=Leverage*EntryEBITDA"])
    s.append(["Equity in", "=B3-B4"])
    _name(wb, "EntryDebt", "LBO!$B$4")
    _name(wb, "EntryEquity", "LBO!$B$5")
    s.append([])
    s.append(["Debt schedule"] + [f"Year {t}" for t in range(i.years + 1)])  # row 7
    for c in s[7]:
        c.font = BOLD
    s.append(["EBITDA", "=EntryEBITDA"])  # row 8
    s.append(["Interest (before tax)", None])  # row 9
    s.append(["Deductible interest", None])  # row 10
    s.append(["Interest carried forward", 0])  # row 11
    s.append(["Cash to repay debt", None])  # row 12
    s.append(["Net debt, closing", "=EntryDebt"])  # row 13
    for t in range(1, i.years + 1):
        col, prev = get_column_letter(t + 2), get_column_letter(t + 1)
        s[f"{col}8"] = f"={prev}8*(1+Growth)"
        s[f"{col}9"] = f"=InterestRate*{prev}13"  # on the opening balance: no circularity
        s[f"{col}10"] = f"=IF(ISNUMBER(InterestCap),MIN({col}9+{prev}11,InterestCap*{col}8),{col}9+{prev}11)"
        s[f"{col}11"] = f"={col}9+{prev}11-{col}10"
        s[f"{col}12"] = f"=CashConversion*{col}8-{col}9+TaxRate*{col}10"
        s[f"{col}13"] = f"={prev}13-{col}12"
    _name(wb, "EBITDA_N", f"LBO!${last}$8")
    _name(wb, "NetDebt_N", f"LBO!${last}$13")
    for row in s.iter_rows(min_row=8, max_row=13, min_col=2):
        for c in row:
            c.number_format = NUM
    s.append([])
    s.append(["Exit"])  # row 15
    s["A15"].font = BOLD
    summary = [  # rows 16 onwards
        ("Enterprise value", "=ExitMultiple*EBITDA_N", NUM),  # 16
        ("Equity out (floored at 0)", "=MAX(0,B16-NetDebt_N)", NUM),  # 17
        ("MOIC", "=B17/EntryEquity", MULT),  # 18
        ("IRR", "=IF(B18>0,B18^(1/Years)-1,-1)", PCT),  # 19
        (None, None, None),  # 20
        ("Where the equity gain comes from", None, None),  # 21
        ("EBITDA growth", "=(EBITDA_N-EntryEBITDA)*EntryMultiple", NUM),  # 22
        ("Multiple expansion", "=(ExitMultiple-EntryMultiple)*EBITDA_N", NUM),  # 23
        ("Deleveraging", "=EntryDebt-NetDebt_N", NUM),  # 24
        ("Equity gain", "=B17-EntryEquity", NUM),  # 25
        ("Bridge check (0 unless equity wiped out)", "=B22+B23+B24-B25", NUM),  # 26
        (None, None, None),  # 27
        ("FinanceLab IRR at the downloaded inputs", result.irr, PCT),  # 28
        # Half a basis point: FinanceLab rounds nothing. A gap is expected once you change an input.
        ("Check", '=IF(ABS(B19-B28)<0.00005,"OK: matches FinanceLab","Differs: inputs changed since download, or a formula was edited")', None),  # 29
    ]
    for label, value, fmt in summary:
        s.append([label, value])
        if fmt:
            s.cell(s.max_row, 2).number_format = fmt
    for r in (5, 19, 21, 25):
        s.cell(r, 1).font = BOLD
    s.cell(28, 2).font = INPUT  # pasted from the app, so it doesn't move with the inputs
    s.column_dimensions["A"].width = 38
    for t in range(i.years + 1):
        s.column_dimensions[get_column_letter(t + 2)].width = 14

    g = wb.create_sheet("Sensitivity")
    g.append(["IRR by entry multiple (rows) and exit multiple (columns)"])
    g["A1"].font = BOLD
    g.append(["Debt and the schedule stay as on the LBO sheet; n/a where debt is at least the price (no equity cheque)."])
    g.append([])
    g.append(["In \\ out"] + [f"=ExitMultiple{d:+}" for d in MULTIPLE_STEPS])
    for k, d_in in enumerate(MULTIPLE_STEPS):
        r = 5 + k
        cells = [f"=EntryMultiple{d_in:+}"]
        for j in range(len(MULTIPLE_STEPS)):
            m_in, m_out = f"$A{r}", f"{get_column_letter(j + 2)}$4"
            cells.append(f'=IF({m_in}*EntryEBITDA-EntryDebt<=0,"n/a",'
                         f"(MAX(0,{m_out}*EBITDA_N-NetDebt_N)/({m_in}*EntryEBITDA-EntryDebt))^(1/Years)-1)")
        g.append(cells)
    for row in g.iter_rows(min_row=4, max_row=4 + len(MULTIPLE_STEPS)):
        for c in row:
            header = c.row == 4 or c.column == 1
            c.number_format = MULT if header else PCT
            if header:
                c.font = BOLD
    g.column_dimensions["A"].width = 12
    return wb
