"""Illustrative curve, not ECB data: every maturity at 0%, so PV = the sum of the payments."""

from datetime import date
from decimal import Decimal as D

import pytest

from financelab.db.models import Rate
from financelab.ingestion.ecb import curve_series
from financelab.providers.ecb import CURVE_MATURITIES
from financelab.services.pension import compute_funding_on_curve
from tests.conftest import needs_db

pytestmark = needs_db
DAY = date(2000, 1, 4)


def test_funding_on_the_stored_curve(session):
    for m in CURVE_MATURITIES:
        session.add(Rate(series=curve_series(m), rate_date=DAY, value=D(0), provenance="SOURCED", source="illustrative"))
    session.flush()
    r = compute_funding_on_curve(session, DAY, "220", "0", "100", "2")
    # zero rates 0%: PV 200, funding ratio 110%, modified duration (1 x 100 + 2 x 100) / 200 = 1.5
    assert r.curve_date == DAY
    assert r.funding.value.liabilities.amount == 200 and r.funding.value.funding_ratio == D("1.1")
    assert r.funding.value.liability_duration == D("1.5")


def test_no_curve_stored_is_a_lookup_error(session):
    with pytest.raises(LookupError, match="no ECB yield curve"):
        compute_funding_on_curve(session, date(1990, 1, 1), "220", "0", "100", "2")
