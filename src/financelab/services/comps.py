"""Trading comps: load the target's and each peer's latest 10-K and price, then call core.comps. No formulas here.

Figures are the last full fiscal year (not last-twelve-months), and the price is the latest stored close.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from financelab.core.company import USD, history, net_debt
from financelab.core.comps import (
    ImpliedRange, PeerStats, apply_multiples, claims, ebitda, implied_per_share, market_cap, multiple, peer_stats,
)
from financelab.core.values import Money, Provenance, Tagged
from financelab.db.models import Company
from financelab.ingestion.edgar import normalize_ticker
from financelab.services.company_valuation import _assumed_none, _facts, _price, _yours

# multiple name -> (numerator, denominator), both keys of CompsRow.values
MULTIPLES = {
    "ev_ebitda": ("enterprise_value", "ebitda"),
    "ev_ebit": ("enterprise_value", "ebit"),
    "pe": ("market_cap", "net_income"),
}


@dataclass(frozen=True)
class CompsRow:
    ticker: str
    name: str
    period_end: date  # fiscal year-end the figures come from
    price: Tagged[Money]
    shares: Tagged[Decimal]  # weighted-average diluted shares of that fiscal year
    claims: Tagged[Money]  # net debt + minorities - associates
    values: dict[str, Tagged[Money]]  # market_cap, enterprise_value, ebitda, ebit, net_income
    multiples: dict[str, Tagged[Decimal]]  # keys of MULTIPLES


@dataclass(frozen=True)
class CompsResult:
    as_of: date
    target: CompsRow
    peers: list[CompsRow]
    stats: dict[str, Tagged[PeerStats]]  # per multiple, over the peers only (never the target)
    implied_per_share: dict[str, Tagged[ImpliedRange]]  # target value per share at peer Q1 / median / Q3


def _gap(*tagged: Tagged) -> str | None:
    """The first missing input's reason, or None when all are present."""
    return next((t.missing_reason for t in tagged if t.value is None), None)


def _missing(reason: str) -> Tagged:
    return Tagged(None, Provenance.CALCULATED, missing_reason=reason)


def _money(t: Tagged[Decimal]) -> Tagged[Money]:
    if t.value is None:
        return t
    return Tagged(Money(t.value, USD), t.provenance, t.source)


def _or_assumed_none(t: Tagged[Decimal], what: str) -> Tagged[Money]:
    return _money(t) if t.value is not None else _assumed_none(what)


def _row(session: Session, ticker: str, today: date, typed_net_debt: Decimal | None = None) -> CompsRow:
    ticker = normalize_ticker(ticker)
    company = session.scalar(select(Company).where(Company.ticker == ticker))
    if company is None:
        raise LookupError(f"no data for {ticker}; fetch it first")
    hist = history(_facts(session, company.company_id))
    if not hist:
        raise LookupError(f"no annual 10-K figures stored for {ticker}; fetch it again")
    last = hist[-1]

    price, shares = _price(session, ticker, today, None), last["diluted_shares"]
    nd = net_debt(last) if typed_net_debt is None else _yours(Money(typed_net_debt, USD))
    minority = _or_assumed_none(last["minority_interest"], "minority interest")
    associates = _or_assumed_none(last["associates"], "equity-method investments")
    ebit, d_and_a = _money(last["ebit"]), _money(last["d_and_a"])

    c = _missing(r) if (r := _gap(nd)) else Tagged(claims(nd.value, minority.value, associates.value),
                                                   Provenance.CALCULATED, source=f"net debt ({nd.source}) + minorities - associates")
    mcap = _missing(r) if (r := _gap(price, shares)) else market_cap(price.value, shares.value)
    values = {
        "market_cap": mcap,
        "enterprise_value": _missing(r) if (r := _gap(mcap, c)) else Tagged(
            mcap.value + c.value, Provenance.CALCULATED, source="market cap + net debt + minorities - associates"),
        "ebitda": _missing(r) if (r := _gap(ebit, d_and_a)) else Tagged(
            ebitda(ebit.value, d_and_a.value), Provenance.CALCULATED, source="EBIT + D&A"),
        "ebit": ebit,
        "net_income": _money(last["net_income"]),
    }
    multiples = {
        name: _missing(f"{num if values[num].value is None else den}: {r}")
        if (r := _gap(values[num], values[den])) else multiple(values[num].value, values[den].value)
        for name, (num, den) in MULTIPLES.items()
    }
    return CompsRow(ticker, company.name, last.period_end, price, shares, c, values, multiples)


def compute_comps(session: Session, target: str, peers: list[str], today: date,
                  net_debt: dict[str, Decimal] | None = None) -> CompsResult:
    """Value `target` at its peers' multiples. Raises LookupError if any company hasn't been fetched.

    net_debt: ticker -> net debt in USD, typed by the user where the 10-K's can't be read (replaces it).
    """
    typed = {normalize_ticker(k): v for k, v in (net_debt or {}).items()}
    t = _row(session, target, today, typed.get(normalize_ticker(target)))
    rows = [_row(session, p, today, typed.get(p)) for p in dict.fromkeys(map(normalize_ticker, peers)) if p != t.ticker]
    stats = {k: peer_stats({r.ticker: r.multiples[k] for r in rows}) for k in MULTIPLES}

    implied = {}
    for k, (num, den) in MULTIPLES.items():
        # EV multiples imply EV, so the claims come off; P/E implies equity directly
        c = t.claims if num == "enterprise_value" else Tagged(Money(Decimal(0), USD), Provenance.CALCULATED)
        s, metric = stats[k], t.values[den]
        if r := _gap(s, metric, t.shares, c):
            implied[k] = _missing(r)
            continue
        value = apply_multiples(s.value, metric.value)
        implied[k] = value if value.value is None else implied_per_share(value.value, c.value, t.shares.value)
    return CompsResult(today, t, rows, stats, implied)
