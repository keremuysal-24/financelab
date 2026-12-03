"""CBS StatLine open data (Statistics Netherlands): HTTP only. Free, no API key, licence CC BY 4.0 (cite "CBS")."""

import json
import urllib.parse
import urllib.request
from decimal import Decimal

BASE = "https://opendata.cbs.nl/ODataApi/odata/{table}/TypedDataSet"


def typed_dataset(table: str, filter_: str, select: str) -> list[dict]:
    """Rows of a StatLine table. Numbers come back as Decimal, never float; a blank cell is None."""
    query = urllib.parse.urlencode({"$format": "json", "$filter": filter_, "$select": select})
    req = urllib.request.Request(f"{BASE.format(table=table)}?{query}", headers={"User-Agent": "financelab"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read(), parse_float=Decimal)["value"]
