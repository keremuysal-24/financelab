from datetime import date
from decimal import Decimal

import pytest

from financelab.ingestion.cbs import load_cpi
from financelab.db.models import MacroObservation, Rate
from financelab.ingestion.ecb import DFR_SERIES, SPF_SERIES, curve_series
from financelab.providers.ecb import CURVE_MATURITIES
from financelab.ingestion.eurostat import FISCAL_UNIT, INDICATORS, fiscal_series, fiscal_source, ingest_indicator
from financelab.services.macro import (
    term_spread_history,
    dutch_inflation, dutch_period_inflation, euro_real_policy_rate, euro_yield_curve, nl_vs_euro_area, taylor_vs_ecb,
    debt_dynamics, cpb_forecast_accuracy,
)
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


# --- real ECB policy rate (illustrative values; 2998-2999 dates stay clear of real rows) ---

def _seed_ecb(session):
    session.add_all([
        Rate(series=DFR_SERIES, rate_date=date(2998, 6, 1), value=Decimal("0.03"), provenance="SOURCED", source="x"),
        Rate(series=DFR_SERIES, rate_date=date(2999, 3, 1), value=Decimal("0.02"), provenance="SOURCED", source="x"),
        MacroObservation(series=SPF_SERIES + "3000", period=date(2999, 1, 1), value=Decimal("0.025"),
                         unit="fraction", provenance="SOURCED", source="x"),
        MacroObservation(series=SPF_SERIES + "2999", period=date(2999, 1, 1), value=Decimal("0.04"),
                         unit="fraction", provenance="SOURCED", source="x"),  # current year: not the one used
    ])
    session.flush()


@needs_db
def test_real_policy_rate_hand_checkable(session):
    # deposit rate 2% (changed 2999-03-01), SPF 2999 Q1 round expects 2.5% for 3000:
    # r = 1.02 / 1.025 - 1 = -0.004878...
    _seed_ecb(session)
    r = euro_real_policy_rate(session, date(2999, 6, 1))
    assert r.policy_rate.value == Decimal("0.02") and "since 2999-03-01" in r.policy_rate.source
    assert r.expected_inflation.value == Decimal("0.025") and "2999 Q1 round, for 3000" in r.expected_inflation.source
    assert r.real_rate.value.quantize(Decimal("0.000001")) == Decimal("-0.004878")


@needs_db
def test_real_policy_rate_uses_rate_in_force_on_the_date(session):
    # on 2999-02-01 the March cut hasn't happened: 3% applies
    _seed_ecb(session)
    assert euro_real_policy_rate(session, date(2999, 2, 1)).policy_rate.value == Decimal("0.03")


# --- euro yield curve (illustrative; 2998-2999 dates stay clear of real rows) ---

def _seed_curve(session, day, two_year, ten_year):
    """A flat illustrative curve at 2%, with the 2Y and 10Y set, continuously compounded as the ECB stores it."""
    values = {m: Decimal("0.02") for m in CURVE_MATURITIES} | {"2Y": two_year, "10Y": ten_year}
    session.add_all([Rate(series=curve_series(m), rate_date=day, value=v, provenance="SOURCED", source="x")
                     for m, v in values.items()])
    session.flush()


@needs_db
def test_yield_curve_latest_and_year_earlier(session):
    _seed_curve(session, date(2998, 6, 1), Decimal("0.03"), Decimal("0.02"))  # inverted a year earlier
    _seed_curve(session, date(2999, 6, 1), Decimal("0"), Decimal("0.03"))
    c = euro_yield_curve(session, date(2999, 6, 5))
    assert c.latest.curve_date == date(2999, 6, 1) and c.year_earlier.curve_date == date(2998, 6, 1)
    pts = {p.maturity: p for p in c.latest.points}
    assert pts["3M"].years == Decimal("0.25") and pts["30Y"].years == 30
    # 10Y: e^0.03 - 1 = 0.0304545; 2Y: e^0 - 1 = 0 -> slope +0.0304545 (upward)
    assert pts["10Y"].spot.value.quantize(Decimal("0.0000001")) == Decimal("0.0304545")
    assert c.latest.slope_10y_2y.value.quantize(Decimal("0.0000001")) == Decimal("0.0304545")
    assert c.year_earlier.slope_10y_2y.value < 0  # 2% below 3%: inverted


@needs_db
def test_yield_curve_missing_maturity_stays_missing(session):
    _seed_curve(session, date(2999, 6, 1), Decimal("0.02"), Decimal("0.03"))
    session.query(Rate).filter(Rate.series == curve_series("2Y"), Rate.rate_date == date(2999, 6, 1)).delete()
    c = euro_yield_curve(session, date(2999, 6, 5)).latest
    assert next(p for p in c.points if p.maturity == "2Y").spot.value is None
    assert c.slope_10y_2y.value is None and "2Y" in c.slope_10y_2y.missing_reason


