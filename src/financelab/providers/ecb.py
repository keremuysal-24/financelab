"""ECB Data Portal (SDMX REST API): HTTP only. Free, no API key.

Reuse is free, including commercially, if the source is quoted ("Source: ECB statistics") and the data is
not modified: https://www.ecb.europa.eu/stats/ecb_statistics/governance_and_quality_framework/html/usage_policy.en.html
"""

import urllib.request

# Euro area AAA government yield curve, Svensson model, spot rates (continuous compounding, % p.a.), 3 months to 30 years
CURVE_MATURITIES = ("3M", "6M", "1Y", "2Y", "3Y", "5Y", "7Y", "10Y", "15Y", "20Y", "30Y")
AAA_CURVE_KEY = "YC/B.U2.EUR.4F.G_N_A.SV_C_YM." + "+".join(f"SR_{m}" for m in CURVE_MATURITIES)  # "+" = OR in SDMX
# ECB deposit facility rate: one row per decision date (% p.a.)
DFR_KEY = "FM/B.U2.EUR.4F.KR.DFR.LEV"
# Survey of Professional Forecasters: average point forecast of euro area HICP inflation, every horizon (%)
SPF_HICP_KEY = "SPF/Q.U2.HICP.POINT..Q.AVG"
# Long-term interest rate for convergence purposes (10-year government bond yield, monthly average, %): {geo} = NL or U2
LONG_RATE_KEY = "IRS/M.{geo}.L.L40.CI.0000.EUR.N.Z"
DATA_URL = "https://data-api.ecb.europa.eu/service/data/{key}?format=csvdata&startPeriod={start}"


def series_csv(key: str, start: str) -> str:
    """One series as CSV from start (YYYY-MM-DD) to the latest observation."""
    req = urllib.request.Request(DATA_URL.format(key=key, start=start), headers={"User-Agent": "financelab"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8-sig")
# Euro reference rate: US dollars per 1 euro, one row per business day
EURUSD_KEY = "EXR/D.USD.EUR.SP00.A"


def fx_key(ccy: str) -> str:
    """Euro reference rate: units of ccy per 1 euro, one row per TARGET business day."""
    return f"EXR/D.{ccy}.EUR.SP00.A"
