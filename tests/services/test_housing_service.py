"""Illustrative rows in CBS's shape, not real CBS data. Far-future dates sort first, so the test sees its own rows even
when real data is loaded; the transaction is rolled back afterwards.

Hand example, January 2999: house index 110 against 200 a year earlier = -45%; CPI 110 against 100 = +10% inflation;
real = 0.55 / 1.10 - 1 = -50%. The index fell from 200 to 100 in between: a -50% fall, deeper than any real one.
"""

from datetime import date
from decimal import Decimal as D

from financelab.ingestion.cbs import load_cpi, load_house_prices
from financelab.services.housing import dutch_house_prices
from tests.conftest import needs_db

pytestmark = needs_db

HOUSES = [
    {"Perioden": "2998MM01", "PrijsindexVerkoopprijzen_1": D(200), "OntwikkelingTOVEenJaarEerder_3": None,
     "VerkochteWoningen_4": 10, "GemiddeldeVerkoopprijs_7": D(400000)},
    {"Perioden": "2998MM06", "PrijsindexVerkoopprijzen_1": D(100), "OntwikkelingTOVEenJaarEerder_3": None,
     "VerkochteWoningen_4": 5, "GemiddeldeVerkoopprijs_7": D(200000)},
    {"Perioden": "2999MM01", "PrijsindexVerkoopprijzen_1": D(110), "OntwikkelingTOVEenJaarEerder_3": D("-45.0"),
     "VerkochteWoningen_4": 8, "GemiddeldeVerkoopprijs_7": None},
]
CPI = [{"Perioden": "2998MM01", "CPI_1": D(100), "JaarmutatieCPI_5": None},
       {"Perioden": "2999MM01", "CPI_1": D(110), "JaarmutatieCPI_5": D("10.0")}]


def test_nominal_real_and_worst_fall(session):
    load_cpi(session, fetch=lambda: CPI)
    load_house_prices(session, fetch=lambda: HOUSES)
    h = dutch_house_prices(session, months=2)
    jan, mid = h.months
    assert jan.month == date(2999, 1, 1) and jan.ours.value == D("-0.45") and jan.agrees is True
    assert jan.real.value == D("-0.5") and jan.sales == 8
    assert jan.average_price.value is None and "no average price" in jan.average_price.missing_reason
    assert mid.ours.value is None and mid.real.value is None  # no month a year earlier: missing, never 0
    assert h.worst_fall.value.depth == D("-0.5") and h.worst_fall.value.peak_date == date(2998, 1, 1)