@needs_db
def test_nl_vs_euro_area_compares_the_latest_common_month(session):
    # guide 7.5, illustrative: NL 3.0% vs euro area 2.5% in Oct 2999 -> +0.5 pp. NL also has Nov 2999, the euro area
    # doesn't yet, so Nov is left out rather than compared with October.
    csv = ("geo,TIME_PERIOD,OBS_VALUE\nEA21,2999-09,2.0\nNL,2999-09,2.0\n"
           "EA21,2999-10,2.5\nNL,2999-10,3.0\nNL,2999-11,3.4\n")
    ingest_indicator(session, INDICATORS[0], fetch=lambda *a: csv)
    hicp = nl_vs_euro_area(session)[0]
    assert hicp.period == date(2999, 10, 1) and hicp.frequency == "monthly"
    assert (hicp.nl.value, hicp.euro_area.value, hicp.gap.value) == (Decimal("0.03"), Decimal("0.025"), Decimal("0.005"))
    assert hicp.gap.provenance.value == "CALCULATED" and hicp.nl.source.startswith("Source: Eurostat")
    assert [(p.period, p.nl) for p in hicp.history[-2:]] == [(date(2999, 9, 1), Decimal("0.02")),
                                                            (date(2999, 10, 1), Decimal("0.03"))]


@needs_db
def test_taylor_rule_vs_deposit_rate(session):
    # guide 7.6, illustrative: euro area inflation 3% in Jan 2999, r* 0.5%, output gap -1% -> rule 3.5%.
    # Deposit rate 2% from 10 Jan 2999 -> actual - rule = -1.5 pp (looser than the rule).
    ingest_indicator(session, INDICATORS[0], fetch=lambda *a: "geo,TIME_PERIOD,OBS_VALUE\nEA21,2999-01,3.0\nNL,2999-01,3.0\n")
    session.add(Rate(series=DFR_SERIES, rate_date=date(2999, 1, 10), value=Decimal("0.02"), provenance="SOURCED",
                     source="test"))
    session.flush()
    t = taylor_vs_ecb(session, date(2999, 2, 1), "0.5", "-1")
    assert t.month == date(2999, 1, 1) and t.inflation.value == Decimal("0.03")
    assert t.neutral_rate.provenance.value == "ASSUMPTION" and t.inflation_target.value == Decimal("0.02")
    assert t.rule_rate.value == Decimal("0.035") and t.actual_rate.value == Decimal("0.02")
    assert t.actual_minus_rule.value == Decimal("-0.015")
    # sensitivity: r* 0%, output gap 0% -> 0 + 3 + 0.5(1) + 0 = 3.5%; r* 1.5%, gap +2% -> 1.5 + 3 + 0.5 + 1 = 6%
    assert t.sensitivity[0].cells[2].rule == Decimal("0.035") and t.sensitivity[-1].cells[-1].rule == Decimal("0.060")
    assert (t.history[-1].month, t.history[-1].rule, t.history[-1].actual) == (date(2999, 1, 1), Decimal("0.035"), Decimal("0.02"))


@needs_db
def test_taylor_rule_core_inflation_and_r_star_band(session):
    # guide 7.6 variants, illustrative: core 2.4%, target 2%, gap 0, r* 0% to 1% -> band 2.6% to 3.6%
    from financelab.ingestion.eurostat import CORE_HICP
    ingest_indicator(session, CORE_HICP, fetch=lambda *a: "geo,TIME_PERIOD,OBS_VALUE\nEA21,2999-01,2.4\nNL,2999-01,2.0\n")
    t = taylor_vs_ecb(session, date(2999, 2, 1), "0", "0", measure="core", neutral_high_text="1")
    assert (t.measure, t.inflation.value) == ("core", Decimal("0.024"))
    assert (t.rule_rate.value, t.rule_rate_high.value) == (Decimal("0.026"), Decimal("0.036"))
    assert (t.history[-1].rule, t.history[-1].rule_high) == (Decimal("0.026"), Decimal("0.036"))
    with pytest.raises(ValueError, match="high end"):
        taylor_vs_ecb(session, date(2999, 2, 1), "1", "0", measure="core", neutral_high_text="0.5")


def test_taylor_rule_rejects_bad_input():
    with pytest.raises(ValueError, match="Neutral real rate"):
        taylor_vs_ecb(None, date(2999, 2, 1), "half a percent", "0")


