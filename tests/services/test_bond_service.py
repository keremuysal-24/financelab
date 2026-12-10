"""Illustrative inputs, not market data: see tests/core/test_bonds.py for the hand example."""

from datetime import date
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient

from financelab.api.app import app
from financelab.db.models import Rate
from financelab.ingestion.ecb import curve_series
from financelab.providers.ecb import CURVE_MATURITIES
from financelab.services.bonds import price_bond
from tests.conftest import needs_db

DAY = date(2000, 1, 4)


def test_typed_yield_needs_no_curve_and_is_par_at_the_coupon():
    r = TestClient(app).get("/api/portfolio/bond", params={"coupon": "10", "years": "2", "ytm": "10"})
    assert r.status_code == 200
    b = r.json()["bond"]["value"]
    assert b["price_per_100"] == {"value": "100", "display": "100.00"} and b["modified"]["display"] == "1.74 years"


def test_bad_maturity_is_422():
    r = TestClient(app).get("/api/portfolio/bond", params={"coupon": "10", "years": "2.5", "ytm": "10"})
    assert r.status_code == 422 and "whole number" in r.json()["detail"]


@needs_db
def test_on_the_stored_curve(session):
    # every maturity at 0% (continuous = annual): a 2-year 10% bond is worth its undiscounted cash, 10 + 110 = 120
    for m in CURVE_MATURITIES:
        session.add(Rate(series=curve_series(m), rate_date=DAY, value=D(0), provenance="SOURCED", source="illustrative"))
    session.flush()
    r = price_bond(session, DAY, "10", "2")
    assert r.discounting == "curve" and r.curve_date == DAY and r.bond.value.price_per_100 == 120


@needs_db
def test_no_curve_is_a_lookup_error(session):
    with pytest.raises(LookupError, match="no ECB yield curve"):
        price_bond(session, date(1990, 1, 1), "10", "2")


def test_key_rate_durations_come_with_the_bond():
    # a 2-year bond has all its cash flows under the 2y key rate: KRD_2 = the whole duration, 1.74 years at 10%
    r = TestClient(app).get("/api/portfolio/bond", params={"coupon": "10", "years": "2", "ytm": "10"})
    risk = r.json()["curve_risk"]["value"]
    assert risk["key_rates"][0]["key_rate_duration"]["display"] == "1.74 years"
    assert risk["key_rates"][0]["share"]["display"] == "100.00%" and risk["total_duration"]["display"] == "1.74 years"
