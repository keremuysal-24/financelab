"""Yahoo Finance via yfinance: HTTP only, no validation.

Unofficial (no public API; yfinance reads the endpoints Yahoo's own site uses) and for personal use only:
never commit what it returns. It can break without notice when Yahoo changes those endpoints.
"""

from datetime import date

import yfinance as yf


def latest_close(symbol: str) -> tuple[date, float, str]:
    """(date, real closing price, currency) of the most recent trading day."""
    t = yf.Ticker(symbol)
    h = t.history(period="5d", auto_adjust=False)
    if h.empty:
        raise LookupError(f"Yahoo returned no prices for {symbol}")
    return h.index[-1].date(), float(h["Close"].iloc[-1]), t.fast_info.currency


def weekly_adjusted(symbol: str, years: int = 5) -> tuple[list[tuple[date, float]], str]:
    """Weekly closes adjusted for splits and dividends, oldest first, plus their currency."""
    t = yf.Ticker(symbol)
    h = t.history(period=f"{years}y", interval="1wk", auto_adjust=True)
    if h.empty:
        raise LookupError(f"Yahoo returned no weekly prices for {symbol}")
    return [(ts.date(), float(c)) for ts, c in h["Close"].items()], t.fast_info.currency
