"""All figures here are illustrative, not real company data."""

from datetime import date
from decimal import Decimal

from financelab.core.company import LINE_ITEMS, annual_series, is_usd
from financelab.core.values import Provenance

URL = "https://www.sec.gov/Archives/edgar/data/42/x/"


def fact(concept="Revenues", value=100, start=date(2024, 1, 1), end=date(2024, 12, 31),
         filed=date(2025, 2, 1), unit="USD", form="10-K", fy=2024):
    return dict(cik="0000000042", taxonomy="us-gaap", concept=concept, unit=unit, period_start=start,
                period_end=end, fiscal_year=fy, fiscal_period="FY", form=form, accession="a",
                filed=filed, value=Decimal(value), provenance="SOURCED", source=URL)


def test_restated_value_uses_latest_filing():
    s = annual_series([fact(value=100), fact(value=105, filed=date(2026, 2, 1))], "revenue")
    assert s[date(2024, 12, 31)].value == Decimal(105)
    assert "filed 2026-02-01" in s[date(2024, 12, 31)].source


def test_keys_by_period_end_not_fy():
    facts = [fact(value=90, start=date(2023, 1, 1), end=date(2023, 12, 31)), fact(value=100)]  # both fy=2024
    s = annual_series(facts, "revenue")
    assert {d: t.value for d, t in s.items()} == {date(2023, 12, 31): 90, date(2024, 12, 31): 100}


def test_quarter_ignored():
    assert annual_series([fact(start=date(2024, 10, 1))], "revenue") == {}  # 91 days


def test_fallback_is_per_period():
    rfc = "RevenueFromContractWithCustomerExcludingAssessedTax"
    facts = [
        fact(value=50, start=date(2018, 1, 1), end=date(2018, 12, 31)),
        fact(rfc, value=51, start=date(2018, 1, 1), end=date(2018, 12, 31)),
        fact(rfc, value=100),
    ]
    s = annual_series(facts, "revenue")
    assert s[date(2018, 12, 31)].value == 50 and s[date(2018, 12, 31)].source.startswith("Revenues ")
    assert s[date(2024, 12, 31)].value == 100 and s[date(2024, 12, 31)].source.startswith(rfc)


def test_fallback_concept_and_source_named():
    rfc = "RevenueFromContractWithCustomerExcludingAssessedTax"
    t = annual_series([fact(rfc)], "revenue")[date(2024, 12, 31)]
    assert t.provenance is Provenance.SOURCED
    assert t.source == f"{rfc} in 10-K filed 2025-02-01: {URL}"


def test_missing_item_empty():
    assert annual_series([fact()], "capex") == {}


def test_balance_sheet_item_uses_instants():
    cash = [fact("CashAndCashEquivalentsAtCarryingValue", 30, start=None),
            fact("CashAndCashEquivalentsAtCarryingValue", 99)]  # a duration fact can't be a balance
    assert {d: t.value for d, t in annual_series(cash, "cash").items()} == {date(2024, 12, 31): 30}


def test_flow_item_ignores_instants():
    assert annual_series([fact(start=None)], "revenue") == {}


def test_is_usd():
    assert is_usd([fact(), fact(unit="shares")])
    assert not is_usd([fact(), fact(unit="EUR")])


def test_line_items_are_all_fetched():
    # every concept core asks for must be one ingestion stores, or it can never be found
    from financelab.ingestion.edgar import WANTED_CONCEPTS

    wanted = {c for cs in WANTED_CONCEPTS.values() for c in cs}
    assert {c for cs in LINE_ITEMS.values() for c in cs} <= wanted
