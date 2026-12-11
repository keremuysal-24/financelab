"""Bank of England Statistical Interactive Database (IADB): HTTP only, free, no API key.

Licence: the Database is reusable under the UK Open Government Licence v3.0, and the Bank has no objection to
electronic storage (bankofengland.co.uk/legal and /statistics/yield-curves, checked 2026-12-12). Selected exchange
rate series are third-party data and excluded: don't load those from here.
"""

import urllib.request
from datetime import date

CSV_URL = ("https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp?csv.x=yes"
           "&Datefrom={start}&Dateto=now&SeriesCodes={code}&CSVF=TN&UsingCodes=Y&VPD=Y&VFD=N")
GILT_10Y_PAR = "IUDMNPY"  # Yield from British Government Securities, 10 year Nominal Par Yield (VRP model), percent


def series_csv(code: str, start: date) -> str:
    """One series as CSV, header 'DATE,<code>', dates like '09 Dec 2026'."""
    url = CSV_URL.format(code=code, start=start.strftime("%d/%b/%Y"))
    req = urllib.request.Request(url, headers={"User-Agent": "financelab"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8-sig")
