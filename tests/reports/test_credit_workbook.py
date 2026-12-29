"""Credit Excel export: the sheet's own formulas are evaluated and must give the worked example's answers."""

import re
from datetime import date
from decimal import Decimal as D
from io import BytesIO

import pytest
from openpyxl import load_workbook

from financelab.core.credit import cover, cover_covenant, debt_room, leverage, leverage_covenant
from financelab.core.values import Money, Provenance, Tagged
from financelab.reports.credit_workbook import credit_workbook
from financelab.services.credit import CreditReport, CreditYear

A, C = Provenance.ASSUMPTION, Provenance.CALCULATED


def millions(x, provenance=A):
    if x is None:
        return Tagged(None, provenance, missing_reason="not reported")
    return Tagged(Money(D(x) * 1_000_000, "EUR"), provenance)


def book(ebit=80, d_and_a=20, net_debt=300, interest=20):
    """EBITDA 100 = 80 + 20, covenants 4.0x and 3.0x (illustrative)."""
    e, nd, i = millions(ebit + d_and_a, C), millions(net_debt), millions(interest)
    year = CreditYear(date(2024, 12, 31), millions(ebit), millions(d_and_a), e, nd, i, leverage(nd, e), cover(e, i), cover(millions(ebit), i))
    r = CreditReport("EXA", "Example", "EUR", [year, year], Tagged(D(4), A), Tagged(D(3), A), leverage_covenant(nd, e, D(4)),
                     cover_covenant(e, i, D(3)), None, debt_room(nd, e, D(4)))
    buf = BytesIO()
    credit_workbook(r).save(buf)
    return load_workbook(BytesIO(buf.getvalue()))


def _args(text):
    out, depth, quoted, start = [], 0, False, 0
    for i, ch in enumerate(text):
        quoted ^= ch == '"'
        depth += 0 if quoted else (ch == "(") - (ch == ")")
        if ch == "," and depth == 0 and not quoted:
            out.append(text[start:i])
            start = i + 1
    return out + [text[start:]]


def value(wb, sheet, ref):
    """Evaluate one cell: only what this workbook uses (IF, AND, ISNUMBER, ABS, arithmetic, comparison)."""
    def ev(x):
        if m := re.fullmatch(r"IF\((.*)\)", x):
            test, yes, no = _args(m[1])
            return ev(yes) if ev(test) else ev(no)  # lazy, like Excel
        if m := re.fullmatch(r"AND\((.*)\)", x):
            return all(ev(a) for a in _args(m[1]))
        if m := re.fullmatch(r"ISNUMBER\(([^()]*)\)", x):
            return isinstance(ev(m[1]), (int, float))
        if re.fullmatch(r'"[^"]*"', x):
            return x[1:-1]
        names = {}

        def cell(m):
            names[f"v{len(names)}"] = value(wb, m[1] or sheet, m[2])
            return f"v{len(names) - 1}"
        code = re.sub(r"(?:(\w+)!)?\b([A-Z]\d+)\b", cell, x).replace("=", "==")
        return eval(code, {"ABS": abs}, names)
    raw = wb[sheet][ref].value
    return ev(raw[1:]) if isinstance(raw, str) and raw.startswith("=") else raw


def test_formulas_give_the_worked_example():
    wb = book()
    assert wb["Inputs"]["C5"].value == "=C3+C4"
    get = lambda ref: value(wb, "Credit", ref)
    assert [get(f"C{r}") for r in (3, 4, 5)] == [3, 5, 4]
    assert [get(f"{c}8") for c in "BCDEFH"] == [4, 3, 75, 0.25, "ok", "OK"]
    assert [get(f"{c}9") for c in "BCDFH"] == [3, 5, 60, "ok", "OK"] and get("E9") == pytest.approx(0.4)
    assert get("B11") == 100


def test_changing_an_input_moves_the_sheet_and_the_check():
    wb = book()
    wb["Inputs"]["C3"] = 40  # EBITDA 60: below the floor of 75
    assert value(wb, "Credit", "E8") == pytest.approx(-0.25)
    assert (value(wb, "Credit", "F8"), value(wb, "Credit", "H8")) == ("breach", "Differs")


@pytest.mark.parametrize("change, status", [
    (dict(net_debt=None), "unknown"), (dict(net_debt=-50), "not applicable"), (dict(ebit=-30), "breach")])
def test_gaps_net_cash_and_losses_match_the_app(change, status):
    wb = book(**change)
    assert value(wb, "Credit", "F8") == status and value(wb, "Credit", "E8") == "n/a"
    assert value(wb, "Credit", "H8") == "OK"


def test_no_limit_typed():
    wb = book()
    wb["Inputs"]["B10"] = "n/a"
    assert value(wb, "Credit", "F8") == "not set" and value(wb, "Credit", "B11") == "n/a"
