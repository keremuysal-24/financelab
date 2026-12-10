"""All figures here are illustrative, not real ECB data. Dates are in 1999 so they never meet real fetched rows."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select

from financelab.db.models import MacroObservation, Rate
from financelab.ingestion.ecb import (
    DFR_SERIES, EUR_RATE_SERIES, SPF_SERIES, curve_series, ingest_curve, ingest_policy_rate, ingest_spf, parse_curve_csv,
    parse_ecb_csv, parse_spf_csv,
)
from tests.conftest import needs_db

# Same column names as the real ECB csvdata, trimmed to the ones the parser reads plus one neighbour.
CSV = ("KEY,TIME_PERIOD,OBS_VALUE,OBS_STATUS\n"
       "YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y,1999-11-25,,A\n"  # blank: skipped, never read as 0
       "YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y,1999-11-26,3.30,A\n")


def test_parse_percent_to_fraction():
    # 3.30% / 100 = 0.033
    assert parse_ecb_csv(CSV) == [(date(1999, 11, 26), Decimal("0.033"))]


def test_negative_yield_allowed():
    # euro yields were below zero in 2015-2021; -0.50% -> -0.005
    assert parse_ecb_csv("TIME_PERIOD,OBS_VALUE\n1999-11-26,-0.50\n") == [(date(1999, 11, 26), Decimal("-0.005"))]


@pytest.mark.parametrize(("text", "fragment"), [
    ("DATE,VALUE\n1999-11-26,3.30\n", "layout changed"),
    ("TIME_PERIOD,OBS_VALUE\n1999-11-26,330\n", "unit"),  # basis points or a shifted column would land here
])
def test_parse_rejects_unexpected_file(text, fragment):
    with pytest.raises(ValueError, match=fragment):
        parse_ecb_csv(text)


def curve_csv(maturities=("3M", "6M", "1Y", "2Y", "3Y", "5Y", "7Y", "10Y", "15Y", "20Y", "30Y")) -> str:
    """Every maturity on one day: 1.00% at 3M rising by 0.25 point a step (illustrative), 10Y = 2.75%."""
    rows = [f"YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_{m},SR_{m},1999-11-26,{1 + 0.25 * i:.2f}" for i, m in enumerate(maturities)]
    return "KEY,DATA_TYPE_FM,TIME_PERIOD,OBS_VALUE\n" + "\n".join(rows) + "\n"


def test_parse_curve_reads_the_maturity():
    assert parse_curve_csv(curve_csv(("3M", "10Y"))) == [("3M", date(1999, 11, 26), Decimal("0.01")),
                                                          ("10Y", date(1999, 11, 26), Decimal("0.0125"))]


def test_parse_curve_rejects_non_spot_rates():
    with pytest.raises(ValueError, match="not a spot rate"):
        parse_curve_csv("DATA_TYPE_FM,TIME_PERIOD,OBS_VALUE\nPY_10Y,1999-11-26,3.0\n")


@needs_db
def test_ingest_curve_idempotent_and_sourced(session):
    ingest_curve(session, fetch=lambda key, start: curve_csv(), today=date(1999, 11, 27))
    ingest_curve(session, fetch=lambda key, start: curve_csv(), today=date(1999, 11, 27))
    rows = session.scalars(select(Rate).where(Rate.series == EUR_RATE_SERIES, Rate.rate_date < date(2000, 1, 1))).all()
    assert [r.value for r in rows] == [Decimal("0.0275")]  # 10Y is the 8th step: 1.00 + 7 x 0.25 = 2.75%
    assert rows[0].provenance == "SOURCED" and "ECB statistics" in rows[0].source
    assert curve_series("3M") == "EA_AAA3M_CC"


@needs_db
def test_ingest_curve_refuses_a_partial_curve(session):
    with pytest.raises(LookupError, match="30Y"):
        ingest_curve(session, fetch=lambda key, start: curve_csv(("3M", "10Y")), today=date(1999, 11, 27))


# Deposit facility rate: one row per decision date, like the real FM file.
DFR_CSV = ("KEY,TIME_PERIOD,OBS_VALUE\n"
           "FM.B.U2.EUR.4F.KR.DFR.LEV,2998-06-01,2.00\n"
           "FM.B.U2.EUR.4F.KR.DFR.LEV,2998-09-01,2.50\n")  # far future: real history starts in 1999

# SPF: one row per horizon per survey round; quarters as "YYYY-Qn".
SPF_CSV = ("KEY,FCT_HORIZON,TIME_PERIOD,OBS_VALUE\n"
           "SPF.Q.U2.HICP.POINT.2000.Q.AVG,2000,1999-Q4,2.50\n"
           "SPF.Q.U2.HICP.POINT.LT.Q.AVG,LT,1999-Q4,2.00\n"
           "SPF.Q.U2.HICP.POINT.2001.Q.AVG,2001,1999-Q4,\n")  # blank: skipped


def test_parse_spf_quarter_and_horizon():
    # 1999-Q4 starts on 1 October; 2.50% -> 0.025
    assert parse_spf_csv(SPF_CSV) == [("2000", date(1999, 10, 1), Decimal("0.025")),
                                      ("LT", date(1999, 10, 1), Decimal("0.02"))]


@needs_db
def test_ingest_policy_rate_and_spf(session):
    ingest_policy_rate(session, fetch=lambda key, start: DFR_CSV)
    ingest_spf(session, fetch=lambda key, start: SPF_CSV, today=date(1999, 12, 1))
    dfr = session.scalars(select(Rate.value).where(Rate.series == DFR_SERIES, Rate.rate_date > date(2900, 1, 1))
                          .order_by(Rate.rate_date)).all()
    assert dfr == [Decimal("0.02"), Decimal("0.025")]
    spf = session.scalars(select(MacroObservation).where(MacroObservation.series == SPF_SERIES + "2000",
                                                         MacroObservation.period == date(1999, 10, 1))).one()
    assert (spf.value, spf.unit, spf.provenance) == (Decimal("0.025"), "fraction", "SOURCED")


def test_daily_fx_is_stored_as_published_not_as_a_percent():
    from financelab.ingestion.ecb import parse_fx_daily

    text = "KEY,TIME_PERIOD,OBS_VALUE\nEXR.D.USD.EUR.SP00.A,2026-03-05,\nEXR.D.USD.EUR.SP00.A,2026-03-06,1.0850\n"
    assert parse_fx_daily(text) == [(date(2026, 3, 6), Decimal("1.0850"))]  # the blank day is skipped
    with pytest.raises(ValueError, match="implausible"):
        parse_fx_daily(text.replace("1.0850", "108.50"))
