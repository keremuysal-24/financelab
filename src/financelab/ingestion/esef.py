"""Fetch an EU listed company's ESEF annual reports from filings.xbrl.org and turn them into fact rows.

Stage 1: fetch and parse only, nothing is written to the DB yet.
Each filing is xBRL-JSON (https://www.xbrl.org/Specification/xbrl-json/REC-2021-10-13/xbrl-json-REC-2021-10-13.html).
One filing holds the reported year and the comparative year before it.
"""

from collections.abc import Callable
from datetime import date, datetime, timedelta
from decimal import Decimal

from financelab.providers.xbrl_filings import BASE_URL, ENTITY_FILINGS_URL, entity_search_url, fetch_json

IFRS = "ifrs-full"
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

    Company-specific extension tags (e.g. 'wolt:...') are skipped: their meaning differs per company.
    """
    filed = date.fromisoformat((filing.get("published") or filing["date_added"])[:10])
    rows = []
    for fact in filing_json["facts"].values():
        dims = fact["dimensions"]
        taxonomy, _, concept = dims["concept"].partition(":")
        if taxonomy != IFRS or "unit" not in dims or set(dims) - PLAIN_DIMENSIONS or fact.get("value") is None:
            continue
        start, end = parse_period(dims["period"])
        rows.append(dict(
            lei=lei, taxonomy=taxonomy, concept=concept, unit=_unit(dims["unit"]),
            period_start=start, period_end=end, fiscal_year=None, fiscal_period=None, form="ESEF",
            accession=filing["fxo_id"], filed=filed,
            value=Decimal(fact["value"]),  # xBRL-JSON gives numbers as strings: exact
            provenance="SOURCED", source=BASE_URL + filing["report_url"],
        ))
    return rows


def company_rows(lei: str, fetch: Callable[[str], dict] = fetch_json) -> list[dict]:
    """Fact rows from every ESEF filing of one company. Refilings are kept: the newest filed fact wins in core."""
    filings = fetch(ENTITY_FILINGS_URL.format(lei=lei)).get("data", [])
    if not filings:
        raise ValueError(f"no ESEF filings for LEI {lei} on filings.xbrl.org")
    rows = []
    for f in filings:
        a = f["attributes"]
        rows += fact_rows(fetch(BASE_URL + a["json_url"]), lei, a)
    return rows


def search(name: str, fetch: Callable[[str], dict] = fetch_json) -> list[tuple[str, str]]:
    return find_entities(fetch(entity_search_url(name)))
