"""Football field export. Illustrative ranges, not real data: DCF 80-120 (mid 100), P/E comps missing,
52-week 90-110, price 95. Bar length = high - low: DCF 40, 52-week 20."""

from datetime import date
from decimal import Decimal as D
from io import BytesIO

from openpyxl import load_workbook

from financelab.core.values import Money, Provenance, Tagged
from financelab.reports.football_field_workbook import football_field_workbook
from financelab.services.football_field import Band, Bar, FootballField


def eur(x) -> Money:
    return Money(D(x), "EUR")


def _book():
    ok = lambda lo, mid, hi: Tagged(Band(eur(lo), eur(mid) if mid else None, eur(hi)), Provenance.CALCULATED)  # noqa: E731
    f = FootballField("EXA.AS", "Example NV (illustrative)", date(2026, 12, 11), Tagged(eur(95), Provenance.SOURCED, source="close"),
                      "EUR", [Bar("DCF", "WACC ±1", ok(80, 100, 120)),
                              Bar("P/E comps", "peers", Tagged(None, Provenance.CALCULATED, missing_reason="needs 3 peers")),
                              Bar("52-week trading range", "closes", ok(90, None, 110))])
    buf = BytesIO()
    football_field_workbook(f).save(buf)
    return load_workbook(BytesIO(buf.getvalue()))["Football field"]


def test_ranges_with_bar_length_as_formula():
    ws = _book()
    assert [ws[f"{c}3"].value for c in "ABCDE"] == ["DCF", 80, 100, 120, "=D3-B3"]
    assert ws["A5"].value == "52-week trading range" and ws["C5"].value is None and ws["E5"].value == "=D5-B5"


def test_missing_range_keeps_its_reason_and_price_row():
    ws = _book()
    assert ws["B4"].value is None and ws["F4"].value == "not available: needs 3 peers"
    assert (ws["A7"].value, ws["B7"].value) == ("Share price", 95)


def test_sheet_carries_a_chart():
    assert len(_book()._charts) == 1
