"""All numbers here are illustrative, not Fama-French or ECB data."""

from datetime import date
from decimal import Decimal as D

import pytest

from financelab.ingestion.factors import parse_french_csv, parse_fx_csv

FRENCH = """Illustrative file

,Mkt-RF,SMB,HML,RF
202601    ,4.00    ,0.50   ,-1.00    ,0.30
202602  ,-99.99    ,0.10   ,0.20    ,0.30
202603  ,1.00    ,0.10   ,0.20    ,0.30

 Annual Factors: January-December
,Mkt-RF,SMB,HML,RF
  2025,  29.44,  -3.05,  -3.36,   3.12
"""


def test_french_percent_becomes_fraction_and_annual_table_is_ignored():
    rows = parse_french_csv(FRENCH)
    assert rows[0] == (date(2026, 1, 1), {"MKTRF": D("0.04"), "SMB": D("0.005"), "HML": D("-0.01"), "RF": D("0.003")})
    assert [m.month for m, _ in rows] == [1, 3]  # February has a missing-value code: the month is dropped


def test_french_layout_change_is_refused():
    with pytest.raises(ValueError):
        parse_french_csv("Date,Market\n202601,1.0\n")


def test_fx_keeps_the_last_rate_of_each_month():
    csv_text = "TIME_PERIOD,OBS_VALUE\n2026-01-29,1.10\n2026-01-30,1.20\n2026-02-02,\n2026-02-03,1.30\n"
    assert parse_fx_csv(csv_text) == {date(2026, 1, 1): D("1.20"), date(2026, 2, 1): D("1.30")}
