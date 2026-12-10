"""A fixed-coupon bond: price, yield to maturity, duration and convexity. Pure functions.

Annual coupons (as German Bunds and Dutch DSLs pay), priced on a coupon date, per 100 of face value:
    P = sum_{t=1..N} CF_t / (1 + z_t)^t,  CF_t = 100c for t < N and 100c + 100 at t = N
With one yield y for every t, P(y) is the bond's price at that yield; the yield to maturity (YTM) is the y that
reproduces a given price. At the YTM, with PV_t = CF_t / (1 + y)^t:
    Macaulay duration D = sum t x PV_t / P            (average wait for the cash, in years)
    Modified duration D_mod = D / (1 + y)              (% price fall per 1 point rise in yield)
    Convexity K = sum t(t + 1) x PV_t / (P (1 + y)^2)
    dP / P ~= -D_mod x dy + 1/2 x K x dy^2;  DV01 = D_mod x P / 10,000 (price change for 1 basis point)
On a zero curve each cash flow has its own rate z_t; shocks then shift the whole curve in parallel and the bond is
re-priced exactly, which shows how good the duration and convexity approximations are.
Not covered: accrued interest between coupon dates, credit risk, call options.
"""

from dataclasses import dataclass
from decimal import Decimal

from financelab.core.values import Provenance, Tagged

FACE = Decimal(100)
SHOCKS = tuple(Decimal(x) for x in ("-0.01", "-0.005", "0.005", "0.01"))


@dataclass(frozen=True)
class BondShock:
    rate_shock: Decimal
    price_per_100: Decimal  # re-priced exactly
    price_change: Decimal  # exact % change, a fraction
    duration_only: Decimal  # -D_mod x dy
    with_convexity: Decimal  # -D_mod x dy + 1/2 K dy^2


@dataclass(frozen=True)
class Bond:
    price_per_100: Decimal  # per 100 face value
    ytm: Decimal  # annual, a fraction
    macaulay: Decimal  # years
    modified: Decimal  # years
    convexity: Decimal
    dv01: Decimal  # price change per 100 face for a 1 bp move
    shocked: list[BondShock]  # one per SHOCKS


def _missing(reason: str) -> Tagged:
    return Tagged(None, Provenance.CALCULATED, missing_reason=reason)


def cash_flows(coupon: Decimal, years: int) -> list[Decimal]:
    return [FACE * coupon + (FACE if t == years else 0) for t in range(1, years + 1)]


def price_on(flows: list[Decimal], zeros: list[Decimal]) -> Decimal:
    return sum(cf / (1 + z) ** t for t, (cf, z) in enumerate(zip(flows, zeros), start=1))


def yield_to_maturity(flows: list[Decimal], price: Decimal) -> Decimal:
    """Solve P(y) = price by bisection: the price falls as the yield rises, so the root is unique."""
    lo, hi = Decimal("-0.5"), Decimal(1)
    for _ in range(200):
        mid = (lo + hi) / 2
        if price_on(flows, [mid] * len(flows)) > price:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def bond(coupon: Decimal, years: int, zeros: list[Decimal]) -> Tagged[Bond]:
    """A bond paying `coupon` (fraction of face) yearly for `years`, discounted at zeros[t-1] for year t."""
    if not 1 <= years <= 50:
        return _missing("maturity must be a whole number of years from 1 to 50")
    if coupon < 0:
        return _missing("the coupon cannot be negative")
    if len(zeros) != years:
        return _missing(f"need {years} discount rates, got {len(zeros)}")
    if min(zeros) + min(SHOCKS) <= Decimal("-0.5"):
        return _missing("discount rates too low to shock by -1 point")
    flows = cash_flows(coupon, years)
    p = price_on(flows, zeros)
    y = zeros[0] if len(set(zeros)) == 1 else yield_to_maturity(flows, p)
    pvs = [cf / (1 + y) ** t for t, cf in enumerate(flows, start=1)]
    mac = sum(t * pv for t, pv in enumerate(pvs, start=1)) / p
    mod = mac / (1 + y)
    conv = sum(t * (t + 1) * pv for t, pv in enumerate(pvs, start=1)) / (p * (1 + y) ** 2)
    shocked = []
    for dy in SHOCKS:
        ps = price_on(flows, [z + dy for z in zeros])
        shocked.append(BondShock(dy, ps, ps / p - 1, -mod * dy, -mod * dy + conv * dy * dy / 2))
    return Tagged(Bond(p, y, mac, mod, conv, mod * p / 10000, shocked), Provenance.CALCULATED)
