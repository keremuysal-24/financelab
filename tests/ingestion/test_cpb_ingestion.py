"""All figures here are illustrative, not real CPB data. Years are 2996-3000 so they never meet real rows."""

import io
import zipfile
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select

from financelab.db.models import MacroObservation
from financelab.ingestion.cpb import forecast_series, ingest_cpb, outcome_series, parse_bijlage1, read_sheet
from tests.conftest import needs_db


def xlsx(sheet: str, rows: list[list]) -> bytes:
    """A minimal workbook with one sheet; text as inline strings, numbers as stored by Excel."""
    def cell(ref, v):
        if isinstance(v, str):
            return f'<c r="{ref}" t="inlineStr"><is><t>{v}</t></is></c>'
        return f'<c r="{ref}"><v>{v}</v></c>'
    body = "".join(f'<row r="{i}">' + "".join(cell(f"{chr(65 + j)}{i}", v) for j, v in enumerate(r) if v is not None) + "</row>"
                   for i, r in enumerate(rows, 1))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/workbook.xml", '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   f'<sheet name="{sheet}" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr("xl/worksheets/sheet1.xml", '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   f"<sheetData>{body}</sheetData></worksheet>")
    return buf.getvalue()


YEARS = list(range(2988, 3001))  # 13 year columns, so the header row is recognised


def table(gdp: dict, hicp: dict, unemp: dict) -> bytes:
    row = lambda label, vals: [label] + [vals.get(y) for y in YEARS]
    return xlsx("Bijlage_01_MEV_2999", [
        ["naar inhoudsopgave"], ["Kerngegevens voor Nederland"], [None] + [str(y) for y in YEARS],
        row("Bruto binnenlands product (bbp ; economische groei)", gdp),
        row("Inflatie (geharmoniseerde consumentenprijsindex (hicp))", hicp),
        row("Werkloze beroepsbevolking (in duizenden personen)", {y: 400 for y in YEARS}),  # a level: must be ignored
        row("Werkloze beroepsbevolking (niveau in % beroepsbevolking)", unemp),
    ])


def test_parse_bijlage1_rounds_float_noise():
    t = parse_bijlage1(read_sheet(table({2998: "4.9000000000000004"}, {2998: 2}, {2998: "3.5"}), r"bijlage_0?1($|_)"))
    assert t == {"GDP": {2998: Decimal("0.049")}, "HICP": {2998: Decimal("0.02")}, "UNEMP": {2998: Decimal("0.035")}}


def test_parse_bijlage1_refuses_missing_row():
    rows = read_sheet(xlsx("Bijlage_01", [[None] + [str(y) for y in YEARS], ["Bruto binnenlands product (bbp, economische groei)", 1]]),
                      r"bijlage_0?1($|_)")
    with pytest.raises(ValueError, match="HICP inflation"):
        parse_bijlage1(rows)


@needs_db
def test_ingest_stores_forecasts_by_horizon_and_latest_outcomes(session):
    # round "A" published Sep 2997 forecasts GDP 2.0% for 2997 (h=0) and 1.5% for 2998 (h=1);
    # round "B" published Sep 2999 says 2997 came in at 3.0% and 2998 at 1.0% -> errors +1.0 and -0.5 points
    a = table({2996: "2.5", 2997: "2.0", 2998: "1.5"}, {2997: "2", 2998: "2"}, {2997: "4", 2998: "4"})
    b = table({2996: "2.7", 2997: "3.0", 2998: "1.0", 2999: "1.2", 3000: "1.4"}, {2997: "3", 2998: "2.5", 2999: "2", 3000: "2"},
              {2997: "4", 2998: "3.8", 2999: "3.9", 3000: "4"})
    files = {"a.xlsx": a, "b.xlsx": b}
    rounds = (("Round A", date(2997, 9, 15), "a.xlsx"), ("Round B", date(2999, 9, 15), "b.xlsx"))
    n_f, n_o = ingest_cpb(session, fetch=files.__getitem__, rounds=rounds)
    assert n_f == 12  # 2 rounds x 3 variables x 2 horizons
    got = lambda series: dict(session.execute(select(MacroObservation.period, MacroObservation.value).where(
        MacroObservation.series == series, MacroObservation.period >= date(2996, 1, 1))).all())
    assert got(forecast_series("GDP", 0)) == {date(2997, 1, 1): Decimal("0.02"), date(2999, 1, 1): Decimal("0.012")}
    assert got(forecast_series("GDP", 1)) == {date(2998, 1, 1): Decimal("0.015"), date(3000, 1, 1): Decimal("0.014")}
    # outcomes: only round B's years before its publication year
    assert got(outcome_series("GDP")) == {date(2996, 1, 1): Decimal("0.027"), date(2997, 1, 1): Decimal("0.03"),
                                          date(2998, 1, 1): Decimal("0.01")}
    # real-time vintage: 2996 was first published by round A at 2.5%, later revised to 2.7% (round B);
    # 2997 and 2998 were first published by round B
    assert got(outcome_series("GDP", "first")) == {date(2996, 1, 1): Decimal("0.025"), date(2997, 1, 1): Decimal("0.03"),
                                                   date(2998, 1, 1): Decimal("0.01")}
    source = session.scalar(select(MacroObservation.source).where(MacroObservation.series == outcome_series("GDP"),
                                                                 MacroObservation.period == date(2997, 1, 1)))
    assert source.startswith("CBS, as published in CPB Round B")
