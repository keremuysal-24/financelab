"""Spending as an Excel workbook with live formulas, the way an FP&A analyst would hand it over.

Transactions (blue: from the bank file; category, role and group from FinanceLab's rules) feed every other number
through SUMIFS, so re-labelling a row's group in Excel moves it everywhere. A check row compares each month's total
with FinanceLab's own figure: it should read 0.00.
"""

from openpyxl import Workbook
from openpyxl.utils import get_column_letter as col

from financelab.reports.dcf_workbook import BOLD, INPUT, NUM, PCT
from financelab.services.spending import Row, SpendingReport

MONTH = "mmm yy"
T = "Transactions"


def spending_workbook(report: SpendingReport, rows: list[Row]) -> Workbook:
    wb = Workbook()
    _transactions(wb.active, rows)
    months = [m.summary.month for m in report.months]
    total_row = _groups(wb.create_sheet("Groups"), report, months)
    _summary(wb.create_sheet("Summary"), months, total_row)
    _notes(wb.create_sheet("Notes"), report)
    return wb


def _transactions(ws, rows: list[Row]) -> None:
    ws.title = T
    ws.append(["Date", "Month", "Payee", "Description", "Amount", "Category", "Role", "Group", "Kind", "Spending"])
    for c in ws[1]:
        c.font = BOLD
    for i, r in enumerate(rows, start=2):
        t = r.transaction
        ws.append([t.booked, f"=DATE(YEAR(A{i}),MONTH(A{i}),1)", t.counterparty, t.description, t.amount.amount,
                   r.category, r.role, r.group, r.kind, f'=IF(G{i}="spending",-E{i},0)'])
        for x in "ACDE":
            ws[f"{x}{i}"].font = INPUT
        for x in "CDFH":  # text from the bank file or your rules: never a formula, even if it starts with "="
            ws[f"{x}{i}"].data_type = "s"
        ws[f"A{i}"].number_format, ws[f"B{i}"].number_format = "yyyy-mm-dd", MONTH
        ws[f"E{i}"].number_format = ws[f"J{i}"].number_format = NUM
    ws.freeze_panes = "A2"
    for x, w in zip("ABCDEFGHIJ", (12, 9, 30, 50, 12, 20, 10, 22, 9, 12)):
        ws.column_dimensions[x].width = w


