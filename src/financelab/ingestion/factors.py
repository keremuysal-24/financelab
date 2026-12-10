"""Load what the factor regression needs: Fama-French monthly factors, ECB EUR/USD and monthly prices.

Everything is stored under the first day of its month, so the three line up.
"""

import csv
import io
from collections.abc import Callable
from datetime import date
from decimal import Decimal

from sqlalchemy import delete, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from financelab.db.models import Price, Rate
from financelab.ingestion.ecb import _rows
from financelab.ingestion.market import _price_row, to_decimal
from financelab.providers import ecb, french

MONTHLY_SOURCE = "yahoo-finance adjusted monthly (unofficial, personal use)"
FX_SERIES = "EURUSD"
FX_SOURCE = f"Source: ECB statistics, euro reference rate, US dollars per euro ({ecb.EURUSD_KEY}), last of each month"
FACTORS = ("MKTRF", "SMB", "HML", "RF")
_HEADER = ["", "Mkt-RF", "SMB", "HML", "RF"]
_MISSING = {Decimal("-99.99"), Decimal("-999")}
_PREFIX = {"US": "FF_US_", "Europe": "FF_EU_"}
HISTORY_YEARS = 6


def factor_series(region: str, factor: str) -> str:
    return _PREFIX[region] + factor


def factor_source(region: str) -> str:
    return f"Source: Kenneth R. French data library, {french.BASE_URL}{french.FILES[region]}"


def parse_french_csv(text: str) -> list[tuple[date, dict[str, Decimal]]]:
    """(month, factor -> fraction) from the monthly table. Months with a missing-value code are dropped."""
    lines = iter(csv.reader(io.StringIO(text)))
    for row in lines:
        if [c.strip() for c in row] == _HEADER:
            break
    else:
        raise ValueError("factor columns not found; the French file layout changed")
    out = []
    for row in lines:
        cells = [c.strip() for c in row]
        if not cells or len(cells[0]) != 6:  # a blank line ends the monthly table; the annual one follows
            break
        values = [Decimal(c) for c in cells[1:]]
        if not _MISSING.intersection(values):
            month = date(int(cells[0][:4]), int(cells[0][4:]), 1)
            out.append((month, {name: v / 100 for name, v in zip(FACTORS, values, strict=True)}))  # percent -> fraction
    if not out:
        raise ValueError("the French file had no monthly rows")
    return out


def parse_fx_csv(csv_text: str) -> dict[date, Decimal]:
    """Month -> the last published rate in that month."""
    out = {}
    for r in sorted(_rows(csv_text, ("TIME_PERIOD", "OBS_VALUE")), key=lambda r: r["TIME_PERIOD"]):
        out[date.fromisoformat(r["TIME_PERIOD"]).replace(day=1)] = Decimal(r["OBS_VALUE"].strip())
    return out


def _upsert_rates(session: Session, rows: list[dict]) -> None:
    stmt = insert(Rate).values(rows)  # French revises history and the current month's FX moves: update, don't skip
    session.execute(stmt.on_conflict_do_update(constraint="uq_rates_series_date_source",
                                               set_={"value": stmt.excluded.value, "loaded_at": func.now()}))


def load_factors(session: Session, region: str, fetch: Callable = french.factors_csv) -> None:
    source = factor_source(region)
    _upsert_rates(session, [
        dict(series=factor_series(region, name), rate_date=month, value=v, provenance="SOURCED", source=source)
        for month, values in parse_french_csv(fetch(region)) for name, v in values.items()])


def load_fx(session: Session, today: date, fetch: Callable = ecb.series_csv) -> None:
    rates = parse_fx_csv(fetch(ecb.EURUSD_KEY, f"{today.year - HISTORY_YEARS}-01-01"))
    if not rates:
        raise LookupError("the ECB returned no EUR/USD rates")
    _upsert_rates(session, [dict(series=FX_SERIES, rate_date=m, value=v, provenance="SOURCED", source=FX_SOURCE)
                            for m, v in rates.items()])


def load_monthly(session: Session, symbol: str, fetch: Callable) -> None:
    series, currency = fetch(symbol, years=HISTORY_YEARS)
    if currency not in ("USD", "EUR"):
        raise ValueError(f"{symbol} trades in {currency}; only USD and EUR are supported")
    by_month = {day.replace(day=1): amount for day, value in series if (amount := to_decimal(value)) is not None}
    if not by_month:
        raise ValueError(f"no usable monthly prices for {symbol}")
    # adjusted history is rewritten after every dividend or split, so replace it
    session.execute(delete(Price).where(Price.symbol == symbol, Price.source == MONTHLY_SOURCE))
    session.execute(insert(Price).values(
        [_price_row(symbol, m, v, currency, MONTHLY_SOURCE) for m, v in by_month.items()]))
