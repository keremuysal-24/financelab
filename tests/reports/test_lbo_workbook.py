"""LBO Excel export, on the illustrative worked example in tests/core/test_lbo.py (IRR 20.50%)."""

from decimal import Decimal as D
from io import BytesIO

from openpyxl import load_workbook

from financelab.core.lbo import MULTIPLE_STEPS, lbo
from financelab.reports.lbo_workbook import lbo_workbook
from tests.core.test_lbo import BASE


def _book():
    result = lbo(BASE).value
    buf = BytesIO()
    lbo_workbook(BASE, result).save(buf)  # a real round trip: what the user downloads
    return result, load_workbook(BytesIO(buf.getvalue()))


def _rows(ws):
    return {r[0].value: r for r in ws.iter_rows() if r[0].value}


def test_sheets_keep_inputs_calculations_and_outputs_apart():
    _, wb = _book()
    assert wb.sheetnames == ["Inputs", "LBO", "Sensitivity"]
    inputs = _rows(wb["Inputs"])
    assert inputs["Entry multiple"][1].value == 10 and inputs["Entry multiple"][3].value == "ASSUMPTION"


def test_schedule_is_formulas_with_one_column_per_year():
    _, wb = _book()
    rows = _rows(wb["LBO"])
    assert [c.value for c in rows["Debt schedule"][1:]] == ["Year 0", "Year 1", "Year 2"]
    assert rows["Net debt, closing"][3].value == "=C13-D12"  # year 2 = year 1 closing - year 2 cash
    assert rows["Interest (before tax)"][2].value == "=InterestRate*B13"  # on the opening balance
    # the earnings-stripping cap: deduct up to cap x EBITDA, carry the rest; no cap ("none") deducts it all
    assert rows["Deductible interest"][2].value == "=IF(ISNUMBER(InterestCap),MIN(C9+B11,InterestCap*C8),C9+B11)"
    assert rows["Cash to repay debt"][2].value == "=CashConversion*C8-C9+TaxRate*C10"


def test_exit_formulas_point_at_their_own_rows():
    _, wb = _book()
    s = wb["LBO"]
    row = {r[0].value: r[0].row for r in s.iter_rows() if r[0].value}
    assert s.cell(row["MOIC"], 2).value == f"=B{row['Equity out (floored at 0)']}/EntryEquity"
    assert s.cell(row["IRR"], 2).value == f"=IF(B{row['MOIC']}>0,B{row['MOIC']}^(1/Years)-1,-1)"
    assert s.cell(row["Equity gain"], 2).value == f"=B{row['Equity out (floored at 0)']}-EntryEquity"


def test_check_cell_ties_to_financelab_irr():
    result, wb = _book()
    rows = _rows(wb["LBO"])
    assert round(D(str(rows["FinanceLab IRR at the downloaded inputs"][1].value)), 4) == D("0.2050")
    assert rows["Check"][1].value.startswith("=IF(ABS(B19-B28)")
    assert "EBITDA_N" in wb.defined_names and "NetDebt_N" in wb.defined_names
    # The holding period counts the schedule's year columns (C..D for 2 years), so it can't drift from them.
    assert _rows(wb["Inputs"])["Holding period"][1].value == "=COLUMNS(LBO!C7:D7)"


def test_sensitivity_grid_is_formulas_around_the_base_case():
    _, wb = _book()
    ws = wb["Sensitivity"]
    n = len(MULTIPLE_STEPS)
    cells = [[c.value for c in row] for row in ws.iter_rows(min_row=5, max_row=4 + n, min_col=2, max_col=1 + n)]
    assert all(str(v).startswith("=IF(") for row in cells for v in row)
    assert ws["A7"].value == "=EntryMultiple+0" and ws["D4"].value == "=ExitMultiple+0"
