"""Fetch an EU listed company's ESEF annual reports from filings.xbrl.org, validate them, and load them into the DB.

Usage:  python -m financelab.ingestion.esef TICKER LEI    e.g. WKL.AS 724500TEM53I0U077B74 (TICKER = Yahoo symbol)
        python -m financelab.ingestion.esef TICKER LEI --all   re-read stored filings too (after a mapping change)
        python -m financelab.ingestion.esef search NAME   find a company's LEI

Each filing is xBRL-JSON (https://www.xbrl.org/Specification/xbrl-json/REC-2021-10-13/xbrl-json-REC-2021-10-13.html).
One filing holds the reported year and the comparative year before it.
"""

import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from financelab.db.models import Company, FinancialFact

from financelab.ingestion.edgar import store_company
from financelab.providers.xbrl_filings import BASE_URL, ENTITY_FILINGS_URL, ENTITY_URL, entity_search_url, fetch_json
from financelab.ingestion.audit import record_import

IFRS = "ifrs-full"
# Company extension tags read the way an analyst maps a company's own accounts: one by one, after checking
# what each holds in that company's annual report. Anything not listed here is skipped.
REVIEWED_EXTENSIONS = frozenset({
    # Wolters Kluwer cash flow statement, "Capital expenditure": PP&E plus intangible assets (mostly software).
    # Renamed in the FY2025 filing; both name FY2024 as EUR 314m, so they are the same measure.
    "wolt:CapitalExpenditure",  # FY2020-FY2024 filings
    "wolt:wklPurchaseOfPropertyPlantAndEquipmentAndIntangibleAssets",  # from FY2025
})
# A fact with any other dimension is a breakdown (segment, product line, equity component), not the group total.
PLAIN_DIMENSIONS = frozenset({"concept", "entity", "period", "unit"})


def find_entities(entities_json: dict) -> list[tuple[str, str]]:
    """(LEI, name) of every entity in a search result."""
    return [(e["attributes"]["identifier"], e["attributes"]["name"]) for e in entities_json.get("data", [])]


def _instant(text: str) -> date:
    """xBRL-JSON writes the end of 31 Dec 2025 as 2026-01-01T00:00:00 (midnight that starts the next day)."""
    if "T" not in text:
        return date.fromisoformat(text)  # a bare date already means the end of that day
    moment = datetime.fromisoformat(text)
    day = moment.date()
    return day - timedelta(days=1) if moment.time() == datetime.min.time() else day


def parse_period(text: str) -> tuple[date | None, date]:
    """(start, end) of a duration, or (None, date) of an instant, as the calendar days the report means."""
    if "/" not in text:
        return None, _instant(text)
    start, end = text.split("/")
    return date.fromisoformat(start[:10]), _instant(end)  # a start at midnight is the first day itself


def _unit(text: str) -> str:
    """'iso4217:EUR' -> 'EUR', 'xbrli:shares' -> 'shares', 'iso4217:EUR/xbrli:shares' -> 'EUR/shares'."""
    return "/".join(part.split(":")[-1] for part in text.split("/"))


def fact_rows(filing_json: dict, lei: str, filing: dict) -> list[dict]:
    """Group-total numeric IFRS facts as rows for financial_facts. `filing` is the API's attributes for it.

    Company-specific extension tags (e.g. 'wolt:...') are skipped, their meaning differs per company,
    except the few in REVIEWED_EXTENSIONS.
    """
    filed = date.fromisoformat((filing.get("published") or filing["date_added"])[:10])
    rows = []
    for fact in filing_json["facts"].values():
        dims = fact["dimensions"]
        taxonomy, _, concept = dims["concept"].partition(":")
        if (taxonomy != IFRS and dims["concept"] not in REVIEWED_EXTENSIONS) or "unit" not in dims or set(dims) - PLAIN_DIMENSIONS or fact.get("value") is None:
            continue
        start, end = parse_period(dims["period"])
        rows.append(dict(
            company_id=lei, taxonomy=taxonomy, concept=concept, unit=_unit(dims["unit"]),
            period_start=start, period_end=end, fiscal_year=None, fiscal_period=None, form="ESEF",
            accession=filing["fxo_id"], filed=filed,
            value=Decimal(fact["value"]),  # xBRL-JSON gives numbers as strings: exact
            provenance="SOURCED", source=BASE_URL + filing["report_url"],
        ))
    return rows


