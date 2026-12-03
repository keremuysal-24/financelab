from datetime import date
from decimal import Decimal

from sqlalchemy import select

from financelab.db.models import MacroObservation
from financelab.ingestion.cbs import CPI_SERIES, INFLATION_SERIES, load_cpi, parse_monthly
from tests.conftest import needs_db

# Illustrative rows in CBS's shape, not real CBS data. Dates are in 1999 so they never meet real loaded rows.
ROWS = [
    {"Perioden": "1999MM10", "CPI_1": Decimal("100.00"), "JaarmutatieCPI_5": Decimal("2.0")},
    {"Perioden": "1999JJ00", "CPI_1": Decimal("99.00"), "JaarmutatieCPI_5": Decimal("1.5")},  # yearly average: skipped
    {"Perioden": "1999MM11", "CPI_1": None, "JaarmutatieCPI_5": Decimal("3.4")},  # flash estimate: no index, not 0
    {"Perioden": "1999MM12", "CPI_1": Decimal("101.50"), "JaarmutatieCPI_5": Decimal("2.5")},
]


def test_parse_monthly_keeps_months_only():
    assert parse_monthly(ROWS, "CPI_1") == {date(1999, 10, 1): Decimal("100.00"), date(1999, 12, 1): Decimal("101.50")}


def stored(session, series):
    return session.execute(select(MacroObservation.period, MacroObservation.value, MacroObservation.unit)
                           .where(MacroObservation.series == series, MacroObservation.period < date(2000, 1, 1))
                           .order_by(MacroObservation.period)).all()


@needs_db
def test_load_stores_index_and_inflation_as_fraction(session):
    load_cpi(session, fetch=lambda: ROWS)
    assert stored(session, CPI_SERIES) == [(date(1999, 10, 1), Decimal("100"), "2025=100"),
                                           (date(1999, 12, 1), Decimal("101.5"), "2025=100")]
    # 3.4% is stored as 0.034, the same convention as the rates table
    assert (date(1999, 11, 1), Decimal("0.034"), "fraction") in stored(session, INFLATION_SERIES)


@needs_db
def test_reload_updates_revised_month(session):
    load_cpi(session, fetch=lambda: ROWS)
    final = [*ROWS[:2], {"Perioden": "1999MM11", "CPI_1": Decimal("100.80"), "JaarmutatieCPI_5": Decimal("3.3")}]
    load_cpi(session, fetch=lambda: final)
    assert (date(1999, 11, 1), Decimal("100.8"), "2025=100") in stored(session, CPI_SERIES)
    assert (date(1999, 11, 1), Decimal("0.033"), "fraction") in stored(session, INFLATION_SERIES)
