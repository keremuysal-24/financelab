"""Load market data for one company: its latest real close, 5 years of adjusted weekly closes for it and
the S&P 500 (for beta), and the 10-year Treasury yield (the risk-free rate).

Usage:  python -m financelab.ingestion.market TICKER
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

from sqlalchemy import delete, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from financelab.db.models import Price, Rate
from financelab.ingestion.edgar import normalize_ticker
from financelab.providers import treasury, yahoo

REAL_SOURCE = "yahoo-finance (unofficial, personal use)"
ADJUSTED_SOURCE = "yahoo-finance adjusted (unofficial, personal use)"
MARKET_INDEX = "^GSPC"  # S&P 500, the market in the beta regression
RATE_SERIES = "UST10Y"


@dataclass(frozen=True)
class MarketResult:
    price: str  # "ok" or "missing (<reason>)"
    adjusted: str
    rate: str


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


def _require_usd(currency: str) -> None:
    if currency != "USD":
        raise ValueError(f"currency is {currency}, not USD")


def _load_close(session: Session, ticker: str, close: Callable) -> None:
    day, value, currency = close(ticker)
    _require_usd(currency)
    amount = to_decimal(value)
    if amount is None:
        raise ValueError(f"Yahoo gave an unusable close ({value})")
    # Update, not skip: a fetch during trading hours stores today's unfinished bar; a later fetch corrects it.
    stmt = insert(Price).values(_price_row(ticker, day, amount, currency, REAL_SOURCE))
    session.execute(stmt.on_conflict_do_update(constraint="uq_prices_symbol_date_source",
                                               set_={"close": stmt.excluded.close, "loaded_at": func.now()}))


def _load_adjusted(session: Session, ticker: str, weekly: Callable) -> None:
    for symbol in (ticker, MARKET_INDEX):
        series, currency = weekly(symbol)
        _require_usd(currency)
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


def _attempt(session: Session, load: Callable[[], None]) -> str:
    try:
        with session.begin_nested():  # a failed part rolls back alone
            load()
        return "ok"
    except Exception as e:  # any provider failure becomes a reason the user sees, never a crash
        return f"missing ({e})"


def ingest_market(session: Session, ticker: str, *, close: Callable = yahoo.latest_close,
                  weekly: Callable = yahoo.weekly_adjusted, treasury_csv: Callable = treasury.daily_csv,
                  today: date) -> MarketResult:
    ticker = normalize_ticker(ticker)  # Yahoo also writes class shares as BRK-B
    return MarketResult(
        price=_attempt(session, lambda: _load_close(session, ticker, close)),
        adjusted=_attempt(session, lambda: _load_adjusted(session, ticker, weekly)),
        rate=_attempt(session, lambda: _load_rate(session, treasury_csv, today)),
    )


def main(argv: list[str]) -> int:
    from financelab.db.session import get_sessionmaker

    if len(argv) != 1:
        print(__doc__)
        return 2
    with get_sessionmaker().begin() as session:
        r = ingest_market(session, argv[0], today=date.today())
    print(f"price: {r.price}\nadjusted weekly prices: {r.adjusted}\nrisk-free rate: {r.rate}")
    return 0 if r.price == r.adjusted == r.rate == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