def company_rows(lei: str, fetch: Callable[[str], dict] = fetch_json, skip: frozenset[str] = frozenset()) -> list[dict]:
    """Fact rows from every ESEF filing of one company, except those in `skip` (by fxo_id).

    Refilings are kept: the newest filed fact wins in core.
    """
    filings = fetch(ENTITY_FILINGS_URL.format(lei=lei)).get("data", [])
    if not filings:
        raise ValueError(f"no ESEF filings for LEI {lei} on filings.xbrl.org")
    rows = []
    for f in filings:
        a = f["attributes"]
        if a["fxo_id"] in skip:  # already stored, and a published filing never changes: don't download it again
            continue
        rows += fact_rows(fetch(BASE_URL + a["json_url"]), lei, a)
    return rows


def search(name: str, fetch: Callable[[str], dict] = fetch_json) -> list[tuple[str, str]]:
    return find_entities(fetch(entity_search_url(name)))


@dataclass(frozen=True)
class IngestResult:
    ticker: str
    lei: str
    name: str
    currency: str
    facts_inserted: int
    facts_skipped: int


def reporting_currency(rows: list[dict]) -> str:
    """The one currency the amounts are in. Two or more is refused: FinanceLab never mixes currencies silently."""
    found = {r["unit"] for r in rows if len(r["unit"]) == 3 and r["unit"].isalpha() and r["unit"].isupper()}
    if len(found) != 1:
        raise ValueError(f"expected amounts in one currency, found {', '.join(sorted(found)) or 'none'}")
    return found.pop()


# shortcut: banks aren't refused here (ESEF has no industry code like the SEC's SIC); don't load them, they're out of scope
def ingest_company(session: Session, ticker: str, lei: str, fetch: Callable[[str], dict] = fetch_json,
                   reread: bool = False) -> IngestResult:
    """Look up, validate and load one company. Raises ValueError (with a readable reason) before touching the DB."""
    started = datetime.now(timezone.utc)
    ticker, lei = ticker.strip().upper(), lei.strip().upper()
    if len(lei) != 20 or not lei.isalnum():
        raise ValueError(f"{lei} is not an LEI (20 letters and digits)")
    entity = fetch(ENTITY_URL.format(lei=lei)).get("data")
    if not entity:
        raise ValueError(f"LEI {lei} not found on filings.xbrl.org")
    stored = dict(session.execute(select(FinancialFact.accession, func.count()).where(FinancialFact.company_id == lei)
                                  .group_by(FinancialFact.accession)).all())
    rows = company_rows(lei, fetch, skip=frozenset() if reread else frozenset(stored))
    known = session.get(Company, lei)
    if not rows:  # nothing new since the last load
        record_import(session, f"ESEF {ticker} ({lei})", started, rows=0, added=0)
        return IngestResult(ticker, lei, known.name, known.currency, 0, sum(stored.values()))
    currency = reporting_currency(rows)
    if known is not None and known.currency != currency:
        raise ValueError(f"new filings are in {currency}, the stored ones in {known.currency}; not mixing currencies")
    last_end = max(r["period_end"] for r in rows)
    company = dict(company_id=lei, id_scheme="LEI", currency=currency, ticker=ticker,
                   name=entity["attributes"]["name"], sic=None, fiscal_year_end=last_end.strftime("%m%d"),
                   source=ENTITY_URL.format(lei=lei))
    inserted = store_company(session, company, rows)
    record_import(session, f"ESEF {ticker} ({lei})", started, rows=len(rows), added=inserted)
    not_reread = 0 if reread else sum(stored.values())
    return IngestResult(ticker, lei, company["name"], currency, inserted, len(rows) - inserted + not_reread)


def main(argv: list[str]) -> int:
    from financelab.db.session import get_sessionmaker

    reread = "--all" in argv
    argv = [a for a in argv if a != "--all"]
    if len(argv) != 2:
        print(__doc__)
        return 2
    try:
        if argv[0] == "search":
            for lei, name in search(argv[1]):
                print(lei, name)
            return 0
        with get_sessionmaker().begin() as session:  # commits on success, rolls back on error
            r = ingest_company(session, argv[0], argv[1], reread=reread)
    except ValueError as e:
        print(e)
        return 1
    except OSError as e:  # network failures (urllib's URLError is an OSError); nothing was written
        print(f"could not reach filings.xbrl.org: {getattr(e, 'reason', e)}")
        return 1
    print(f"{r.ticker} ({r.name}, LEI {r.lei}, reports in {r.currency}): "
          f"inserted {r.facts_inserted} facts, skipped {r.facts_skipped} already present")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
