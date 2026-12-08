"""All figures here are illustrative, not real ECB data. Dates are in 1999 so they never meet real fetched rows."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select

from financelab.db.models import Rate
from financelab.ingestion.ecb import EUR_RATE_SERIES, ingest_eur_rate, parse_ecb_csv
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


@needs_db
def test_ingest_idempotent_and_sourced(session):
    ingest_eur_rate(session, fetch=lambda key, start: CSV, today=date(1999, 11, 27))
    ingest_eur_rate(session, fetch=lambda key, start: CSV, today=date(1999, 11, 27))
    rows = session.scalars(select(Rate).where(Rate.series == EUR_RATE_SERIES, Rate.rate_date < date(2000, 1, 1))).all()
    assert [r.value for r in rows] == [Decimal("0.033")]
    assert rows[0].provenance == "SOURCED" and "ECB statistics" in rows[0].source
