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


def test_benchmark_in_an_unconvertible_currency_is_refused(session):
    add(session, "TTEST", ["100", "110", "99"])
    add(session, "TBENCH", ["50", "55", "49.5"], currency="GBP")
    with pytest.raises(CurrencyMismatchError, match="only EUR and USD"):
        tracking_report(session, "TTEST", START + timedelta(weeks=2), "TBENCH")


def test_dollar_holding_against_a_euro_benchmark_is_compared_in_euros(session):
    """Flat at 1.25 dollars per euro: $100, $110, $99 become EUR 80, 88, 79.20, the same +10% / -10% as the
    euro benchmark, so the tracking error is 0."""
    add(session, "TTEST", ["100", "110", "99"])
    add(session, "TBENCH", ["50", "55", "49.5"], currency="EUR")
    days = [START + timedelta(days=k) for k in range(2 * 7 + 5)]
    fx = lambda key, start: "TIME_PERIOD,OBS_VALUE\n" + "".join(f"{d},1.25\n" for d in days)  # noqa: E731
    r = tracking_report(session, "TTEST", START + timedelta(weeks=2), "TBENCH", fx=fx)
    assert r.currency == "EUR" and "ECB euro reference rate" in r.conversion
    assert r.tracking.value.tracking_error == 0
