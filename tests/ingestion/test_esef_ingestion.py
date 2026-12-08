"""All figures here are illustrative, not real company data."""

from datetime import date
from decimal import Decimal

import pytest

from financelab.core.company import IFRS_LINE_ITEMS, LINE_ITEMS, annual_series
from financelab.ingestion.esef import company_rows, fact_rows, find_entities, parse_period
from financelab.providers.xbrl_filings import BASE_URL, ENTITY_FILINGS_URL

LEI = "000000000000EXAMPLE0"
YEAR_2024 = "2024-01-01T00:00:00/2025-01-01T00:00:00"
END_2024 = "2025-01-01T00:00:00"


def fact(concept, value, period=YEAR_2024, unit="iso4217:EUR", **extra_dims):
    dims = {"concept": concept, "entity": f"scheme:{LEI}", "period": period, **extra_dims}
    if unit:
        dims["unit"] = unit
    return {"value": value, "dimensions": dims}


FILING_JSON = {"facts": {
    "f1": fact("ifrs-full:Revenue", "100.0"),
    "f2": fact("ifrs-full:Revenue", "90", period="2023-01-01T00:00:00/2024-01-01T00:00:00"),  # comparative year
    "f3": fact("ifrs-full:Revenue", "60", **{"ifrs-full:SegmentsAxis": "ex:EuropeMember"}),  # a segment, not the group
    "f4": fact("ifrs-full:CashAndCashEquivalents", "25.5", period=END_2024),
    "f5": fact("ex:CompanyOwnCapex", "7"),  # extension tag: skipped
    "f6": fact("ifrs-full:DomicileOfEntity", "the Netherlands", unit=None),  # text: skipped
    "f7": fact("ifrs-full:BasicEarningsLossPerShare", "1.25", unit="iso4217:EUR/xbrli:shares"),
}}
FILING = {"fxo_id": f"{LEI}-2024-12-31-ESEF-NL-0", "published": "2025-03-01 08:00:00",
          "date_added": "2025-03-05 10:00:00", "report_url": "/ex/report.xhtml", "json_url": "/ex/report.json"}


def test_parse_period_midnight_end_is_the_previous_day():
    # the trap: the year 2024 ends at "2025-01-01T00:00:00"
    assert parse_period(YEAR_2024) == (date(2024, 1, 1), date(2024, 12, 31))
    assert parse_period(END_2024) == (None, date(2024, 12, 31))
    assert parse_period("2024-12-31") == (None, date(2024, 12, 31))  # a bare date is already that day


def test_fact_rows_keeps_group_totals_in_ifrs():
    rows = fact_rows(FILING_JSON, LEI, FILING)
    assert sorted((r["concept"], r["period_end"], r["value"], r["unit"]) for r in rows) == [
        ("BasicEarningsLossPerShare", date(2024, 12, 31), Decimal("1.25"), "EUR/shares"),
        ("CashAndCashEquivalents", date(2024, 12, 31), Decimal("25.5"), "EUR"),
        ("Revenue", date(2023, 12, 31), Decimal(90), "EUR"),
        ("Revenue", date(2024, 12, 31), Decimal(100), "EUR"),
    ]
    r = rows[0]
    assert r["filed"] == date(2025, 3, 1) and r["provenance"] == "SOURCED"
    assert r["source"] == BASE_URL + "/ex/report.xhtml" and r["accession"] == FILING["fxo_id"]


def test_fact_rows_filed_falls_back_to_date_added():
    rows = fact_rows(FILING_JSON, LEI, {**FILING, "published": None})
    assert {r["filed"] for r in rows} == {date(2025, 3, 5)}


def test_ifrs_map_feeds_annual_series():
    rows = fact_rows(FILING_JSON, LEI, FILING)
    revenue = annual_series(rows, "revenue", IFRS_LINE_ITEMS)
    assert {end: t.value for end, t in revenue.items()} == {date(2023, 12, 31): 90, date(2024, 12, 31): 100}
    assert annual_series(rows, "cash", IFRS_LINE_ITEMS)[date(2024, 12, 31)].value == Decimal("25.5")
    assert annual_series(rows, "long_term_debt", IFRS_LINE_ITEMS) == {}  # not mapped yet: absent, not 0


def test_ifrs_map_covers_every_line_item():
    assert IFRS_LINE_ITEMS.keys() == LINE_ITEMS.keys()


def test_company_rows_reads_every_filing():
    pages = {ENTITY_FILINGS_URL.format(lei=LEI): {"data": [{"attributes": FILING}]},
             BASE_URL + "/ex/report.json": FILING_JSON}
    assert len(company_rows(LEI, pages.__getitem__)) == 4


def test_company_rows_without_filings_says_so():
    with pytest.raises(ValueError, match="no ESEF filings"):
        company_rows(LEI, lambda url: {"data": []})


def test_find_entities():
    assert find_entities({"data": [{"attributes": {"identifier": LEI, "name": "Example N.V."}}]}) == [
        (LEI, "Example N.V.")]
