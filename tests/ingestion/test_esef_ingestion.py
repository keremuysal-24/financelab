"""All figures here are illustrative, not real company data."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from financelab.core.company import IFRS_LINE_ITEMS, LINE_ITEMS, annual_series
from financelab.db.models import Company, FinancialFact
from financelab.ingestion.esef import (company_rows, fact_rows, find_entities, ingest_company, parse_period,
                                       reporting_currency)
from financelab.providers.xbrl_filings import BASE_URL, ENTITY_FILINGS_URL, ENTITY_URL
from tests.conftest import needs_db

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


def test_reporting_currency_is_the_one_currency_unit():
    rows = fact_rows(FILING_JSON, LEI, FILING)  # EUR amounts plus EUR/shares, which isn't a currency
    assert reporting_currency(rows) == "EUR"


def test_reporting_currency_refuses_a_mix():
    rows = [{"unit": "EUR"}, {"unit": "USD"}, {"unit": "shares"}]
    with pytest.raises(ValueError, match="one currency, found EUR, USD"):
        reporting_currency(rows)


def fake_fetch(url):
    return {ENTITY_URL.format(lei=LEI): {"data": {"attributes": {"identifier": LEI, "name": "Example N.V."}}},
            ENTITY_FILINGS_URL.format(lei=LEI): {"data": [{"attributes": FILING}]},
            BASE_URL + "/ex/report.json": FILING_JSON}[url]


def test_ingest_refuses_a_malformed_lei():
    with pytest.raises(ValueError, match="not an LEI"):
        ingest_company(None, "EXA.AS", "12345", fake_fetch)


@needs_db
def test_ingest_stores_company_and_facts_once(session):
    first = ingest_company(session, " exa.as ", LEI, fake_fetch)
    assert (first.ticker, first.name, first.currency, first.facts_inserted) == ("EXA.AS", "Example N.V.", "EUR", 4)
    def no_report(url):  # the stored filing must not be downloaded again
        assert url != BASE_URL + "/ex/report.json", "re-downloaded a stored filing"
        return fake_fetch(url)

    again = ingest_company(session, "EXA.AS", LEI, no_report)
    assert (again.name, again.currency, again.facts_inserted, again.facts_skipped) == ("Example N.V.", "EUR", 0, 4)
    reread = ingest_company(session, "EXA.AS", LEI, fake_fetch, reread=True)  # downloads again, stores nothing twice
    assert (reread.facts_inserted, reread.facts_skipped) == (0, 4)

    company = session.get(Company, LEI)
    assert (company.id_scheme, company.currency, company.fiscal_year_end) == ("LEI", "EUR", "1231")
    assert session.scalar(select(func.count()).where(FinancialFact.company_id == LEI)) == 4


def test_fact_rows_keeps_a_reviewed_extension_tag():
    tag = "wolt:wklPurchaseOfPropertyPlantAndEquipmentAndIntangibleAssets"  # illustrative value below, real tag name
    rows = fact_rows({"facts": {"f1": fact(tag, "30"), "f2": fact("wolt:SomethingUnreviewed", "5")}}, LEI, FILING)
    assert [(r["taxonomy"], r["concept"], r["value"]) for r in rows] == [
        ("wolt", "wklPurchaseOfPropertyPlantAndEquipmentAndIntangibleAssets", Decimal(30))]
