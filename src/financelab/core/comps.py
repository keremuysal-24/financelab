"""Trading comparables: valuation multiples, peer-set statistics and the value they imply. Pure functions.

A multiple is price / metric (e.g. EV / EBITDA). Value the target at what the market pays its peers per unit of metric.
"""

from dataclasses import dataclass
from decimal import Decimal
from statistics import median, quantiles

from financelab.core.values import CurrencyMismatchError, Money, Provenance, Tagged

MIN_PEERS = 3  # below this, quartiles say nothing; analysts usually want 5+


def _missing(reason: str) -> Tagged:
    return Tagged(None, Provenance.CALCULATED, missing_reason=reason)


@dataclass(frozen=True)
class ImpliedRange:
    low: Money  # Q1 multiple x target metric
    mid: Money  # median
    high: Money  # Q3


def ebitda(ebit: Money, d_and_a: Money) -> Money:
    """EBITDA = EBIT + D&A. Not an IFRS or US GAAP line: firms define their own, so rebuild it the same way for all."""
    return ebit + d_and_a  # Money + checks currencies


def market_cap(price: Money, shares: Decimal) -> Tagged[Money]:
    """Market value of equity = share price x shares."""
    if shares <= 0:
        return _missing("share count must be positive")
    return Tagged(Money(price.amount * shares, price.currency), Provenance.CALCULATED)


def claims(net_debt: Money, minority_interest: Money, associates: Money) -> Money:
    """What separates EV from equity: net debt + minorities - associates (the DCF bridge, read the other way)."""
    return net_debt + minority_interest - associates


def implied_per_share(r: ImpliedRange, claims_on_ev: Money, shares: Decimal) -> Tagged[ImpliedRange]:
    """(implied value - claims) / shares. Pass zero claims for P/E, which already implies equity value."""
    if shares <= 0:
        return _missing("share count must be positive")
    per = lambda v: Money((v - claims_on_ev).amount / shares, v.currency)  # noqa: E731
    return Tagged(ImpliedRange(per(r.low), per(r.mid), per(r.high)), Provenance.CALCULATED)


def multiple(numerator: Money, denominator: Money) -> Tagged[Decimal]:
    """numerator / denominator, e.g. EV / EBITDA or price / EPS. Missing when the denominator is 0 or negative."""
    if numerator.currency != denominator.currency:
        raise CurrencyMismatchError(f"{numerator.currency} vs {denominator.currency}: convert explicitly first")
    if denominator.amount <= 0:
        # a loss-maker's multiple is negative or infinite; averaging it in would distort the peer set
        return _missing("denominator is zero or negative, so the multiple is not meaningful")
    return Tagged(numerator.amount / denominator.amount, Provenance.CALCULATED)


@dataclass(frozen=True)
class PeerStats:
    count: int  # peers with a usable multiple
    excluded: list[str]  # "name: reason" for every peer left out
    low: Decimal
    q1: Decimal
    median: Decimal
    q3: Decimal
    high: Decimal


def peer_stats(multiples: dict[str, Tagged[Decimal]]) -> Tagged[PeerStats]:
    """Min, quartiles (same as Excel QUARTILE.INC), median and max of the peers' multiples."""
    values = sorted(t.value for t in multiples.values() if t.value is not None)
    excluded = [f"{name}: {t.missing_reason}" for name, t in multiples.items() if t.value is None]
    if len(values) < MIN_PEERS:
        return _missing(f"need at least {MIN_PEERS} peers with a usable multiple, got {len(values)}")
    q1, _, q3 = quantiles(values, n=4, method="inclusive")
    return Tagged(PeerStats(len(values), excluded, values[0], q1, median(values), q3, values[-1]),
                  Provenance.CALCULATED)


def apply_multiples(stats: PeerStats, target_metric: Money) -> Tagged[ImpliedRange]:
    """Target value = peer multiple x target metric, at Q1 / median / Q3.

    EV multiples give an enterprise value (walk it to equity with the bridge); P/E gives equity value directly.
    """
    if target_metric.amount <= 0:
        return _missing("target metric is zero or negative, so a multiple of it is not meaningful")
    cur = target_metric.currency
    return Tagged(ImpliedRange(*(Money(m * target_metric.amount, cur) for m in (stats.q1, stats.median, stats.q3))),
                  Provenance.CALCULATED)


def ifrs16_basis(enterprise_value: Money, ebitda_: Money, lease_liability: Money, lease_cost: Money) -> tuple[Money, Money]:
    """A US GAAP (ASC 842) company's EV and EBITDA on the IFRS 16 basis: leases in debt, lease cost out of EBITDA.

    EV_IFRS16 = EV + operating lease liability; EBITDA_IFRS16 = EBITDA + operating lease cost.
    An IFRS reporter is already on this basis and needs no call.
    """
    return enterprise_value + lease_liability, ebitda_ + lease_cost  # raise CurrencyMismatchError if currencies differ
