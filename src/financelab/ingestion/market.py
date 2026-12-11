"""Load market data for one company: its latest real close, 6 years of adjusted weekly closes for it and
its home market index (beta uses the last 5; returns need a close from before 5 years ago), a 10-year
government yield in its currency (the risk-free rate) and Damodaran's monthly implied equity risk premium.

Prices must be in the company's reporting currency: a USD listing of a euro reporter is refused, never converted.

Usage:  python -m financelab.ingestion.market TICKER   (a stored company's ticker, e.g. AAPL or WKL.AS)
Each part succeeds or fails on its own, so a Yahoo outage doesn't stop the Treasury rate from loading.
"""

import csv
import io
import math
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

import openpyxl
from sqlalchemy import delete, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from financelab.db.models import Company, Price, Rate
from financelab.ingestion.ecb import FX_NAMES
from financelab.ingestion.edgar import normalize_ticker
from financelab.providers import boe, damodaran, ecb, treasury, yahoo
from financelab.ingestion.audit import attempt

REAL_SOURCE = "yahoo-finance (unofficial, personal use)"
ADJUSTED_SOURCE = "yahoo-finance adjusted (unofficial, personal use)"
# The market in the beta regression, by the currency the shares trade in.
# shortcut: EUR means the AEX, right for the Dutch ESEF filers loaded today; a German one would want the DAX
MARKET_INDEXES = {"USD": "^GSPC", "EUR": "^AEX"}  # S&P 500, AEX
MARKET_INDEX = MARKET_INDEXES["USD"]
CONVERTIBLE = {"EUR", *FX_NAMES}  # currencies with a stored ECB euro reference rate
RATE_SERIES = "UST10Y"
GBP_RATE_SERIES = "GILT10Y_PAR"
GBP_RATE_SOURCE = ("Source: Bank of England, 10-year nominal par yield on gilts (IADB IUDMNPY, VRP model). Contains "
                   "public sector information licensed under the Open Government Licence v3.0")
ERP_SERIES = "ERP_DAMODARAN"
ERP_SHEET = "Historical ERP"
DATE_HEADER = "Start of month"
ERP_HEADER = "ERP (T12 m with sustainable payout)"  # his headline figure (trailing 12 months, sustainable payout)
WEEKLY_YEARS = 6


@dataclass(frozen=True)
class MarketResult:
    price: str  # "ok" or "missing (<reason>)"
    adjusted: str
    rate: str
    erp: str


def to_decimal(x: float) -> Decimal | None:
    """A Yahoo float as an exact 6-place Decimal, via its text form; None for NaN or non-positive prices."""
    if not math.isfinite(x) or x <= 0:
        return None
    return Decimal(str(round(x, 6)))


def parse_treasury_10y(csv_text: str) -> list[tuple[date, Decimal]]:
    """The '10 Yr' column as fractions (4.10 -> 0.041). Blank cells are skipped, not read as 0."""
    out = []
    for row in csv.DictReader(io.StringIO(csv_text)):
        cell = (row.get("10 Yr") or "").strip()
        if cell:
            out.append((datetime.strptime(row["Date"], "%m/%d/%Y").date(), Decimal(cell) / 100))
    return out


def _price_row(symbol: str, day: date, close: Decimal, currency: str, source: str) -> dict:
    return dict(symbol=symbol, price_date=day, close=close, currency=currency, provenance="SOURCED", source=source)


def _require(currency: str, expected: str) -> None:
    if currency != expected:
        raise ValueError(f"currency is {currency}, not {expected}")


def _load_close(session: Session, ticker: str, close: Callable, expected: str) -> None:
    """A year of real daily closes: the latest is the share price, the year gives the 52-week range."""
    series, currency = close(ticker)
    if not {currency, expected} <= CONVERTIBLE:  # stored in its own currency; readers convert at the ECB rate
        _require(currency, expected)
    rows = [_price_row(ticker, day, amount, currency, REAL_SOURCE)
            for day, value in series if (amount := to_decimal(value)) is not None]
    if not rows:
        raise ValueError("Yahoo gave no usable closing prices")
    # Update, not skip: a fetch during trading hours stores today's unfinished bar, and a split rewrites the
    # past year; a later fetch corrects both.
    stmt = insert(Price).values(rows)
    session.execute(stmt.on_conflict_do_update(constraint="uq_prices_symbol_date_source",
                                               set_={"close": stmt.excluded.close, "loaded_at": func.now()}))


