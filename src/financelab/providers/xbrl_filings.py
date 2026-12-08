"""filings.xbrl.org (XBRL International's index of ESEF annual reports): HTTP only. Free, no API key.

Terms (checked 2026-12-08, https://filings.xbrl.org/docs/about): "At present, there are no restrictions on the
ways that the data can be used", but the footer says "All Rights Reserved": store locally, don't redistribute.
"""

import json
import urllib.parse
import urllib.request
from decimal import Decimal

BASE_URL = "https://filings.xbrl.org"
ENTITY_SEARCH_URL = BASE_URL + "/api/entities?filter={filter}"
ENTITY_URL = BASE_URL + "/api/entities/{lei}"
ENTITY_FILINGS_URL = BASE_URL + "/api/entities/{lei}/filings?page%5Bsize%5D=100"


def entity_search_url(name: str) -> str:
    """Entities whose name contains `name`, case ignored."""
    flt = json.dumps([{"name": "name", "op": "ilike", "val": f"%{name}%"}])
    return ENTITY_SEARCH_URL.format(filter=urllib.parse.quote(flt))


# shortcut: no contact in the User-Agent; the site asks routine API users for one, add it before batch ingests
def fetch_json(url: str) -> dict:
    """GET a JSON document. Numbers with a decimal point come back as Decimal, never float."""
    req = urllib.request.Request(url, headers={"User-Agent": "financelab"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read(), parse_float=Decimal)
