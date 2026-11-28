"""US Treasury daily par yield curve: HTTP only. Official, free, no API key."""

import urllib.request

CSV_URL = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/"
           "{year}/all?type=daily_treasury_yield_curve&field_tdr_date_value={year}&page&_format=csv")


def daily_csv(year: int) -> str:
    req = urllib.request.Request(CSV_URL.format(year=year), headers={"User-Agent": "financelab"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8-sig")
