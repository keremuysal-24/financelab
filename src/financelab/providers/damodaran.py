"""Aswath Damodaran's implied equity risk premium for the S&P 500 (NYU Stern): HTTP only, no parsing.

Free to use; he asks that the data be acknowledged, so every stored value names him and this file.
"""

import urllib.request

ERP_URL = "https://pages.stern.nyu.edu/~adamodar/pc/implprem/ERPbymonth.xlsx"


def erp_xlsx() -> bytes:
    req = urllib.request.Request(ERP_URL, headers={"User-Agent": "financelab"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()