def _groups(ws, report: SpendingReport, months) -> int:
    """Groups x months; returns the row number of the total."""
    ccy = report.currency
    ws.append([f"Spending by group, {ccy} (money out less refunds; own transfers and investments left out)"])
    ws["A1"].font = BOLD
    ws.append([])
    ws.append(["Group", "Kind", *months])
    for c in ws[3]:
        c.font = BOLD
    for i in range(len(months)):
        ws.cell(3, 3 + i).number_format = MONTH
    kinds = {}
    for m in report.months:
        kinds |= {g.group: g.kind for g in m.groups.groups}
    names = [g for g in report.groups if g in kinds] + [g for g in kinds if g not in report.groups]
    first = 4
    for r, name in enumerate(names, start=first):
        ws.append([name, kinds[name]])
        for i in range(len(months)):
            c = col(3 + i)
            ws[f"{c}{r}"] = f"=SUMIFS({T}!$J:$J,{T}!$H:$H,$A{r},{T}!$B:$B,{c}$3)"
            ws[f"{c}{r}"].number_format = NUM
    last = first + len(names) - 1
    total, fixed, variable, share, app, check = range(last + 1, last + 7)
    for r, label in ((total, "Total spending"), (fixed, "Fixed"), (variable, "Variable"), (share, "Fixed share"),
                     (app, "FinanceLab total (pasted)"), (check, "Check: total − FinanceLab (should be 0.00)")):
        ws[f"A{r}"] = label
    ws[f"A{total}"].font = BOLD
    for i, m in enumerate(report.months):
        c = col(3 + i)
        ws[f"{c}{total}"] = f"=SUM({c}{first}:{c}{last})"
        ws[f"{c}{fixed}"] = f'=SUMIF($B${first}:$B${last},"fixed",{c}{first}:{c}{last})'
        ws[f"{c}{variable}"] = f"={c}{total}-{c}{fixed}"
        ws[f"{c}{share}"] = f'=IF({c}{total}=0,"n/a",{c}{fixed}/{c}{total})'
        ws[f"{c}{app}"] = m.summary.spending.amount
        ws[f"{c}{check}"] = f"=ROUND({c}{total}-{c}{app},2)"
        for r in (total, fixed, variable, app, check):
            ws[f"{c}{r}"].number_format = NUM
        ws[f"{c}{share}"].number_format = PCT
        ws[f"{c}{app}"].font = INPUT
        ws[f"{c}{total}"].font = BOLD

    # Variance for the latest month against the 3 months before, only when those 3 months are all in the file
    n = len(months)
    v = 3 + n + 1  # one empty column, then: 3-month average, change
    ws.cell(3, v, f"3-month avg before {months[-1]:%b %y}").font = BOLD
    ws.cell(3, v + 1, "Δ vs avg").font = BOLD
    consecutive = n >= 4 and all(
        (months[k].year * 12 + months[k].month) - (months[k - 1].year * 12 + months[k - 1].month) == 1 for k in range(n - 3, n))
    for r in range(first, total + 1):
        if consecutive:
            a, b, lastc = col(3 + n - 4), col(3 + n - 2), col(3 + n - 1)
            ws.cell(r, v, f"=AVERAGE({a}{r}:{b}{r})").number_format = NUM
            ws.cell(r, v + 1, f"={lastc}{r}-{col(v)}{r}").number_format = NUM
        else:
            ws.cell(r, v, "n/a: fewer than 3 earlier months in the file")
    ws.column_dimensions["A"].width = 40
    for i in range(n + 3):
        ws.column_dimensions[col(3 + i)].width = 12
    ws.freeze_panes = "C4"
    return total


def _summary(ws, months, total_row: int) -> None:
    ws.append(["Month", "Income", "Spending", "Net", "Savings rate"])
    for c in ws[1]:
        c.font = BOLD
    for i, m in enumerate(months, start=2):
        g = col(3 + i - 2)
        ws.append([m, f'=SUMIFS({T}!$E:$E,{T}!$G:$G,"income",{T}!$B:$B,A{i})', f"=Groups!{g}{total_row}",
                   f"=B{i}-C{i}", f'=IF(B{i}>0,D{i}/B{i},"n/a: no income")'])
        ws[f"A{i}"].number_format = MONTH
        for x in "BCD":
            ws[f"{x}{i}"].number_format = NUM
        ws[f"E{i}"].number_format = PCT
    for x, w in zip("ABCDE", (10, 14, 14, 14, 16)):
        ws.column_dimensions[x].width = w


def _notes(ws, report: SpendingReport) -> None:
    for line in (
        ["Source: your uploaded bank statement (personal data: keep this file private)."],
        [f"Currency: {report.currency}. Amounts are signed on Transactions: negative = money out."],
        ["Blue = from the bank file or pasted from FinanceLab; black = formula."],
        ["Category, role and group come from FinanceLab's rules (yours first, then the defaults). Edit Group on a row to move it."],
        ["Role: spending = money out, or a refund from someone you also paid in the file; income = other money in;"
         " own = own transfers and investments (in neither total)."],
        ["Savings rate = (income − spending) ÷ income; n/a in a month without income."],
        ["Δ vs avg = latest month − the average of the 3 months before it."],
        [f"Categorised share of money spent: {report.categorised_share.value:.2%}" if report.categorised_share.value is not None
         else "Categorised share: n/a"],
    ):
        ws.append(line)
    ws.column_dimensions["A"].width = 120
