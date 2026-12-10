"""All prices, rates and factors here are illustrative, built so the answer is known."""

from datetime import date
from decimal import Decimal as D

import pytest

from financelab.services.factors import factor_regression
from tests.conftest import needs_db

pytestmark = needs_db
TODAY = date(2026, 12, 10)
MONTHS = [date(2022 + i // 12, i % 12 + 1, 1) for i in range(49)]  # Jan 2022 to Jan 2026: 48 returns
# factors in percent, repeating with different cycle lengths so they are not collinear
MKT = [[2, -1, 3, -2, 1][i % 5] for i in range(49)]
SMB = [[1, -1, 0][i % 3] for i in range(49)]
HML = [[1, 0, -1, 0, 2, -2, 0][i % 7] for i in range(49)]
FRENCH = ",Mkt-RF,SMB,HML,RF\n" + "".join(
    f"{m:%Y%m},{a},{b},{c},0.10\n" for m, a, b, c in zip(MONTHS, MKT, SMB, HML))


def prices(currency, months=49):
    # excess return = 0.5% + 1.5 x market + 0.5 x size - 1.0 x value, plus the 0.1% risk-free rate
    closes = [100.0]
    for a, b, c in zip(MKT[1:months], SMB[1:months], HML[1:months]):
        closes.append(closes[-1] * (1 + (0.1 + 0.5 + 1.5 * a + 0.5 * b - c) / 100))
    return lambda symbol, years: (list(zip(MONTHS, closes)), currency)


def flat_fx(key, start):
    return "TIME_PERIOD,OBS_VALUE\n" + "".join(f"{m},1.10\n" for m in MONTHS)


def run(session, currency="USD", months=49, **kw):
    kw = {"prices": prices(currency, months), "factors": lambda region: FRENCH, "fx": flat_fx} | kw
    return factor_regression(session, "zzfac", TODAY, **kw)


@pytest.mark.parametrize("currency, region", [("USD", "US"), ("EUR", "Europe")])
def test_recovers_the_loadings_the_prices_were_built_with(session, currency, region):
    r = run(session, currency)
    assert (r.symbol, r.region, r.regression.value.observations, r.warnings) == ("ZZFAC", region, 48, [])
    assert [round(c, 3) for c in r.regression.value.coefficients] == [D("0.005"), D("1.5"), D("0.5"), D("-1")]


def test_too_few_months_is_missing(session):
    r = run(session, months=20)
    assert r.regression.value is None and "36" in r.regression.missing_reason


def test_other_currency_is_refused(session):
    with pytest.raises(LookupError, match="GBp"):
        run(session, "GBp")


def test_failed_download_uses_stored_data_and_says_so(session):
    run(session)

    def down(*a, **kw):
        raise OSError("offline")

    r = run(session, prices=down, factors=down)
    assert r.regression.value.observations == 48
    assert len(r.warnings) == 2 and "offline" in r.warnings[0]
