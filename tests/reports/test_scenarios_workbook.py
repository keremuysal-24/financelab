"""Scenario Excel export. Illustrative inputs, worked on paper:

Revenue 100, terminal growth 0%, WACC 10%, no tax/D&A/CapEx/NWC, 2 forecast years, no debt, 1 share.
Base: growth 10% then 0% -> revenue 110, 110; margin 20% -> FCFF 22 each year, forever -> EV = 22 / 0.10 = 220.
Bull (+2 points on both): 112 x 22% = 24.64 -> 246.40. Bear: 108 x 18% = 19.44 -> 194.40.
"""

import re
from datetime import date
from decimal import Decimal as D
from io import BytesIO
from types import SimpleNamespace as NS

import pytest
from openpyxl import load_workbook

from financelab.core.company import Drivers, forecast
from financelab.core.valuation import dcf
from financelab.core.values import Money, Provenance, Tagged
from financelab.reports.scenarios_workbook import scenarios_workbook
from financelab.services.scenarios import Scenario


def t(x) -> Tagged:
    return Tagged(D(str(x)), Provenance.ASSUMPTION, source="illustrative")


def m(x) -> Tagged:
    return Tagged(Money(D(str(x)), "EUR"), Provenance.ASSUMPTION, source="illustrative")


def inputs(tax=0, da=0, capex=0, nwc=0, years=2):
    """(base valuation stand-in, bear/base/bull cases), values from core.forecast + core.dcf."""
    drivers = Drivers(t("0.10"), t("0.20"), t(tax), t(da), t(capex), t(nwc))
    v = NS(name="Example NV (illustrative)", currency="EUR", as_of=date(2026, 12, 11), drivers=drivers,
           history=[{"revenue": t(100)}], terminal_growth=t(0), wacc=t("0.10"), net_debt=m(0), minority_interest=m(0),
           associates=m(0), diluted_shares=t(1), elapsed_years=D(0), forecast=Tagged([None] * years, Provenance.ESTIMATED),
           ticker="EXA.AS", dcf=t(1))
    cases = []
    for name, shift in (("bear", D("-0.02")), ("base", D(0)), ("bull", D("0.02"))):
        d = Drivers(t(D("0.10") + shift), t(D("0.20") + shift), *(t(x) for x in (tax, da, capex, nwc)))
        f = forecast(Money(D(100), "EUR"), d, D(0), years).value
        per_share = dcf(f, D("0.10"), D(0), Money(D(0), "EUR"), Money(D(0), "EUR"), D(1)).value.value_per_share
        cases.append(Scenario(name, d.start_growth, d.ebit_margin, Tagged(per_share, Provenance.CALCULATED), t(0)))
    return v, cases


def book(**kw):
    v, cases = inputs(**kw)
    buf = BytesIO()
    scenarios_workbook(v, cases, mid_year=False).save(buf)
    return load_workbook(BytesIO(buf.getvalue()))


def evaluate(wb, ref: str) -> float:
    """A tiny Excel evaluator for this sheet's arithmetic: defined names, cell refs, SUM, ^."""
    ws, names = wb["Scenarios"], {n: d.attr_text.split("!")[1].replace("$", "") for n, d in wb.defined_names.items()}
    value = ws[ref].value
    if not (isinstance(value, str) and value.startswith("=")):
        return float(value)
    expr = re.sub(r"SUM\(([A-Z]+)(\d+):\1(\d+)\)",
                  lambda g: "(" + "+".join(f"{g[1]}{r}" for r in range(int(g[2]), int(g[3]) + 1)) + ")", value[1:])
    expr = re.sub(r"\b[A-Z][A-Za-z0-9]*\b", lambda g: f"({evaluate(wb, names.get(g[0], g[0]))})", expr.replace("$", ""))
    return eval(expr.replace("^", "**"))  # noqa: S307 - our own formulas, test only


def row(wb, label: str) -> int:
    return next(c.row for c in wb["Scenarios"]["A"] if c.value == label)


def test_hand_example_value_per_share():
    wb = book()
    r = row(wb, "Value per share")
    assert [round(evaluate(wb, f"{c}{r}"), 2) for c in "BCD"] == [194.40, 220.00, 246.40]


def test_formulas_match_core_with_every_driver_on():
    # tax, D&A, CapEx and NWC switched on and 5 years: the sheet must still equal core.forecast + core.dcf
    wb = book(tax="0.25", da="0.05", capex="0.06", nwc="0.10", years=5)
    r, ws = row(wb, "Value per share"), wb["Scenarios"]
    for c in "BCD":
        assert evaluate(wb, f"{c}{r}") == pytest.approx(float(ws[f"{c}{r + 1}"].value), abs=0.005)


def test_drivers_are_inputs_and_the_dcf_is_formulas():
    wb = book()
    ws = wb["Scenarios"]
    assert ws[f"C{row(wb, 'EBIT margin')}"].value == 0.2 and ws[f"C{row(wb, 'EBIT margin')}"].font.color.rgb == "000000FF"
    assert ws[f"D{row(wb, 'Enterprise value')}"].value.startswith("=")
    assert ws[f"B{row(wb, 'Check')}"].value.startswith("=IF(")
