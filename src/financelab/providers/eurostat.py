"""Eurostat dissemination API (SDMX 2.1): HTTP only. Free, no API key.

Licence: CC BY 4.0, commercial reuse allowed; acknowledge "Source: Eurostat" (ec.europa.eu/eurostat/web/main/help/copyright-notice).
"""

import urllib.request

DATA_URL = "https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/{dataset}/{key}?format=SDMX-CSV&startPeriod={start}"


def sdmx_csv(dataset: str, key: str, start: str) -> str:
    """One dataset filtered by key (dimensions joined by '.', '+' = or) from start (YYYY-MM or YYYY-Qn), as CSV."""
    req = urllib.request.Request(DATA_URL.format(dataset=dataset, key=key, start=start),
                                 headers={"User-Agent": "financelab"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read().decode("utf-8-sig")
