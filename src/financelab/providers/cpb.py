"""CPB (Netherlands Bureau for Economic Policy Analysis): HTTP only.

Licence: CC BY 3.0 NL, reuse allowed with "CPB" named as source (cpb.nl/copyright, checked 2026-12-09).
CPB keeps no file of past forecasts, so each September (MEV) round's "verzamelde bijlagen" workbook is listed here.
There is no URL pattern; links were taken from each round's page on cpb.nl. MEV 2024 (Sep 2023) was published as
PDF only, and MEV 2017 and earlier use another layout, so they are left out.
"""

import urllib.request
from datetime import date

BASE = "https://www.cpb.nl/system/files/cpbmedia/"
MEV_ROUNDS = (  # (round, publication date, workbook path)
    ("MEV 2018", date(2017, 9, 19), "omnidownload/verzamelde_bijlagen_MEV_2018.xlsx"),
    ("MEV 2019", date(2018, 9, 18), "omnidownload/verzamelde_bijlagen_MEV_2019.xlsx"),
    ("MEV 2020", date(2019, 9, 17), "omnidownload/verzamelde_bijlagen_mev_2020.xlsx"),
    ("MEV 2021", date(2020, 9, 15), "omnidownload/verzamelde_bijlagen_mev_2021.xlsx"),
    ("MEV 2022", date(2021, 9, 21), "omnidownload/verzamelde_bijlagen_mev_2022.xlsx"),
    ("MEV 2023", date(2022, 9, 20), "omnidownload/verzamelde-bijlagen-mev2023-20sept2022.xlsx"),
    ("MEV 2025", date(2024, 9, 17), "omnidownload/verzamelde-bijlagen-mev2025-17-september.xlsx"),
    ("MEV 2026", date(2025, 9, 16), "verzamelde-bijlagen-MEV-2026-16-september-2025_1.xlsx"),
    ("MEV 2027", date(2026, 9, 15), "verzamelde-bijlagen-MEV2027-15-september-2026.xlsx"),
)


def workbook(path: str) -> bytes:
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "financelab"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()