def _load_adjusted(session: Session, ticker: str, weekly: Callable) -> None:
    """The stock and the index of the market it trades in: a beta needs both returns in one currency."""
    stock = weekly(ticker, years=WEEKLY_YEARS)
    listing = stock[1]  # e.g. RELX reports in GBP but trades in EUR in Amsterdam: regressed on the AEX
    if listing not in MARKET_INDEXES:
        raise ValueError(f"no market index set for {listing} listings")
    index = MARKET_INDEXES[listing]
    for symbol, (series, currency) in ((ticker, stock), (index, weekly(index, years=WEEKLY_YEARS))):
        _require(currency, listing)
        rows = [_price_row(symbol, day, amount, currency, ADJUSTED_SOURCE)
                for day, value in series if (amount := to_decimal(value)) is not None]
        if not rows:
            raise ValueError(f"no usable weekly prices for {symbol}")
        # adjusted history is rewritten after every dividend or split, so replace it rather than append
        session.execute(delete(Price).where(Price.symbol == symbol, Price.source == ADJUSTED_SOURCE))
        session.execute(insert(Price).values(rows))


def _load_rate(session: Session, treasury_csv: Callable, today: date) -> None:
    for year in (today.year, today.year - 1):  # early January may have no rows yet
        rates = parse_treasury_10y(treasury_csv(year))
        if rates:
            break
    else:
        raise LookupError("the Treasury file had no 10-year yields")
    rows = [dict(series=RATE_SERIES, rate_date=d, value=v, provenance="SOURCED",
                 source=treasury.CSV_URL.format(year=year)) for d, v in rates]
    session.execute(insert(Rate).values(rows).on_conflict_do_nothing(constraint="uq_rates_series_date_source"))


def parse_erp_by_month(xlsx: bytes) -> list[tuple[date, Decimal]]:
    """(start of month, ERP as a fraction) from Damodaran's ERPbymonth.xlsx; months without the headline value are skipped."""
    wb = openpyxl.load_workbook(io.BytesIO(xlsx), read_only=True, data_only=True)
    if ERP_SHEET not in wb.sheetnames:
        raise ValueError(f"sheet {ERP_SHEET!r} not found; the file layout changed")
    rows = wb[ERP_SHEET].iter_rows(values_only=True)
    header = list(next(rows, ()))
    for name in (DATE_HEADER, ERP_HEADER):
        if name not in header:
            raise ValueError(f"column {name!r} not found; the file layout changed")
    di, ei = header.index(DATE_HEADER), header.index(ERP_HEADER)
    out = []
    for row in rows:
        day, value = row[di], row[ei]
        if isinstance(day, datetime) and isinstance(value, (int, float)) and math.isfinite(value):
            out.append((day.date(), Decimal(str(round(value, 6)))))  # via text, so 0.0441 stays 0.0441
    wb.close()
    if any(not 0 < v < Decimal("0.25") for _, v in out):
        raise ValueError("ERP values outside 0-25%: expected fractions (0.0441), the file may now use percent points")
    return out


def _load_erp(session: Session, erp_xlsx: Callable) -> None:
    rates = parse_erp_by_month(erp_xlsx())
    if not rates:
        raise LookupError("the Damodaran file had no ERP values")
    rows = [dict(series=ERP_SERIES, rate_date=d, value=v, provenance="SOURCED", source=damodaran.ERP_URL)
            for d, v in rates]
    session.execute(insert(Rate).values(rows).on_conflict_do_nothing(constraint="uq_rates_series_date_source"))


