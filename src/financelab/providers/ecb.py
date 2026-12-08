"""ECB Data Portal (SDMX REST API): HTTP only. Free, no API key.

Reuse is free, including commercially, if the source is quoted ("Source: ECB statistics") and the data is
not modified: https://www.ecb.europa.eu/stats/ecb_statistics/governance_and_quality_framework/html/usage_policy.en.html
"""

import urllib.request

# Euro area AAA government yield curve, Svensson model, 10-year spot rate (continuous compounding, % p.a.)
AAA_10Y_KEY = "YC/B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y"
DATA_URL = "https://data-api.ecb.europa.eu/service/data/{key}?format=csvdata&startPeriod={start}"


def series_csv(key: str, start: str) -> str:
    """One series as CSV from start (YYYY-MM-DD) to the latest observation."""
    req = urllib.request.Request(DATA_URL.format(key=key, start=start), headers={"User-Agent": "financelab"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8-sig")
