"""All figures here are illustrative, not real market data. Dates are in 1999 so they never meet real fetched rows."""

import io
from datetime import date, datetime
from decimal import Decimal

import openpyxl

import pytest
from sqlalchemy import select

from financelab.db.models import Price, Rate
from financelab.ingestion.market import (
    ADJUSTED_SOURCE, ERP_HEADER, ERP_SERIES, REAL_SOURCE, ingest_market, parse_erp_by_month, parse_treasury_10y,
    to_decimal,
)
from financelab.providers import damodaran
from tests.conftest import needs_db

CSV = ('Date,"1 Mo","3 Mo","10 Yr","30 Yr"\n'
       "11/26/1999,4.27,4.35,4.10,5.33\n"
       "11/25/1999,4.27,4.34,,5.24\n")  # a blank 10 Yr cell is skipped, never read as 0
TODAY = date(1999, 11, 27)


def erp_workbook(header=ERP_HEADER) -> bytes:
    """A tiny stand-in for Damodaran's ERPbymonth.xlsx: same sheet and headers, illustrative values."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Historical ERP"
    ws.append(["Start of month", "S&P 500", "ERP (T12m)", header])
    ws.append([datetime(1999, 9, 1), 1300, 0.04, None])  # early rows have no headline value: skipped, not 0
    ws.append([datetime(1999, 10, 1), 1310, 0.041, 0.042])
    ws.append([datetime(1999, 11, 1), 1320, 0.042, 0.0441])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def fakes(close=None, weekly=None, erp_xlsx=None):
    return dict(
        erp_xlsx=erp_xlsx or erp_workbook,
        close=close or (lambda s: ([(date(1999, 11, 26), 101.23456789)], "USD")),
        weekly=weekly or (lambda s, years=5: ([(date(1999, 11, 19), 100.0), (date(1999, 11, 26), 101.0)], "USD")),
        treasury_csv=lambda year: CSV,
        boe_csv=lambda code, start: BOE_CSV,  # never the network, also for GBP companies
        today=TODAY,
    )


BOE_CSV = "DATE,IUDMNPY\n25 Nov 1999,\n26 Nov 1999,5.0920\n"  # illustrative; the blank day is skipped


def test_parse_boe_gilt_yield():
    from financelab.ingestion.market import parse_boe_csv
    assert parse_boe_csv(BOE_CSV, "IUDMNPY") == [(date(1999, 11, 26), Decimal("0.05092"))]  # percent -> fraction
    with pytest.raises(ValueError, match="implausible"):
        parse_boe_csv(BOE_CSV.replace("5.0920", "509.20"), "IUDMNPY")
    with pytest.raises(ValueError, match="layout changed"):
        parse_boe_csv(BOE_CSV.replace("IUDMNPY", "IUMALNPY"), "IUDMNPY")


@needs_db
def test_gbp_company_loads_the_gilt_yield_not_the_treasury(session):
    from financelab.ingestion.market import GBP_RATE_SERIES
    r = ingest_market(session, "EXG.AS", currency="GBP", **(fakes() | dict(treasury_csv=boom)))
    assert r.rate == "ok"
    row = session.execute(select(Rate).where(Rate.series == GBP_RATE_SERIES)).scalar_one()
    assert (row.rate_date, row.value, row.provenance) == (date(1999, 11, 26), Decimal("0.05092"), "SOURCED")
    assert "Open Government Licence v3.0" in row.source


def test_parse_treasury_10y():
    assert parse_treasury_10y(CSV) == [(date(1999, 11, 26), Decimal("0.041"))]


def test_float_to_decimal():
    assert to_decimal(101.23456789) == Decimal("101.234568")
    assert to_decimal(float("nan")) is None
    assert to_decimal(0.0) is None  # a price must be positive


def boom(*args, **kwargs):
    raise ConnectionError("yahoo is down")


@needs_db
def test_yahoo_failure_reported(session):
    r = ingest_market(session, "EXA", **fakes(close=boom))
    assert r.price.startswith("missing (") and "yahoo is down" in r.price
    assert (r.adjusted, r.rate) == ("ok", "ok")


@needs_db
def test_close_in_a_currency_without_an_ecb_rate_is_missing(session):
    r = ingest_market(session, "EXA", **fakes(close=lambda s: ([(date(1999, 11, 26), 10.0)], "CHF")))
    assert r.price == "missing (currency is CHF, not USD)"


def adjusted_rows(session, symbol):
    return session.execute(select(Price.price_date, Price.close).where(
        Price.symbol == symbol, Price.source == ADJUSTED_SOURCE).order_by(Price.price_date)).all()


@needs_db
def test_adjusted_replaced_not_appended(session):
    ingest_market(session, "EXA", **fakes())
    second = lambda s, years=5: ([(date(1999, 11, 26), 99.5), (date(1999, 12, 3), float("nan"))], "USD")
    ingest_market(session, "EXA", **fakes(weekly=second))
    assert adjusted_rows(session, "EXA") == [(date(1999, 11, 26), Decimal("99.5"))]  # NaN row dropped
    assert adjusted_rows(session, "^GSPC") == [(date(1999, 11, 26), Decimal("99.5"))]


@needs_db
def test_real_close_and_rate_idempotent(session):
    ingest_market(session, "EXA", **fakes())
    ingest_market(session, "EXA", **fakes())
    closes = session.scalars(select(Price.close).where(Price.symbol == "EXA", Price.source == REAL_SOURCE)).all()
    assert closes == [Decimal("101.234568")]
    rates = session.scalars(select(Rate.value).where(Rate.series == "UST10Y", Rate.rate_date < date(2000, 1, 1))).all()
    assert rates == [Decimal("0.041")]


@needs_db
def test_later_close_same_day_replaces_intraday(session):
    """Fetching while the market is open stores a not-yet-final price; a later fetch must correct it."""
    ingest_market(session, "EXA", **fakes(close=lambda s: ([(date(1999, 11, 26), 100.0)], "USD")))  # midday
    ingest_market(session, "EXA", **fakes(close=lambda s: ([(date(1999, 11, 26), 102.5)], "USD")))  # after close
    closes = session.scalars(select(Price.close).where(Price.symbol == "EXA", Price.source == REAL_SOURCE)).all()
    assert closes == [Decimal("102.5")]


@needs_db
def test_year_of_closes_stored(session):
    year = lambda s: ([(date(1999, 11, 24), 99.0), (date(1999, 11, 25), float("nan")), (date(1999, 11, 26), 101.0)], "USD")
    ingest_market(session, "EXA", **fakes(close=year))
    rows = session.execute(select(Price.price_date, Price.close).where(
        Price.symbol == "EXA", Price.source == REAL_SOURCE).order_by(Price.price_date)).all()
    assert rows == [(date(1999, 11, 24), Decimal("99")), (date(1999, 11, 26), Decimal("101"))]  # NaN day dropped


def test_parse_erp_by_month():
    assert parse_erp_by_month(erp_workbook()) == [(date(1999, 10, 1), Decimal("0.042")),
                                                  (date(1999, 11, 1), Decimal("0.0441"))]


@needs_db
def test_erp_missing_header_reported(session):
    r = ingest_market(session, "EXA", **fakes(erp_xlsx=lambda: erp_workbook(header="something else")))
    assert r.erp.startswith("missing (") and ERP_HEADER in r.erp
    assert (r.rate, r.adjusted) == ("ok", "ok")  # other parts still load


@needs_db
def test_erp_rows_stored_once(session):
    ingest_market(session, "EXA", **fakes())
    ingest_market(session, "EXA", **fakes())
    rows = session.execute(select(Rate.rate_date, Rate.value, Rate.provenance, Rate.source).where(
        Rate.series == ERP_SERIES, Rate.rate_date < date(2000, 1, 1)).order_by(Rate.rate_date)).all()
    assert rows == [(date(1999, 10, 1), Decimal("0.042"), "SOURCED", damodaran.ERP_URL),
                    (date(1999, 11, 1), Decimal("0.0441"), "SOURCED", damodaran.ERP_URL)]


@needs_db
def test_weekly_fetched_six_years(session):
    asked = []

    def weekly(symbol, years=5):
        asked.append(years)
        return [(date(1999, 11, 19), 100.0), (date(1999, 11, 26), 101.0)], "USD"

    ingest_market(session, "EXA", **fakes(weekly=weekly))
    assert asked == [6, 6]  # the stock and the S&P 500


def test_erp_in_percent_points_refused():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Historical ERP"
    ws.append(["Start of month", ERP_HEADER])
    ws.append([datetime(1999, 11, 1), 4.41])  # percent points, not a fraction
    buf = io.BytesIO()
    wb.save(buf)
    with pytest.raises(ValueError, match="fraction"):
        parse_erp_by_month(buf.getvalue())


@needs_db
def test_eur_company_loads_the_aex_and_keeps_a_usd_listing_in_usd(session):
    asked = []

    def weekly_eur(symbol, years=5):
        asked.append(symbol)
        return [(date(1999, 11, 19), 100.0), (date(1999, 11, 26), 101.0)], "EUR"

    r = ingest_market(session, "EXB.AS", currency="EUR", ecb_csv=boom,
                      **fakes(close=lambda s: ([(date(1999, 11, 26), 10.0)], "USD"), weekly=weekly_eur))
    assert asked == ["EXB.AS", "^AEX"]  # the home index, not the S&P 500
    assert r.adjusted == "ok"
    assert r.price == "ok"  # a US listing of a euro reporter: stored in USD, converted only when read
    assert session.execute(select(Price.currency).where(Price.symbol == "EXB.AS", Price.source == REAL_SOURCE)).scalar() == "USD"
    assert r.rate.startswith("missing (") and "yahoo is down" in r.rate  # the ECB fake failed, not the Treasury


@needs_db
def test_gbp_reporter_traded_in_eur_loads_the_aex(session):
    """RELX-like: GBP accounts, EUR listing. The index follows the listing currency."""
    asked = []

    def weekly_eur(symbol, years=5):
        asked.append(symbol)
        return [(date(1999, 11, 19), 100.0), (date(1999, 11, 26), 101.0)], "EUR"

    r = ingest_market(session, "EXG.AS", currency="GBP", ecb_csv=boom,
                      **fakes(close=lambda s: ([(date(1999, 11, 26), 10.0)], "EUR"), weekly=weekly_eur))
    assert (asked, r.adjusted, r.price) == (["EXG.AS", "^AEX"], "ok", "ok")


@needs_db
def test_listing_without_an_index_is_missing(session):
    r = ingest_market(session, "EXH.L", currency="GBP", ecb_csv=boom,
                      **fakes(weekly=lambda s, years=5: ([(date(1999, 11, 26), 10.0)], "GBp")))
    assert r.adjusted == "missing (no market index set for GBp listings)"
