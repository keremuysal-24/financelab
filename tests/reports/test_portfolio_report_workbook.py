"""Combined portfolio report, illustrative inputs worked by hand (Guide: combined portfolio report).

Attribution: Tech 60% / 10% vs 50% / 8%, Energy 40% / 2% vs 50% / 4%. RP = 6.8%, RB = 6.0%, active 0.8% =
allocation 0.4% + selection 0.0% + interaction 0.4%.
Stress: equities 60 (half in USD), bonds 40 (duration 5), one payment of 110 in a year at 10%: liabilities 100, base
funding ratio 100%. Rates -100 bp: bonds 42, liabilities 110 / 1.09 = 100.92, ratio 102 / 100.92 = 101.07%.
"""

import re
from decimal import Decimal as D
from io import BytesIO

from openpyxl import load_workbook

from financelab.core.attribution import brinson
from financelab.core.stress import stress
from financelab.reports.portfolio_report_workbook import portfolio_report_workbook
from financelab.services.attribution import parse_attribution
from financelab.services.pension import parse_stress
from tests.reports.test_risk_workbook import CLOSES, _book

REF = re.compile(r"(?:(\w+)!)?\$?([A-Z]{1,2})\$?(\d+)")


def _value(wb, sheet, ref):
    v = wb[sheet][ref].value
    return _eval(wb, sheet, v[1:]) if isinstance(v, str) and v.startswith("=") else float(v)


def _range(wb, sheet, a, b):
    (ca, ra), (cb, rb) = REF.fullmatch(a).groups()[1:], REF.fullmatch(b).groups()[1:]
    return [_value(wb, sheet, f"{c}{r}") for c in map(chr, range(ord(ca), ord(cb) + 1)) for r in range(int(ra), int(rb) + 1)]


def _eval(wb, sheet, expr):  # our own formulas only: arithmetic, SUM, SUMPRODUCT, MIN, IF
    expr = re.sub(r"SUMPRODUCT\(([\w$]+):([\w$]+),([\w$]+):([\w$]+)\)", lambda m: repr(sum(
        x * y for x, y in zip(_range(wb, sheet, m[1].replace("$", ""), m[2].replace("$", "")),
                              _range(wb, sheet, m[3].replace("$", ""), m[4].replace("$", ""))))), expr)
    expr = re.sub(r"(SUM|MIN)\((?:(\w+)!)?([\w$]+):([\w$]+)\)", lambda m: repr(
        (sum if m[1] == "SUM" else min)(_range(wb, m[2] or sheet, m[3].replace("$", ""), m[4].replace("$", "")))), expr)
    expr = REF.sub(lambda m: repr(_value(wb, m[1] or sheet, m[2] + m[3])), expr)
    expr = expr.replace("^", "**").replace("=0,", "==0,")
    return eval(expr, {"IF": lambda c, a, b: a if c else b})  # noqa: S307 - our own formulas, test only


def _report():
    m, _ = _book()
    rows = parse_attribution("Tech, 60, 10, 50, 8\nEnergy, 40, 2, 50, 4")
    fund, shocks = parse_stress(dict(equities="60", usd_share="50", bonds="40", bond_duration="5", payment="110",
                                     years="1", rate="10", equity_shock="-30", rate_shock="-100", eurusd_shock="10"))
    buf = BytesIO()
    portfolio_report_workbook(m, CLOSES, (rows, brinson(rows)), (fund, shocks, stress(fund, shocks))).save(buf)
    return load_workbook(BytesIO(buf.getvalue()))


def test_sheets_in_report_order():
    assert _report().sheetnames == ["Summary", "Risk", "Prices", "Attribution", "Stress"]


def test_attribution_formulas_by_hand():
    wb = _report()
    a = wb["Attribution"]
    assert [round(_value(wb, "Attribution", f"{c}6"), 10) for c in "FGHI"] == [0.004, 0.0, 0.004, 0.008]
    labels = {a[f"A{i}"].value: i for i in range(1, a.max_row + 1)}
    assert round(_value(wb, "Attribution", f"B{labels['Active return RP - RB']}"), 10) == 0.008
    assert a[f"C{labels['Portfolio return RP']}"].value == 0.068


def test_stress_formulas_match_core():
    wb = _report()
    st = wb["Stress"]
    assert round(_value(wb, "Stress", "H16"), 6) == 100 and round(_value(wb, "Stress", "I16"), 6) == 1
    assert round(_value(wb, "Stress", "I19"), 4) == round(102 / (110 / 1.09), 4)  # rates only, by hand
    for row in range(16, 21):  # every scenario, Excel's formula vs FinanceLab's core
        assert abs(_value(wb, "Stress", f"I{row}") - st[f"K{row}"].value) < 1e-9


def test_summary_points_at_the_sheets():
    wb = _report()
    s = wb["Summary"]
    cells = {s[f"A{i}"].value: s[f"B{i}"].value for i in range(5, s.max_row + 1)}
    assert cells["Volatility (per year)"] == "=Risk!B11"
    assert round(_eval(wb, "Summary", cells["Active return vs benchmark"][1:]), 10) == 0.008
    assert round(_eval(wb, "Summary", cells["Funding ratio, base"][1:]), 6) == 1


def test_report_without_attribution_or_stress_says_so():
    m, _ = _book()
    buf = BytesIO()
    portfolio_report_workbook(m, CLOSES).save(buf)
    wb = load_workbook(BytesIO(buf.getvalue()))
    assert wb.sheetnames == ["Summary", "Risk", "Prices"]
    assert "Not included: attribution, stress" in [c.value for c in wb["Summary"]["A"]]
