"""All figures here are illustrative, not real company data."""

from decimal import Decimal

import pytest
from sqlalchemy import func, select

from financelab.db.models import Company, FinancialFact
from financelab.ingestion.edgar import fact_rows, find_cik, ingest_company, normalize_ticker
from financelab.providers.sec_edgar import FACTS_URL, SUBMISSIONS_URL, TICKERS_URL
from tests.conftest import needs_db

CIK = "0000000042"
TICKERS = {"0": {"cik_str": 42, "ticker": "EXA", "title": "Example Corp"}}


def fy_fact(val, end="2024-12-31", start="2024-01-01", form="10-K", accn="0000000042-25-000001"):
    return {"start": start, "end": end, "val": val, "accn": accn, "fy": 2024, "fp": "FY",
            "form": form, "filed": "2025-02-01"}


def facts_json(us_gaap=None):
    return {
        "cik": 42,
        "entityName": "Example Corp",
        "facts": {
            "us-gaap": us_gaap if us_gaap is not None else {
                "Revenues": {"units": {"USD": [fy_fact(100), fy_fact(25, start="2024-10-01", form="10-Q")]}},
                "GrossProfit": {"units": {"USD": [fy_fact(40)]}},  # not a wanted concept
                "LongTermDebt": {"units": {"USD": [{**fy_fact(Decimal("80.5")), "start": None}]}},
            },
            "dei": {"EntityCommonStockSharesOutstanding": {"units": {"shares": [
                {"end": "2025-01-15", "val": 1000, "accn": "0000000042-25-000001", "fy": 2024,
                 "fp": "FY", "form": "10-K", "filed": "2025-02-01"}]}}},
        },
    }


def fake_fetch(sic="3571", facts=None):
    pages = {
        TICKERS_URL: TICKERS,
        SUBMISSIONS_URL.format(cik=CIK): {"name": "Example Corp", "sic": sic, "fiscalYearEnd": "1231"},
        FACTS_URL.format(cik=CIK): facts if facts is not None else facts_json(),
    }
    return lambda url: pages[url]


def test_normalize_ticker():
    assert normalize_ticker(" brk.b ") == "BRK-B"


def test_find_cik_pads():
    assert find_cik(TICKERS, "EXA") == "0000000042"
    assert find_cik(TICKERS, "NOPE") is None


def test_fact_rows_keeps_annual_wanted_only():
    rows = fact_rows(facts_json(), CIK)
    assert sorted((r["concept"], r["value"]) for r in rows) == [
        ("EntityCommonStockSharesOutstanding", Decimal(1000)),
        ("LongTermDebt", Decimal("80.5")),
        ("Revenues", Decimal(100)),
    ]
    debt = next(r for r in rows if r["concept"] == "LongTermDebt")
    assert debt["period_start"] is None  # balance-sheet instant
    assert debt["source"] == "https://www.sec.gov/Archives/edgar/data/42/000000004225000001/"
    assert debt["provenance"] == "SOURCED"


def test_unknown_ticker_message():
    with pytest.raises(ValueError, match="not found in SEC list"):
        ingest_company(None, "nope", fetch=fake_fetch())


def test_bank_refused():
    with pytest.raises(ValueError, match="bank"):
        ingest_company(None, "EXA", fetch=fake_fetch(sic="6021"))


def test_no_us_gaap_refused():
    facts = facts_json()
    del facts["facts"]["us-gaap"]
    with pytest.raises(ValueError, match="US GAAP"):
        ingest_company(None, "EXA", fetch=fake_fetch(facts=facts))


def test_non_usd_refused():
    facts = facts_json(us_gaap={"Revenues": {"units": {"EUR": [fy_fact(100)]}}})
    with pytest.raises(ValueError, match="EUR"):
        ingest_company(None, "EXA", fetch=fake_fetch(facts=facts))


def test_missing_user_agent(monkeypatch):
    from financelab.providers.sec_edgar import fetch_json

    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    with pytest.raises(RuntimeError, match="SEC_USER_AGENT is not set"):
        fetch_json(TICKERS_URL)


@needs_db
def test_ingest_twice_is_idempotent(session):
    first = ingest_company(session, "exa", fetch=fake_fetch())
    second = ingest_company(session, "exa", fetch=fake_fetch())
    assert (first.cik, first.name, first.facts_inserted) == (CIK, "Example Corp", 3)
    assert (second.facts_inserted, second.facts_skipped) == (0, 3)
    assert session.scalar(select(func.count()).where(FinancialFact.company_id == CIK)) == 3  # DB may hold real data too
    assert session.get(Company, CIK).sic == "3571"
