"""Football field: every valuation range for one company side by side, against the share price. No formulas here.

Each bar comes from a method already built (DCF sensitivity, trading comps, the past year's prices);
a bar that can't be drawn keeps its reason instead of disappearing.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from financelab.core.returns import fifty_two_week_range
from financelab.core.values import Money, Provenance, Tagged
from financelab.db.models import Price
from financelab.ingestion.market import REAL_SOURCE
from financelab.services.company_valuation import Overrides, value_company
from financelab.services.comps import compute_comps

COMPS_LABELS = {"ev_ebitda": "EV/EBITDA", "ev_ebit": "EV/EBIT", "pe": "P/E"}


@dataclass(frozen=True)
class Band:
    low: Money
    mid: Money | None  # the central estimate (DCF base case, peer median); none for the trading range
    high: Money


@dataclass(frozen=True)
class Bar:
    label: str
    basis: str  # how the range is built, shown under the chart
    band: Tagged[Band]


@dataclass(frozen=True)
class FootballField:
    ticker: str
    name: str
    as_of: date
    price: Tagged[Money]
    currency: str  # the company's reporting currency, which every value per share is in
    bars: list[Bar]


def _missing(reason: str) -> Tagged:
    return Tagged(None, Provenance.CALCULATED, missing_reason=reason)


def football_field(session: Session, ticker: str, overrides: Overrides, peers: list[str],
                   peer_net_debt: dict[str, Decimal], today: date) -> FootballField:
    """Raises LookupError if the company (or a peer) hasn't been fetched."""
    v = value_company(session, ticker, overrides, today)
    r = v.value_range
    if r is None or r.value is None:
        dcf = _missing(v.dcf.missing_reason or (r.missing_reason if r else "no DCF value"))
    else:
        dcf = Tagged(Band(r.value.low, v.dcf.value.value_per_share, r.value.high), Provenance.CALCULATED)
    bars = [Bar("DCF", "value per share at WACC ±1 point and terminal growth ±0.5 point; mid = your base case", dcf)]

    if peers:
        c = compute_comps(session, v.ticker, peers, today, peer_net_debt)
        for key, label in COMPS_LABELS.items():
            i = c.implied_per_share[key]
            band = _missing(i.missing_reason) if i.value is None else Tagged(
                Band(i.value.low, i.value.mid, i.value.high), Provenance.CALCULATED)
            bars.append(Bar(f"{label} comps", f"peers' Q1 to Q3 {label} applied to {v.ticker}; mid = peer median",
                            band))

    closes = dict(session.execute(select(Price.price_date, Price.close).where(
        Price.symbol == v.ticker, Price.source == REAL_SOURCE)).all())
    w = fifty_two_week_range(closes, today, v.currency)
    band = _missing(w.missing_reason) if w.value is None else Tagged(Band(w.value.low, None, w.value.high),
                                                                       Provenance.CALCULATED)
    bars.append(Bar("52-week trading range", "lowest to highest daily close over the past year", band))
    return FootballField(v.ticker, v.name, today, v.price, v.currency, bars)
