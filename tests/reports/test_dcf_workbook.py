"""DCF Excel export. Illustrative inputs chosen so the answer can be checked on paper:

FCFF 100 in years 1 and 2, WACC 10%, terminal growth 0%, net debt 200, 10 shares.
  PV year 1 = 100 / 1.1 = 90.91; PV year 2 = 100 / 1.21 = 82.64
  TV = 100 x 1.00 / (0.10 - 0) = 1,000; PV of TV = 1,000 / 1.21 = 826.45
  EV = 1,000 (a flat 100 forever at 10%); equity = 1,000 - 200 = 800; per share = 80
"""

from datetime import date
from decimal import Decimal
from io import BytesIO

from openpyxl import load_workbook

from financelab.core.valuation import GROWTH_STEPS, WACC_STEPS, dcf
from financelab.core.values import Money, Provenance, Tagged
from financelab.reports.dcf_workbook import dcf_workbook


def eur(x: str) -> Money:
    return Money(Decimal(x), "EUR")


def _book():
    forecast = [eur("100"), eur("100")]
    result = dcf(forecast, Decimal("0.10"), Decimal("0"), eur("200"), eur("0"), Decimal("10")).value
    wb = dcf_workbook(
        company="Example NV (illustrative)", currency="EUR", as_of=date(2026, 12, 9),
        forecast=Tagged(forecast, Provenance.ESTIMATED, source="driver forecast"),
        wacc=Tagged(Decimal("0.10"), Provenance.ASSUMPTION, source="your input"),
        terminal_growth=Tagged(Decimal("0"), Provenance.ASSUMPTION, source="your input"),
        net_debt=Tagged(eur("200"), Provenance.SOURCED, source="annual report 2025"),
        minority_interest=Tagged(eur("0"), Provenance.ASSUMPTION, source="none reported"),
        associates=Tagged(eur("0"), Provenance.ASSUMPTION, source="none reported"),
        diluted_shares=Tagged(Decimal("10"), Provenance.SOURCED, source="annual report 2025"),
        mid_year=False, elapsed_years=Decimal(0), result=result,
    )
    buf = BytesIO()
    wb.save(buf)  # a real round trip: what the user downloads
    return result, load_workbook(BytesIO(buf.getvalue()))


def test_hand_example_matches_core_dcf():
    result, _ = _book()
    assert result.enterprise_value.amount == Decimal(1000)
    assert result.value_per_share.amount == Decimal(80)


def test_sheets_keep_inputs_calculations_and_outputs_apart():
    _, wb = _book()
    assert wb.sheetnames == ["Inputs", "DCF", "Sensitivity"]


def test_inputs_are_values_with_provenance():
    _, wb = _book()
    rows = {r[0]: r for r in wb["Inputs"].iter_rows(values_only=True) if r[0]}
    assert rows["WACC"][1] == 0.1 and rows["WACC"][3] == "ASSUMPTION"
    assert rows["Net debt"][1] == 200 and rows["Net debt"][4] == "annual report 2025"


def test_calculations_are_live_formulas_not_pasted_values():
    _, wb = _book()
    formulas = [c.value for row in wb["DCF"].iter_rows() for c in row
                if isinstance(c.value, str) and c.value.startswith("=")]
    assert any("WACC" in f for f in formulas) and any("NetDebt" in f for f in formulas)
    assert "WACC" in wb.defined_names and "FCFF" in wb.defined_names


def test_check_cell_ties_to_financelab_value():
    _, wb = _book()
    rows = {r[0].value: r for r in wb["DCF"].iter_rows() if r[0].value}
    assert rows["FinanceLab value per share"][1].value == 80
    assert rows["Check"][1].value.startswith("=IF(ABS(")


def test_summary_formulas_point_at_their_own_rows():
    _, wb = _book()
    row = {r[0].value: r[0].row for r in wb["DCF"].iter_rows() if r[0].value}
    per_share = wb["DCF"].cell(row["Value per share"], 2).value
    assert per_share == f"=B{row['Equity value']}/B{row['Diluted shares']}"
    assert wb["DCF"].cell(row["Enterprise value"], 2).value == (
        f"=B{row['Sum of PV of FCFF']}+B{row['PV of terminal value']}")


def test_sensitivity_grid_is_formulas_around_the_base_case():
    _, wb = _book()
    ws = wb["Sensitivity"]
    cells = [[c.value for c in row] for row in ws.iter_rows(min_row=5, max_row=4 + len(WACC_STEPS),
                                                            min_col=2, max_col=1 + len(GROWTH_STEPS))]
    assert all(str(v).startswith("=IF(") for row in cells for v in row)
