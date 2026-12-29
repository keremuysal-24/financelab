"""Credit view as an Excel workbook with live formulas: change a figure or a covenant limit and headroom recalculates.

Two sheets: Inputs (blue: report figures and typed values, with provenance) and Credit (black: formulas only).
The formulas mirror core.credit; the Check column ties each headroom to FinanceLab's own answer.
"""

from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from financelab.core.credit import CovenantTest
from financelab.core.values import Money, Provenance, Tagged
from financelab.reports.dcf_workbook import BOLD, INPUT, NUM, PCT
from financelab.services.credit import CreditReport

MULT = '0.00"x"'
NA = "n/a"  # text, so every formula checks ISNUMBER first and a gap never counts as 0
ITEMS = (("EBIT", "ebit"), ("D&A", "d_and_a"), ("EBITDA", "ebitda"), ("Net debt", "net_debt"), ("Interest expense", "interest"))


def _millions(t: Tagged[Money]):
    return NA if t.value is None else t.value.amount / 1_000_000


def _bold(ws: Worksheet, row: int) -> None:
    for c in ws[row]:
        c.font = BOLD


def _both(a: str, b: str, then: str) -> str:
    return f'IF(AND(ISNUMBER({a}),ISNUMBER({b})),{then},"{NA}")'


def credit_workbook(r: CreditReport) -> Workbook:
    n = len(r.years)
    cols = [get_column_letter(i + 2) for i in range(n)]
    last = cols[-1]
    ends = [str(y.period_end) for y in r.years]
    wb = Workbook()
    ws = wb.active
    ws.title = "Inputs"
    ws.append([f"{r.name}: credit inputs ({r.currency} millions)"])
    ws.append(["Fiscal year ending", *ends, "Provenance (latest year)", "Source (latest year)"])
    for label, key in ITEMS:  # rows 3-7
        row = ws.max_row + 1
        latest = getattr(r.years[-1], key)
        ws.append([label, *(_millions(getattr(y, key)) for y in r.years), str(latest.provenance),
                   latest.source if latest.value is not None else latest.missing_reason])
        for col, y in zip(cols, r.years):
            cell = ws[f"{col}{row}"]
            cell.number_format, cell.font = NUM, INPUT
            if key == "ebitda" and y.ebitda.value is not None and y.ebitda.provenance is Provenance.CALCULATED:
                cell.value, cell.font = f"={col}3+{col}4", None
    ws.append([])
    ws.append(["Covenant limits (typed: they are in the loan agreement, not the annual report)"])
    for label, t in (("Maximum net debt / EBITDA", r.max_leverage), ("Minimum EBITDA / interest", r.min_cover)):  # rows 10, 11
        ws.append([label, NA if t.value is None else t.value])
        ws.cell(ws.max_row, 2).font, ws.cell(ws.max_row, 2).number_format = INPUT, MULT
        ws.cell(ws.max_row, n + 2).value = str(t.provenance)
    for row in (1, 2, 9):
        _bold(ws, row)

    s = wb.create_sheet("Credit")
    s.append([f"{r.name}: leverage, cover and covenant headroom"])
    s.append(["Fiscal year ending", *ends])
    for label, top, bottom in (("Net debt / EBITDA", 6, 5), ("EBITDA / interest", 5, 7), ("EBIT / interest", 3, 7)):  # rows 3-5
        cells = []
        for col in cols:
            a, b = f"Inputs!{col}{top}", f"Inputs!{col}{bottom}"
            cells.append("=" + _both(a, b, f'IF({b}>0,{a}/{b},"{NA}")'))
        s.append([label, *cells])
        for col in cols:
            s[f"{col}{s.max_row}"].number_format = MULT
    s.append([])
    s.append(["Covenant, latest year", "Limit", "Actual", "EBITDA floor", "Headroom", "Status", "FinanceLab headroom", "Check"])  # row 7
    ebitda, debt, interest = f"Inputs!{last}5", f"Inputs!{last}6", f"Inputs!{last}7"
    tests = (("Net debt / EBITDA", "Inputs!B10", 3, debt, f"{debt}/Inputs!B10", r.leverage_test),
             ("EBITDA / interest", "Inputs!B11", 4, interest, f"{interest}*Inputs!B11", r.cover_test))
    for label, limit, ratio_row, burden, floor, test in tests:  # rows 8, 9
        k = s.max_row + 1
        s.append([
            label, f"={limit}", f"={last}{ratio_row}",
            "=" + _both(limit, burden, f'IF({burden}>0,{floor},"{NA}")'),
            "=" + _both(f"D{k}", ebitda, f'IF({ebitda}>0,1-D{k}/{ebitda},"{NA}")'),
            f'=IF(ISNUMBER(E{k}),IF(E{k}<0,"breach","ok"),IF(ISNUMBER({limit}),'
            f'IF(AND(ISNUMBER({burden}),ISNUMBER({ebitda})),IF({burden}>0,"breach","not applicable"),"unknown"),"not set"))',
            _headroom(test),
            f'=IF(AND(ISNUMBER(E{k}),ISNUMBER(G{k})),IF(ABS(E{k}-G{k})<0.00005,"OK","Differs"),IF(E{k}=G{k},"OK","Differs"))',
        ])
        for col, fmt in zip("BCDEG", (MULT, MULT, NUM, PCT, PCT)):
            s[f"{col}{k}"].number_format = fmt
        s[f"G{k}"].font = INPUT  # pasted from the app, so it doesn't move with the inputs
    s.append([])
    s.append([f"Room for more debt ({r.currency} millions)",
              f'=IF(ISNUMBER(Inputs!B10),{_both(debt, ebitda, f"""IF({ebitda}>0,Inputs!B10*{ebitda}-{debt},"{NA}")""")},"{NA}")'])
    s["B11"].number_format = NUM
    s.append(["Headroom = 1 - EBITDA floor / EBITDA: the fall in EBITDA that reaches the limit, net debt and interest unchanged."])
    s.append(["\"Differs\" is expected once you change an input. Loan agreements define EBITDA and debt their own way; check them."])
    for row in (1, 2, 7):
        _bold(s, row)
    for sheet in (ws, s):
        sheet.column_dimensions["A"].width = 36
        for i in range(2, 10):
            sheet.column_dimensions[get_column_letter(i)].width = 20
    return wb


def _headroom(test: CovenantTest | None):
    return NA if test is None or test.headroom.value is None else test.headroom.value
