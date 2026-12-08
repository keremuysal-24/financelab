"""All figures here are illustrative, not real Eurostat data. Periods are in 2998 so they never meet real rows."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select

from financelab.db.models import MacroObservation
from financelab.ingestion.eurostat import INDICATORS, ingest_fiscal, ingest_indicator, parse_csv, parse_levels, series
from tests.conftest import needs_db

HICP = INDICATORS[0]

# Same columns as real Eurostat SDMX-CSV.
CSV = ("DATAFLOW,LAST UPDATE,freq,unit,coicop18,geo,TIME_PERIOD,OBS_VALUE,OBS_FLAG,CONF_STATUS\n"
       "ESTAT:PRC_HICP_MINR(1.0),01/12/26 11:00:00,M,RCH_A,TOTAL,EA21,2998-10,2.5,,\n"
       "ESTAT:PRC_HICP_MINR(1.0),01/12/26 11:00:00,M,RCH_A,TOTAL,EA21,2998-11,,,\n"  # blank: skipped, never 0
       "ESTAT:PRC_HICP_MINR(1.0),01/12/26 11:00:00,M,RCH_A,TOTAL,NL,2998-10,3.0,,\n"
       "ESTAT:PRC_HICP_MINR(1.0),01/12/26 11:00:00,M,RCH_A,TOTAL,NL,2998-11,3.1,e,\n")


def test_parse_percent_to_fraction():
    # 3.0% / 100 = 0.03; months keyed by their first day
    assert parse_csv(CSV) == [("EA21", date(2998, 10, 1), Decimal("0.025")),
                              ("NL", date(2998, 10, 1), Decimal("0.03")),
                              ("NL", date(2998, 11, 1), Decimal("0.031"))]


def test_parse_quarter_and_negative_growth():
    # 2998-Q3 starts on 1 July; GDP can shrink: -1.2% -> -0.012
    assert parse_csv("geo,TIME_PERIOD,OBS_VALUE\nNL,2998-Q3,-1.2\n") == [("NL", date(2998, 7, 1), Decimal("-0.012"))]


@pytest.mark.parametrize(("text", "fragment"), [
    ("country,period,value\nNL,2998-10,3.0\n", "layout changed"),
    ("geo,TIME_PERIOD,OBS_VALUE\nNL,2998-10,104.2\n", "unit"),  # an index level instead of a rate lands here
])
def test_parse_rejects_unexpected_file(text, fragment):
    with pytest.raises(ValueError, match=fragment):
        parse_csv(text)


@needs_db
def test_ingest_stores_both_sides_and_updates_revisions(session):
    assert ingest_indicator(session, HICP, fetch=lambda *a: CSV) == 3
    revised = CSV.replace("NL,2998-11,3.1,e", "NL,2998-11,3.2,")
    ingest_indicator(session, HICP, fetch=lambda *a: revised)
    rows = session.execute(select(MacroObservation.series, MacroObservation.period, MacroObservation.value)
                           .where(MacroObservation.period >= date(2998, 1, 1),
                                  MacroObservation.series.in_([series("NL", HICP), series("EA21", HICP)]))
                           .order_by(MacroObservation.series, MacroObservation.period)).all()
    assert rows == [("EA21_HICP_YOY", date(2998, 10, 1), Decimal("0.025")),
                    ("NL_HICP_YOY", date(2998, 10, 1), Decimal("0.03")),
                    ("NL_HICP_YOY", date(2998, 11, 1), Decimal("0.032"))]  # flash 3.1% revised to 3.2%


@needs_db
def test_ingest_refuses_one_sided_data(session):
    nl_only = "geo,TIME_PERIOD,OBS_VALUE\nNL,2998-10,3.0\n"
    with pytest.raises(LookupError, match="EA21"):
        ingest_indicator(session, HICP, fetch=lambda *a: nl_only)


FISCAL_CSV = ("DATAFLOW,LAST UPDATE,freq,unit,sector,na_item,geo,TIME_PERIOD,OBS_VALUE,OBS_FLAG,CONF_STATUS\n"
              "ESTAT:GOV_10A_MAIN(1.0),x,A,MIO_EUR,S13,B9,NL,2998,-1800.5,,\n"
              "ESTAT:GOV_10A_MAIN(1.0),x,A,MIO_EUR,S13,D41PAY,NL,2998,1800.5,p,\n"
              "ESTAT:GOV_10A_MAIN(1.0),x,A,MIO_EUR,S13,D41PAY,NL,2999,,,\n")  # blank: skipped


def test_parse_levels_keeps_euro_amounts():
    assert parse_levels(FISCAL_CSV) == [("NL", "B9", date(2998, 1, 1), Decimal("-1800.5")),
                                        ("NL", "D41PAY", date(2998, 1, 1), Decimal("1800.5"))]


def test_parse_levels_rejects_percent_of_gdp():
    with pytest.raises(ValueError, match="EUR million"):
        parse_levels("geo,na_item,unit,TIME_PERIOD,OBS_VALUE\nNL,GD,PC_GDP,2998,44.7\n")


@needs_db
def test_ingest_fiscal_refuses_missing_geo(session):
    # only NL in the file, but every FISCAL_GEOS country is required
    with pytest.raises(LookupError, match="EA21"):
        ingest_fiscal(session, "gov_10a_main", "x", ("D41PAY", "B9"), fetch=lambda *a: FISCAL_CSV)
