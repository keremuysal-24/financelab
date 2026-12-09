"""Trading comps: load the target's and each peer's latest annual report and price, then call core.comps. No formulas here.

Figures are the last full fiscal year (not last-twelve-months), and the price is the latest stored close.
Each company's amounts stay in its own reporting currency; multiples are ratios, so peers can differ.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from financelab.core.company import YearFigures, net_debt
from financelab.core.comps import (
    ImpliedRange, PeerStats, apply_multiples, claims, ebitda, implied_per_share, market_cap, multiple, peer_stats,
)
from financelab.core.values import Money, Provenance, Tagged
from financelab.ingestion.edgar import normalize_ticker
from financelab.services.company_valuation import (
    _assumed_none, _price, _report, _yours, company_history, find_company,
)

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
    currency: str  # this company's reporting currency, which its amounts are in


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


def _money(t: Tagged[Decimal], currency: str) -> Tagged[Money]:
    if t.value is None:
        return t
    return Tagged(Money(t.value, currency), t.provenance, t.source)


def _row(session: Session, ticker: str, today: date, typed: dict[str, Decimal]) -> CompsRow:
    company = find_company(session, ticker)
    if company is None:
        raise LookupError(f"no data for {ticker.strip().upper()}; fetch it first")
    ticker, cur, report = company.ticker, company.currency, _report(company)
    hist = company_history(session, company)
    if not hist:
        raise LookupError(f"no annual {report} figures stored for {ticker}; fetch it again")
    last: YearFigures = hist[-1]
    or_none = lambda item, what: (_money(last[item], cur) if last[item].value is not None
                                  else _assumed_none(what, last, report))

    price, shares = _price(session, ticker, today, None, cur), last["diluted_shares"]
    nd = net_debt(last) if typed.get(ticker) is None else _yours(Money(typed[ticker], cur))
    minority = or_none("minority_interest", "minority interest")
    associates = or_none("associates", "equity-method investments")
    ebit, d_and_a = _money(last["ebit"], cur), _money(last["d_and_a"], cur)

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
        "net_income": _money(last["net_income"], cur),
    }
    multiples = {
        name: _missing(f"{num if values[num].value is None else den}: {r}")
        if (r := _gap(values[num], values[den])) else multiple(values[num].value, values[den].value)
        for name, (num, den) in MULTIPLES.items()
    }
    return CompsRow(ticker, company.name, last.period_end, price, shares, c, values, multiples, cur)


def compute_comps(session: Session, target: str, peers: list[str], today: date,
                  net_debt: dict[str, Decimal] | None = None) -> CompsResult:
    """Value `target` at its peers' multiples. Raises LookupError if any company hasn't been fetched.

    net_debt: ticker -> net debt in that company's reporting currency, typed by the user where the
    annual report's can't be read (replaces it).
    """
    typed = {}
    for k, v in (net_debt or {}).items():  # under both spellings a company's stored ticker may have
        typed[k.strip().upper()] = typed[normalize_ticker(k)] = v
    t = _row(session, target, today, typed)
    rows, seen = [], {t.ticker}
    for p in peers:
        r = _row(session, p, today, typed)
        if r.ticker not in seen:
            seen.add(r.ticker)
            rows.append(r)
    stats = {k: peer_stats({r.ticker: r.multiples[k] for r in rows}) for k in MULTIPLES}

    implied = {}
    for k, (num, den) in MULTIPLES.items():
        # EV multiples imply EV, so the claims come off; P/E implies equity directly
        c = t.claims if num == "enterprise_value" else Tagged(Money(Decimal(0), t.currency), Provenance.CALCULATED)
        s, metric = stats[k], t.values[den]
        if r := _gap(s, metric, t.shares, c):
            implied[k] = _missing(r)
            continue
        value = apply_multiples(s.value, metric.value)
        implied[k] = value if value.value is None else implied_per_share(value.value, c.value, t.shares.value)
    return CompsResult(today, t, rows, stats, implied)
