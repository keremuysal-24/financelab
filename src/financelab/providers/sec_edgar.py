"""SEC EDGAR client: HTTP only, no validation. Docs: https://www.sec.gov/search-filings/edgar-application-programming-interfaces"""

import json
import os
import urllib.request
from decimal import Decimal

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"


# shortcut: no throttle, one company = 3 requests (SEC limit 10/s); add one before batch ingests
def fetch_json(url: str) -> dict:
    """GET a JSON document. Numbers with a decimal point come back as Decimal, never float."""
    agent = os.environ.get("SEC_USER_AGENT", "").strip()
    if not agent:  # the SEC blocks requests that don't name a contact
        raise RuntimeError("SEC_USER_AGENT is not set (see .env.example)")
    req = urllib.request.Request(url, headers={"User-Agent": agent, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read(), parse_float=Decimal)
