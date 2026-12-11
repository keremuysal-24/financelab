from datetime import date
from decimal import Decimal

import pytest

from financelab.ingestion.bundesbank import parse_csv

# Illustrative rows in the Bundesbank's CSV layout (key row, title row, metadata rows, then days), not real data.
CSV = ('"",BBSSY.D.REN.EUR.A630.X.A,BBSSY.D.REN.EUR.A630.X.A_FLAGS\n"","X / Yield",\nDecimals,4,\nunit,Prozent,\n'
       '2999-01-01,.,No value available\n2999-01-02,1.2500,\n')


def test_parse_skips_metadata_and_missing_days():
    assert parse_csv(CSV) == [(date(2999, 1, 2), Decimal("0.0125"))]  # '.' is skipped, never read as 0


def test_parse_rejects_a_changed_unit():
    with pytest.raises(ValueError, match="out of range"):
        parse_csv(CSV.replace("1.2500", "125.00"))
