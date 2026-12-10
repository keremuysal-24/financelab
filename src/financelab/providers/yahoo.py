"""Yahoo Finance via yfinance: HTTP only, no validation.

Unofficial (no public API; yfinance reads the endpoints Yahoo's own site uses) and for personal use only:
never commit what it returns. It can break without notice when Yahoo changes those endpoints.
"""

from datetime import date

import yfinance as yf


def daily_closes(symbol: str) -> tuple[list[tuple[date, float]], str]:
    """The last year of daily closes, oldest first, plus their currency.

    Real traded prices: Yahoo's "Close" with auto_adjust=False is split-adjusted but not dividend-adjusted.
    """
    t = yf.Ticker(symbol)
    h = t.history(period="1y", auto_adjust=False)
    if h.empty:
        raise LookupError(f"Yahoo returned no prices for {symbol}")
    return [(ts.date(), float(c)) for ts, c in h["Close"].items()], t.fast_info.currency


def weekly_adjusted(symbol: str, years: int = 5) -> tuple[list[tuple[date, float]], str]:
    """Weekly closes adjusted for splits and dividends, oldest first, plus their currency."""
    t = yf.Ticker(symbol)
    h = t.history(period=f"{years}y", interval="1wk", auto_adjust=True)
    if h.empty:
        raise LookupError(f"Yahoo returned no weekly prices for {symbol}")
    return [(ts.date(), float(c)) for ts, c in h["Close"].items()], t.fast_info.currency


def monthly_adjusted(symbol: str, years: int = 6) -> tuple[list[tuple[date, float]], str]:
    """Monthly bars adjusted for splits and dividends (dated the 1st, close = month end), plus their currency."""
    t = yf.Ticker(symbol)
    h = t.history(period=f"{years}y", interval="1mo", auto_adjust=True)
    if h.empty:
        raise LookupError(f"Yahoo returned no monthly prices for {symbol}")
    return [(ts.date(), float(c)) for ts, c in h["Close"].items()], t.fast_info.currency
