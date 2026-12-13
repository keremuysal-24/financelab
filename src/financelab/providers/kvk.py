"""KvK (Dutch Chamber of Commerce) API: find a company by name and read its SBI activity codes. Opt-in, HTTP only.

Docs (checked 2026-12-12, developers.kvk.nl): Zoeken v2 GET /api/v2/zoeken?naam=..., Basisprofiel v1
GET /api/v1/basisprofielen/{kvkNummer} with "sbiActiviteiten": [{sbiCode, sbiOmschrijving, indHoofdactiviteit}],
key in the "apikey" header. Pricing: EUR 6.40 a month, Zoeken free, Basisprofiel EUR 0.02 per company.
Terms of use (a PDF on developers.kvk.nl) were not read: look up only, store nothing.
A free test environment with fictitious data: KVK_BASE_URL=https://api.kvk.nl/test/api and the test key on that page.
"""

import json
import os
import urllib.parse
import urllib.request

BASE_URL = os.environ.get("KVK_BASE_URL", "https://api.kvk.nl/api")


def _get(path: str, key: str) -> dict:
    req = urllib.request.Request(BASE_URL + path, headers={"apikey": key, "User-Agent": "financelab"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read())


def find_company(name: str, key: str) -> str | None:
    """The KvK number of the best match for a trade name, or None."""
    data = _get("/v2/zoeken?" + urllib.parse.urlencode({"naam": name, "resultatenPerPagina": 1}), key)
    hits = data.get("resultaten") or []
    return hits[0].get("kvkNummer") if hits else None


def sbi_activities(kvk_number: str, key: str) -> list[tuple[str, str, bool]]:
    """(SBI code, description, is main activity) for a KvK number; the main activity first."""
    data = _get(f"/v1/basisprofielen/{urllib.parse.quote(kvk_number)}", key)
    acts = [(a.get("sbiCode", ""), a.get("sbiOmschrijving", ""), str(a.get("indHoofdactiviteit", "")).lower() == "ja")
            for a in data.get("sbiActiviteiten") or []]
    return sorted(acts, key=lambda a: not a[2])
