from datetime import date
from decimal import Decimal

from financelab.core.macro import (
    debt_path, debt_stabilising_balance, debt_year, forecast_errors, theil_u, gap, period_inflation, taylor_rule, year_on_year, term_spread,
)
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


Q = Decimal("0.000001")


def test_debt_year_hand_checkable():
    # guide 7.7, illustrative, in EUR bn: debt 60 on GDP 100 (d 60%); GDP grows to 104 (g 4%); interest 1.8 (r 3%);
    # primary balance 0, so the budget balance is -1.8 and debt ends at 61.8 -> d = 61.8 / 104 = 59.4231%.
    y = debt_year(Decimal(60), Decimal("61.8"), Decimal("1.8"), Decimal("-1.8"), Decimal(100), Decimal(104)).value
    assert (y.r, y.g, y.primary_balance) == (Decimal("0.03"), Decimal("0.04"), Decimal(0))
    assert y.debt_ratio.quantize(Q) == Decimal("0.594231")
    # snowball = (0.03 - 0.04) / 1.04 * 0.60 = -0.5769 points, and it is the whole change
    assert y.snowball.quantize(Q) == y.change.quantize(Q) == Decimal("-0.005769")
    assert y.stock_flow.quantize(Q) == 0


def test_debt_year_stock_flow_is_the_residual():
    # same year, but the government also borrows 1.04 to buy assets: debt 62.84, sfa = 1.04 / 104 = 1 point
    y = debt_year(Decimal(60), Decimal("62.84"), Decimal("1.8"), Decimal("-1.8"), Decimal(100), Decimal(104)).value
    assert y.stock_flow.quantize(Q) == Decimal("0.01")


def test_debt_year_refuses_zero_gdp():
    assert debt_year(Decimal(60), Decimal(61), Decimal(1), Decimal(-1), Decimal(0), Decimal(104)).missing_reason


def test_debt_path_and_stabilising_balance():
    # d 60%, r 3%, g 4%, pb 0: 0.60 x 1.03 / 1.04 = 59.4231%, then 59.4231% x 1.03 / 1.04 = 58.8517%
    assert [d.quantize(Q) for d in debt_path(Decimal("0.6"), Decimal("0.03"), Decimal("0.04"), Decimal(0), 2)] == [
        Decimal("0.594231"), Decimal("0.588517")]
    # pb* = (0.03 - 0.04) / 1.04 x 0.60 = -0.5769%: a primary deficit of 0.58% of GDP keeps debt flat
    pb = debt_stabilising_balance(Decimal("0.6"), Decimal("0.03"), Decimal("0.04")).value
    assert pb.quantize(Q) == Decimal("-0.005769")
    assert debt_path(Decimal("0.6"), Decimal("0.03"), Decimal("0.04"), pb, 3)[-1].quantize(Q) == Decimal("0.6")


def test_forecast_errors_hand_checkable():
    # guide 7.8, illustrative: forecast 2.0%, outcome 3.0% -> error +1.0 point
    assert forecast_errors([(Decimal("0.02"), Decimal("0.03"))]).value.mean_error == Decimal("0.01")
    # errors +2, +2, -2, +2 points: ME = 4/4 = +1 (too low on average), MAE = 8/4 = 2, RMSE = sqrt(16/4) = 2
    pairs = [(Decimal("0.01"), Decimal("0.03")), (Decimal("0.02"), Decimal("0.04")),
             (Decimal("0.03"), Decimal("0.01")), (Decimal("0.00"), Decimal("0.02"))]
    e = forecast_errors(pairs).value
    assert (e.count, e.mean_error, e.mean_absolute_error, e.rmse) == (4, Decimal("0.01"), Decimal("0.02"), Decimal("0.02"))


def test_forecast_errors_needs_data():
    assert forecast_errors([]).missing_reason == "no forecast with a known outcome"


def test_rmse_flags_one_big_miss():
    # guide 7.8: errors +4, 0, 0, 0 points -> same ME (+1) as above, MAE only 1, but RMSE = sqrt(16/4) = 2
    pairs = [(Decimal("0.00"), Decimal("0.04"))] + [(Decimal("0.02"), Decimal("0.02"))] * 3
    e = forecast_errors(pairs).value
    assert (e.mean_error, e.mean_absolute_error, e.rmse) == (Decimal("0.01"), Decimal("0.01"), Decimal("0.02"))


def test_theil_u_hand_checkable():
    # guide 7.8: CPB errors +2, +2, -2, +2 points (RMSE 2); naive errors +4, +4, -4, +4 (RMSE 4) -> U = 2 / 4 = 0.5
    assert theil_u(Decimal("0.02"), Decimal("0.04")).value == Decimal("0.5")
    assert theil_u(Decimal("0.02"), Decimal("0")).missing_reason


def test_breakeven_and_interpolation_guide_example():
    # guide 7.6c breakeven, illustrative: nominal 3.0%, real 1.0% -> 1.03/1.01 - 1 = 1.98%;
    # 6.25 years between 3.00% at 6y and 3.08% at 7y -> 3.02%
    import pytest
    from financelab.core.macro import breakeven_inflation, interpolate_yield
    be = breakeven_inflation(Decimal("0.03"), Decimal("0.01"))
    assert round(be.value, 6) == Decimal("0.019802") and be.provenance == Provenance.CALCULATED
    assert interpolate_yield(Decimal("6.25"), (Decimal(6), Decimal("0.03")), (Decimal(7), Decimal("0.0308"))) == Decimal("0.0302")
    with pytest.raises(ValueError, match="not between"):
        interpolate_yield(Decimal("7.5"), (Decimal(6), Decimal("0.03")), (Decimal(7), Decimal("0.0308")))
