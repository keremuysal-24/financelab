"""Deutsche Bundesbank time-series database (SDMX REST API): HTTP only. Free, no API key.

Reuse allowed if the source is quoted ("Source: Deutsche Bundesbank") and the data is not altered:
https://www.bundesbank.de/en/homepage/user-information/terms-of-use-642972
"""

import urllib.request

DATA_URL = "https://api.statistiken.bundesbank.de/rest/data/{flow}/{key}?startPeriod={start}&format=csv&lang=en"
# Real yield (ISMA) of the inflation-linked Bund 0.1% 15 Apr 2033, indexed to euro area HICP excluding tobacco, daily
LINKER_ISIN = "DE0001030583"
LINKER_KEY = ("BBSSY", f"D.REN.EUR.A630.{LINKER_ISIN}.A")
# Bund term structure (Svensson), residual maturity of N whole years, daily
BUND_CURVE_KEY = ("BBSIS", "D.I.ZST.ZI.EUR.S1311.B.A604.R{years:02d}XX.R.A.A._Z._Z.A")


def series_csv(flow: str, key: str, start: str) -> str:
    """One series as CSV from start (YYYY-MM-DD) to the latest observation."""
    req = urllib.request.Request(DATA_URL.format(flow=flow, key=key, start=start), headers={"User-Agent": "financelab"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read().decode("utf-8-sig")
