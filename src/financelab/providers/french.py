"""Kenneth French's data library (Dartmouth): HTTP and unzip only, no parsing.

Copyright Eugene F. Fama and Kenneth R. French; no redistribution terms are published, so the data
stays in the local database and is never committed.
"""

import io
import urllib.request
import zipfile

BASE_URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
FILES = {"US": "F-F_Research_Data_Factors_CSV.zip", "Europe": "Europe_3_Factors_CSV.zip"}


def factors_csv(region: str) -> str:
    """The 3-factor CSV (monthly table first, then annual) for "US" or "Europe"."""
    req = urllib.request.Request(BASE_URL + FILES[region], headers={"User-Agent": "financelab"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        archive = zipfile.ZipFile(io.BytesIO(resp.read()))
    return archive.read(archive.namelist()[0]).decode("latin-1")
