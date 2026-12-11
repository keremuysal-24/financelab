"""Illustrative figures only. Company from the valuation-service fixture (price 50), with net debt 40m and 10m shares typed in.
Segments: A 10m x 8 = 80m, B 5m x 12 = 60m -> EV 140m; equity 140 - 40 = 100m; / 10m shares = 10.00; vs price 50: -80%."""

from dataclasses import replace
from decimal import Decimal as D

import pytest

from financelab.core.values import Money
from financelab.services.sotp import value_sotp
from tests.conftest import needs_db
from tests.services.test_company_valuation_service import INPUTS, TICKER, TODAY, seed

pytestmark = needs_db
OV = replace(INPUTS, net_debt=D(40_000_000), diluted_shares=D(10_000_000))
ROWS = [{"name": "A", "ebitda": "10", "multiple": "8"}, {"name": "B", "ebitda": "5", "multiple": "12"}, {"name": "", "ebitda": "", "multiple": ""}]


def test_sotp_hand_example(session):
    seed(session)
    s = value_sotp(session, TICKER, ROWS, OV, TODAY)
    assert [n for n, _ in s.result.value.segment_values] == ["A", "B"]  # the blank row is skipped
    b = s.result.value.bridge
    assert b.enterprise_value == Money(D(140_000_000), "USD") and b.value_per_share == Money(D(10), "USD")
    assert s.upside.value == D("-0.8")


def test_bad_segment_input_raises(session):
    seed(session)
    with pytest.raises(ValueError, match="A multiple"):
        value_sotp(session, TICKER, [{"name": "A", "ebitda": "10", "multiple": "eight"}], OV, TODAY)
