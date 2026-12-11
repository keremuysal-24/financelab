"""Fetch one company's annual XBRL facts from SEC EDGAR, validate them, and load them into the DB.

Usage:  python -m financelab.ingestion.edgar TICKER
Needs SEC_USER_AGENT in the environment (your name and email; the SEC requires it).
"""

import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from financelab.db.models import Company, FinancialFact
from financelab.providers.sec_edgar import FACTS_URL, SUBMISSIONS_URL, TICKERS_URL, fetch_json
from financelab.ingestion.audit import record_import

# Every concept the valuation may use (see the design's "Picking figures" section).
WANTED_CONCEPTS: dict[str, tuple[str, ...]] = {
    "us-gaap": (
        "Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
        "OperatingIncomeLoss",
        "IncomeTaxExpenseBenefit", "NetIncomeLoss", "NetIncomeLossAvailableToCommonStockholdersBasic",
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
        "DepreciationDepletionAndAmortization", "DepreciationAndAmortization",
        "DepreciationAmortizationAndAccretionNet", "Depreciation", "AmortizationOfIntangibleAssets",
        "PaymentsToAcquirePropertyPlantAndEquipment",
        "IncreaseDecreaseInOperatingCapital",
        "LongTermDebt", "LongTermDebtNoncurrent", "LongTermDebtCurrent",
        "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities", "LongTermDebtAndCapitalLeaseObligations",
        "LongTermDebtAndCapitalLeaseObligationsCurrent",
        "ShortTermBorrowings", "CommercialPaper", "FinanceLeaseLiability", "OperatingLeaseLiability", "OperatingLeaseCost",
        "CashAndCashEquivalentsAtCarryingValue", "MarketableSecuritiesCurrent",
        "MinorityInterest", "EquityMethodInvestments",
        "WeightedAverageNumberOfDilutedSharesOutstanding",
        "WeightedAverageNumberOfShareOutstandingBasicAndDiluted",
        "InterestExpense", "InterestExpenseNonoperating",
        "AssetsCurrent", "LiabilitiesCurrent",
    ),
    "dei": ("EntityCommonStockSharesOutstanding",),
}
ANNUAL_FORMS = ("10-K", "10-K/A")
BANK_SIC = range(6000, 6200)  # depository and non-depository credit institutions


@dataclass(frozen=True)
class IngestResult:
    ticker: str
    cik: str
    name: str
    facts_inserted: int
    facts_skipped: int


def normalize_ticker(text: str) -> str:
    return text.strip().upper().replace(".", "-")  # the SEC writes class shares as BRK-B


def find_cik(tickers_json: dict, ticker: str) -> str | None:
    for entry in tickers_json.values():
        if entry["ticker"].upper() == ticker:
            return f"{int(entry['cik_str']):010d}"
    return None


def _filing_url(cik: str, accession: str) -> str:
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/"


def fact_rows(facts_json: dict, cik: str) -> list[dict]:
    """Wanted concepts from annual filings, as rows for financial_facts. No other filtering."""
    rows = []
    for taxonomy, concepts in WANTED_CONCEPTS.items():
        tagged = facts_json.get("facts", {}).get(taxonomy, {})
        for concept in concepts:
            for unit, facts in tagged.get(concept, {}).get("units", {}).items():
                for f in facts:
                    if f.get("form") not in ANNUAL_FORMS:
                        continue
                    rows.append(dict(
                        company_id=cik, taxonomy=taxonomy, concept=concept, unit=unit,
                        period_start=date.fromisoformat(f["start"]) if f.get("start") else None,
                        period_end=date.fromisoformat(f["end"]),
                        fiscal_year=f.get("fy"), fiscal_period=f.get("fp"), form=f["form"],
                        accession=f["accn"], filed=date.fromisoformat(f["filed"]),
                        value=Decimal(f["val"]),  # provider parses decimals as Decimal; ints are exact
                        provenance="SOURCED", source=_filing_url(cik, f["accn"]),
                    ))
    return rows


def _check_currency(rows: list[dict]) -> None:
    # no silent FX: a 3-letter uppercase unit other than USD is a reporting currency we don't convert
    others = sorted({r["unit"] for r in rows if len(r["unit"]) == 3 and r["unit"].isupper() and r["unit"] != "USD"})
    if others:
        raise ValueError(f"reports in {', '.join(others)}, not USD; currency conversion isn't supported")


def store_company(session: Session, company: dict, rows: list[dict]) -> int:
    """Upsert the company, insert facts not already stored. Returns how many facts were new."""
    session.execute(insert(Company).values(company).on_conflict_do_update(
        index_elements=["company_id"], set_={k: v for k, v in company.items() if k != "company_id"}))
    if not rows:
        return 0
    stmt = (insert(FinancialFact).values(rows)
            .on_conflict_do_nothing(constraint="uq_facts_identity").returning(FinancialFact.id))
    return len(session.execute(stmt).all())


def ingest_company(session: Session, ticker: str, fetch: Callable[[str], dict] = fetch_json) -> IngestResult:
    """Look up, validate and load one company. Raises ValueError (with a readable reason) before touching the DB."""
    started = datetime.now(timezone.utc)
    ticker = normalize_ticker(ticker)
    cik = find_cik(fetch(TICKERS_URL), ticker)
    if cik is None:
        raise ValueError(f"{ticker} not found in SEC list of US-listed tickers")
    sub = fetch(SUBMISSIONS_URL.format(cik=cik))
    sic = sub.get("sic") or None
    if sic and sic.isdigit() and int(sic) in BANK_SIC:
        raise ValueError(f"{ticker} is a bank (SIC {sic}); bank valuation needs different models and is out of scope")
    facts = fetch(FACTS_URL.format(cik=cik))
    if not facts.get("facts", {}).get("us-gaap"):
        raise ValueError(f"{ticker} has no US GAAP facts (likely an IFRS / 20-F filer); out of scope")
    rows = fact_rows(facts, cik)
    _check_currency(rows)

    company = dict(company_id=cik, id_scheme="CIK", currency="USD", ticker=ticker, name=sub.get("name") or facts.get("entityName") or ticker,
                   sic=sic, fiscal_year_end=sub.get("fiscalYearEnd") or None,
                   source=SUBMISSIONS_URL.format(cik=cik))
    inserted = store_company(session, company, rows)
    record_import(session, f"SEC EDGAR {ticker}", started, rows=len(rows), added=inserted)
    return IngestResult(ticker, cik, company["name"], inserted, len(rows) - inserted)


def main(argv: list[str]) -> int:
    from financelab.db.session import get_sessionmaker

    if len(argv) != 1:
        print(__doc__)
        return 2
    try:
        with get_sessionmaker().begin() as session:  # commits on success, rolls back on error
            r = ingest_company(session, argv[0])
    except (ValueError, RuntimeError) as e:
        print(e)
        return 1
    except OSError as e:  # network failures (urllib's URLError is an OSError); nothing was written
        print(f"could not reach the SEC: {getattr(e, 'reason', e)}")
        return 1
    print(f"{r.ticker} ({r.name}, CIK {r.cik}): inserted {r.facts_inserted} facts, skipped {r.facts_skipped} already present")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