def _fiscal(session, rows):
    sources = {"GD": "gov_10dd_edpt1", "D41PAY": "gov_10a_main", "B9": "gov_10a_main", "B1GQ": "nama_10_gdp"}
    for item, year, value in rows:
        session.add(MacroObservation(series=fiscal_series("NL", item), period=date(year, 1, 1), value=Decimal(value),
                                     unit=FISCAL_UNIT, provenance="SOURCED", source=fiscal_source(sources[item])))
    session.flush()


@needs_db
def test_debt_dynamics_history_and_projection(session):
    # guide 7.7, illustrative EUR amounts: debt 60 on GDP 100 in 2998; in 2999 GDP 104 (g 4%), interest 1.8 (r 3%),
    # balance -1.8 (pb 0), debt 61.8 -> d 59.4231%, all of the -0.5769 point change is snowball.
    _fiscal(session, [("GD", 2998, "60"), ("B1GQ", 2998, "100"), ("GD", 2999, "61.8"), ("B1GQ", 2999, "104"),
                      ("D41PAY", 2999, "1.8"), ("B9", 2999, "-1.8")])
    d = debt_dynamics(session, "NL")
    last = d.history[-1]
    assert d.latest_year == 2999 and (last.interest_rate, last.growth) == (Decimal("0.03"), Decimal("0.04"))
    assert last.r_minus_g == Decimal("-0.01") and last.stock_flow.quantize(Decimal("1e-9")) == 0
    # blank inputs: last year's r, g, pb as assumptions -> next year 59.4231% x 1.03 / 1.04 = 58.8517%
    assert d.interest_rate.provenance.value == "ASSUMPTION" and "2999" in d.interest_rate.source
    assert (d.path[0].year, d.path[0].debt_ratio.quantize(Decimal("0.000001"))) == (3000, Decimal("0.588517"))
    # typed inputs in percent: r 5%, g 3%, pb 1% -> pb* = 0.02 / 1.03 x 59.4231% = 1.1538%
    typed = debt_dynamics(session, "NL", "5", "3", "1")
    assert typed.primary_balance.value == Decimal("0.01")
    assert typed.stabilising_balance.value.quantize(Decimal("0.000001")) == Decimal("0.011538")


def test_debt_dynamics_rejects_unknown_country():
    with pytest.raises(ValueError, match="Country"):
        debt_dynamics(None, "XX")


@needs_db
def test_cpb_forecast_accuracy_both_vintages(session):
    from sqlalchemy import delete
    from financelab.ingestion.cpb import forecast_series, outcome_series
    # this transaction only (rolled back): drop real CPB rows so the statistics see the illustrative ones alone
    session.execute(delete(MacroObservation).where(MacroObservation.series.like("CPB_%")))
    add = lambda series, year, v, prov, src: session.add(MacroObservation(
        series=series, period=date(year, 1, 1), value=Decimal(v), unit="fraction", provenance=prov, source=src))
    # guide 7.8, illustrative GDP current-year forecasts: 2.0% (2997), none (2998), 1.0% (2999)
    add(forecast_series("GDP", 0), 2997, "0.02", "ESTIMATED", "round A")
    add(forecast_series("GDP", 0), 2999, "0.01", "ESTIMATED", "round C")
    # first published 3.0% and 2.0%; 2997 later revised to 3.4%. Naive forecasts: 2996 = 4.0% (for 2997), 2998 = 2.5% (for 2999)
    for year, first, latest in ((2996, "0.04", "0.04"), (2997, "0.03", "0.034"), (2998, "0.025", "0.025"), (2999, "0.02", "0.02")):
        add(outcome_series("GDP", "first"), year, first, "SOURCED", "first")
        add(outcome_series("GDP"), year, latest, "SOURCED", "latest")
    session.flush()
    (t,) = cpb_forecast_accuracy(session)
    assert (t.variable, t.horizon, [r.year for r in t.rows]) == ("GDP volume growth", 0, [2997, 2998, 2999])
    assert t.rows[1].forecast.missing_reason and t.rows[1].error_first.value is None  # the gap year stays missing
    assert t.rows[0].error_first.value == Decimal("0.01") and t.rows[0].error_latest.value == Decimal("0.014")
    # real-time: errors +1.0 and +1.0 -> ME +1.0, RMSE 1.0; latest: +1.4 and +1.0 -> ME +1.2
    assert (t.stats_first.value.count, t.stats_first.value.mean_error, t.stats_first.value.rmse) == (2, Decimal("0.01"), Decimal("0.01"))
    assert t.stats_latest.value.mean_error == Decimal("0.012")
    # naive errors: 3.0 - 4.0 = -1.0 and 2.0 - 2.5 = -0.5 -> RMSE sqrt((1 + 0.25) / 2) = 0.79; U = 1.0 / 0.79 = 1.26 (naive wins)
    assert t.rows[0].naive.value == Decimal("0.04") and t.rows[2].naive_error.value == Decimal("-0.005")
    assert round(t.theil_u.value, 2) == Decimal("1.26")


