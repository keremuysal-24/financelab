from datetime import date
from decimal import Decimal

import pytest

from financelab.ingestion.cbs import load_cpi
from financelab.services.macro import dutch_inflation, dutch_period_inflation
from tests.conftest import needs_db

# Illustrative rows in CBS's shape, not real CBS data. Far-future dates sort first so the test sees its own rows
# even when real data is loaded; the transaction is rolled back afterwards.
ROWS = [
    {"Perioden": "2998MM01", "CPI_1": Decimal("100.00"), "JaarmutatieCPI_5": Decimal("1.0")},
    {"Perioden": "2999MM01", "CPI_1": Decimal("103.00"), "JaarmutatieCPI_5": Decimal("3.0")},  # 103/100 - 1 = 3%
    {"Perioden": "2999MM02", "CPI_1": None, "JaarmutatieCPI_5": Decimal("2.5")},  # flash estimate, no index
]


@needs_db
def test_recomputes_and_compares(session):
    load_cpi(session, fetch=lambda: ROWS)
    feb, jan = dutch_inflation(session, months=2).months
    assert jan.month == date(2999, 1, 1)
    assert jan.ours.value == Decimal("0.03") and jan.published.value == Decimal("0.03") and jan.agrees is True
    assert feb.ours.value is None and feb.agrees is None  # missing stays missing, never 0
    assert feb.cpi.missing_reason == "CBS has not published the index yet"


@needs_db
def test_period_inflation_from_stored_cpi(session):
    load_cpi(session, fetch=lambda: ROWS)
    source, r = dutch_period_inflation(session, "2998-01", "2999-01")
    assert r.value.total == Decimal("0.03") and r.value.months == 12  # 103 / 100 - 1
    assert "CBS" in source


def test_period_inflation_bad_month_is_value_error():
    with pytest.raises(ValueError, match="From: 'jan' is not a month"):
        dutch_period_inflation(None, "jan", "2999-01")
