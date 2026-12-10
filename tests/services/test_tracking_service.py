"""Figures are illustrative, not market data."""

from datetime import date, timedelta
from decimal import Decimal as D

import pytest

from financelab.core.values import CurrencyMismatchError
from financelab.db.models import Price
from financelab.ingestion.market import ADJUSTED_SOURCE
from financelab.services.tracking import tracking_report
from tests.conftest import needs_db

pytestmark = needs_db

START = date(2000, 1, 3)


def add(session, symbol, closes, currency="USD"):
    for week, c in enumerate(closes):
        session.add(Price(symbol=symbol, price_date=START + timedelta(weeks=week), close=D(c), currency=currency,
                          provenance="SOURCED", source=ADJUSTED_SOURCE))
    session.flush()


def test_holding_that_matches_its_benchmark_has_no_tracking_error(session):
    add(session, "TTEST", ["100", "110", "99"])
    add(session, "TBENCH", ["50", "55", "49.5"])  # the same +10% / -10%
    r = tracking_report(session, "ttest", START + timedelta(weeks=2), "tbench")
    assert r.tracking.value.tracking_error == 0 and r.benchmark == "TBENCH" and r.currency == "USD"


def test_benchmark_in_another_currency_is_refused(session):
    add(session, "TTEST", ["100", "110", "99"])
    add(session, "TBENCH", ["50", "55", "49.5"], currency="EUR")
    with pytest.raises(CurrencyMismatchError):
        tracking_report(session, "TTEST", START + timedelta(weeks=2), "TBENCH")