@needs_db
def test_term_spread_history_takes_each_months_last_day(session):
    # illustrative: in June 2999 the last day (the 30th) has 2Y 0, 10Y 3% -> e^0.03 - 1 = +3.04545%;
    # the 1st (inverted) is not month-end, so it is not shown. July: inverted, 2Y 3% vs 10Y 2% -> negative.
    _seed_curve(session, date(2999, 6, 1), Decimal("0.03"), Decimal("0.02"))
    _seed_curve(session, date(2999, 6, 30), Decimal("0"), Decimal("0.03"))
    _seed_curve(session, date(2999, 7, 15), Decimal("0.03"), Decimal("0.02"))
    h = term_spread_history(session, date(2999, 1, 1))
    assert [m.day for m in h] == [date(2999, 6, 30), date(2999, 7, 15)]
    assert h[0].slope_10y_2y.value.quantize(Decimal("0.0000001")) == Decimal("0.0304545")
    assert h[1].slope_10y_2y.value < 0


@needs_db
def test_term_spread_history_empty_is_a_lookup_error(session):
    with pytest.raises(LookupError, match="no ECB yield curve"):
        term_spread_history(session, date(3500, 1, 1))


@needs_db
def test_real_long_rates_nl_and_euro_area(session):
    # guide 7.6c, illustrative: NL 3.0%, euro area 4.0%, SPF longer-term 2.0% ->
    # NL real 1.03/1.02 - 1 = 0.98%, euro area 1.04/1.02 - 1 = 1.96%
    from financelab.ingestion.ecb import ingest_long_rates
    from financelab.services.macro import real_long_rates
    nominal = {"NL": "3.0", "U2": "4.0"}
    ingest_long_rates(session, fetch=lambda key, start: f"TIME_PERIOD,OBS_VALUE\n2999-01,{nominal[key.split('.')[1]]}\n")
    session.add(MacroObservation(series=SPF_SERIES + "LT", period=date(2998, 10, 1), value=Decimal("0.02"),
                                 unit="fraction", provenance="SOURCED", source="test"))
    session.flush()
    r = real_long_rates(session, date(2999, 2, 1))
    assert r.month == date(2999, 1, 1) and r.nl_nominal.value == Decimal("0.03")
    assert round(r.nl_real.value, 6) == Decimal("0.009804") and round(r.euro_area_real.value, 6) == Decimal("0.019608")
    assert r.nl_real.provenance.value == "CALCULATED" and "proxy" in r.expected_inflation.source
    assert r.history[-1].nl_real == r.nl_real.value


@needs_db
def test_real_long_rates_with_market_breakeven(session, monkeypatch):
    # guide 7.6c, illustrative, in 2999 so real data never collides: the linker is set to mature 2282 days
    # (6.2478 years) after 15 Jan 2999. Curve 3.00% at 6y and 3.08% at 7y -> nominal 3.0198%; real 1.0% ->
    # breakeven 1.030198/1.01 - 1 = 2.000%. NL 10y 4.0% in Jan 2999 -> real 1.04/1.02 - 1 = 1.961%.
    from datetime import timedelta
    from financelab.ingestion.bundesbank import LINKER_SERIES, curve_series
    from financelab.ingestion.ecb import long_rate_series
    from financelab.services import macro
    day = date(2999, 1, 15)
    monkeypatch.setattr(macro, "LINKER_MATURITY", day + timedelta(days=2282))
    for series, v, on in ((LINKER_SERIES, "0.01", day), (curve_series(6), "0.03", day), (curve_series(7), "0.0308", day),
                          (long_rate_series("NL"), "0.04", date(2999, 1, 1)), (long_rate_series("U2"), "0.05", date(2999, 1, 1))):
        session.add(Rate(series=series, rate_date=on, value=Decimal(v), provenance="SOURCED", source="test"))
    session.flush()
    r = macro.real_long_rates(session, date(2999, 1, 31), deflator="market")
    assert r.month == date(2999, 1, 1) and r.breakeven.day == day
    assert round(r.breakeven.nominal.value, 6) == Decimal("0.030198")
    assert round(r.expected_inflation.value, 5) == Decimal("0.02000")
    assert r.expected_inflation.provenance.value == "CALCULATED" and round(r.nl_real.value, 5) == Decimal("0.01961")
    with pytest.raises(ValueError, match="survey or market"):
        macro.real_long_rates(session, date(2999, 1, 31), deflator="swaps")