def parse_boe_csv(csv_text: str, code: str) -> list[tuple[date, Decimal]]:
    """(day, yield as a fraction) from an IADB CSV; blank days are skipped, an implausible yield stops the load."""
    rows = list(csv.reader(io.StringIO(csv_text)))
    if not rows or [c.strip() for c in rows[0]] != ["DATE", code]:
        raise ValueError(f"expected the header DATE,{code}; the Bank of England file layout changed")
    out = []
    for day, value in (r for r in rows[1:] if len(r) == 2 and r[1].strip()):
        rate = Decimal(value.strip()) / 100
        if not Decimal("-0.05") < rate < Decimal("0.25"):
            raise ValueError(f"{code} {value} on {day} is implausible; check the Bank of England file")
        out.append((datetime.strptime(day.strip(), "%d %b %Y").date(), rate))
    return out


def _load_gbp_rate(session: Session, boe_csv: Callable, today: date) -> None:
    rates = parse_boe_csv(boe_csv(boe.GILT_10Y_PAR, date(today.year - 1, 1, 1)), boe.GILT_10Y_PAR)
    if not rates:
        raise LookupError("the Bank of England file had no 10-year gilt yields")
    rows = [dict(series=GBP_RATE_SERIES, rate_date=d, value=v, provenance="SOURCED", source=GBP_RATE_SOURCE)
            for d, v in rates]
    session.execute(insert(Rate).values(rows).on_conflict_do_nothing(constraint="uq_rates_series_date_source"))


def _load_eur_rate(session: Session, ecb_csv: Callable, today: date) -> None:
    from financelab.ingestion import ecb as ecb_ingestion  # here, not at the top: ecb.py imports this module
    ecb_ingestion.ingest_curve(session, fetch=ecb_csv, today=today)  # the 10-year point is the euro risk-free rate


def ingest_market(session: Session, ticker: str, *, currency: str = "USD", close: Callable = yahoo.daily_closes,
                  weekly: Callable = yahoo.weekly_adjusted, treasury_csv: Callable = treasury.daily_csv,
                  ecb_csv: Callable = ecb.series_csv, erp_xlsx: Callable = damodaran.erp_xlsx,
                  boe_csv: Callable = boe.series_csv, today: date) -> MarketResult:
    """`ticker` as stored for the company (Yahoo's symbol), `currency` its reporting currency."""
    # the risk-free rate in the cash flows' own currency
    rate_name, rate = {
        "EUR": ("ECB euro AAA yield curve", lambda: _load_eur_rate(session, ecb_csv, today)),
        "GBP": ("Bank of England 10-year gilt yield", lambda: _load_gbp_rate(session, boe_csv, today)),
    }.get(currency, ("US Treasury 10-year yield", lambda: _load_rate(session, treasury_csv, today)))
    return MarketResult(
        price=attempt(session, f"Yahoo daily closes {ticker}", lambda: _load_close(session, ticker, close, currency)),
        adjusted=attempt(session, f"Yahoo weekly adjusted closes {ticker}",
                         lambda: _load_adjusted(session, ticker, weekly)),
        rate=attempt(session, rate_name, rate),
        erp=attempt(session, "Damodaran equity risk premium", lambda: _load_erp(session, erp_xlsx)),
    )


def main(argv: list[str]) -> int:
    from financelab.db.session import get_sessionmaker

    if len(argv) != 1:
        print(__doc__)
        return 2
    with get_sessionmaker().begin() as session:
        typed = argv[0].strip().upper()
        company = session.query(Company).filter(Company.ticker.in_({typed, normalize_ticker(typed)})).first()
        if company is None:
            print(f"{typed} isn't stored; load its filings first (ingestion.edgar or ingestion.esef)")
            return 1
        r = ingest_market(session, company.ticker, currency=company.currency, today=date.today())
    print(f"price: {r.price}\nadjusted weekly prices: {r.adjusted}\nrisk-free rate: {r.rate}\n"
          f"equity risk premium: {r.erp}")
    return 0 if r.price == r.adjusted == r.rate == r.erp == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
