"""Illustrative fund, not real data. Hand example (as tests/core/test_pension.py): assets 220, asset duration 0,
100 paid in years 1 and 2 at 0%: PV 200, funding ratio 110%, modified duration (1 x 100 + 2 x 100) / 200 = 1.5."""

from decimal import Decimal as D
from io import BytesIO

from openpyxl import load_workbook

from financelab.core.pension import funding
from financelab.core.values import Money
from financelab.reports.funding_workbook import funding_workbook
from financelab.services.pension import FundingExport


def book(flat=D(0), zeros=(D(0), D(0))):
    f = funding(Money(D(220), "EUR"), D(0), Money(D(100), "EUR"), 2, D(0)).value
    buf = BytesIO()
    funding_workbook(FundingExport(Money(D(220), "EUR"), D(0), Money(D(100), "EUR"), flat, list(zeros), None,
                                   None if flat is not None else "illustrative curve", f)).save(buf)
    return load_workbook(BytesIO(buf.getvalue()))


def test_one_row_per_year_of_formulas():
    s = book()["Liabilities"]
    assert [s[f"{c}6"].value for c in "ABCDEF"] == [
        2, "=AnnualPayment", "=DiscountRate", "=1/(1+C6)^A6", "=B6*D6", "=A6*B6/(1+C6)^(A6+1)"]
    labels = {s[f"A{r}"].value: r for r in range(1, s.max_row + 1)}
    assert s[f"B{labels['Liabilities, present value']}"].value == "=SUM(E5:E6)"
    assert s[f"B{labels['Funding ratio (dekkingsgraad)']}"].value == "=Assets/PVL"


def test_shocks_reprice_every_payment_and_check_ties_to_financelab():
    s = book()["Liabilities"]
    up = next(r for r in range(1, s.max_row + 1) if s[f"A{r}"].value == 0.01)
    assert s[f"C{up}"].value == f"=SUMPRODUCT($B$5:$B$6/(1+$C$5:$C$6+A{up})^$A$5:$A$6)"
    assert s[f"B{up}"].value == f"=Assets*(1-AssetDuration*A{up})"
    check = next(r for r in range(1, s.max_row + 1) if s[f"A{r}"].value == "Check")
    assert s[f"B{check - 1}"].value == 1.1 and "FundingRatio" in s[f"B{check}"].value


def test_on_the_curve_the_rates_are_blue_inputs_not_a_flat_name():
    wb = book(flat=None, zeros=(D(0), D("0.1")))
    s = wb["Liabilities"]
    assert s["C6"].value == 0.1 and s["C6"].font.color.rgb.endswith("0000FF")
    assert "DiscountRate" not in wb.defined_names
