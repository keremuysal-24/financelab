from datetime import date
from decimal import Decimal

from financelab.core.macro import gap, period_inflation, taylor_rule, year_on_year, term_spread
from financelab.core.values import Provenance

# Illustrative index values, not real CBS data.


def test_hand_example():
    # Index 100 in Jan 2024, 103 in Jan 2025: prices rose 3 over 100 -> 3% inflation.
    r = year_on_year({date(2024, 1, 1): Decimal("100"), date(2025, 1, 1): Decimal("103")}, date(2025, 1, 1))
    assert r.value == Decimal("0.03")
    assert r.provenance is Provenance.CALCULATED


def test_missing_month_is_none_not_zero():
    r = year_on_year({date(2025, 1, 1): Decimal("103")}, date(2025, 1, 1))
    assert r.value is None and "2024-01" in r.missing_reason
    r = year_on_year({date(2024, 1, 1): Decimal("100")}, date(2025, 1, 1))
    assert r.value is None and "2025-01" in r.missing_reason


def test_period_inflation_hand_checkable():
    # 100 -> 121 over 24 months: 21% in total, sqrt(1.21) - 1 = 10% a year
    index = {date(2020, 1, 1): Decimal("100"), date(2022, 1, 1): Decimal("121")}
    r = period_inflation(index, date(2020, 1, 1), date(2022, 1, 1))
    assert r.value.total == Decimal("0.21")
    assert r.value.per_year == Decimal("0.1")
    assert r.value.months == 24
    assert r.provenance is Provenance.CALCULATED


def test_period_inflation_missing_month_is_none_not_zero():
    index = {date(2020, 1, 1): Decimal("100")}
    assert period_inflation(index, date(2020, 1, 1), date(2021, 1, 1)).missing_reason == "no index for 2021-01"


def test_period_inflation_needs_end_after_start():
    index = {date(2020, 1, 1): Decimal("100")}
    assert period_inflation(index, date(2020, 1, 1), date(2020, 1, 1)).missing_reason == "end month must be after start month"


def test_term_spread_hand_checkable():
    # illustrative: 10y 3.0% - 2y 2.5% = +0.5 points = +50 bp (upward sloping)
    assert term_spread(Decimal("0.03"), Decimal("0.025")).value == Decimal("0.005")
    # 10y 2.4% - 2y 2.9% = -50 bp: inverted
    assert term_spread(Decimal("0.024"), Decimal("0.029")).value == Decimal("-0.005")


def test_gap_hand_checkable():
    # guide 7.5, illustrative: NL inflation 3.0% - euro area 2.5% = +0.5 pp
    r = gap(Decimal("0.030"), Decimal("0.025"))
    assert r.value == Decimal("0.005") and r.provenance is Provenance.CALCULATED
    # NL unemployment 4.0% - euro area 6.5% = -2.5 pp
    assert gap(Decimal("0.040"), Decimal("0.065")).value == Decimal("-0.025")


def test_taylor_rule_hand_checkable():
    # guide 7.6, illustrative: r* 0.5%, pi 3%, pi* 2%, gap -1%: 0.5 + 3 + 0.5(1) + 0.5(-1) = 3.5%
    r = taylor_rule(Decimal("0.005"), Decimal("0.03"), Decimal("0.02"), Decimal("-0.01"))
    assert r.value == Decimal("0.035") and r.provenance is Provenance.CALCULATED
    # Taylor principle: one more point of inflation raises the rule rate by 1.5 points
    assert taylor_rule(Decimal("0.005"), Decimal("0.04"), Decimal("0.02"), Decimal("-0.01")).value == Decimal("0.050")
