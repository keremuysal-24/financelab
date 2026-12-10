"""Price a fixed-coupon euro bond at a typed yield or on the stored ECB euro AAA curve. No formulas here."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from financelab.core.bonds import Bond, bond
from financelab.core.pension import zero_rates
from financelab.core.values import Tagged
from financelab.services.macro import _curve_on
from financelab.services.parsing import number

CURVE_SOURCE = ("ECB euro area AAA government bond spot curve (Svensson), converted to annual rates; "
                "linear between maturities, flat beyond 30 years")


@dataclass(frozen=True)
class PricedBond:
    discounting: str  # "yield" (typed, an ASSUMPTION) or "curve" (SOURCED ECB rates)
    curve_date: date | None  # the ECB business day used; None at a typed yield
    source: str | None
    bond: Tagged[Bond]


def price_bond(session: Session, today: date, coupon_pct: str, years: str, ytm_pct: str = "") -> PricedBond:
    """Blank yield = discount on the stored curve. Raises ValueError on bad input, LookupError with no curve stored."""
    coupon = number("Coupon", coupon_pct) / 100
    n = number("Years to maturity", years)
    if n != n.to_integral_value() or not 1 <= n <= 50:
        raise ValueError("Years to maturity: a whole number from 1 to 50")
    n = int(n)
    if ytm_pct.strip():
        return PricedBond("yield", None, None, bond(coupon, n, [number("Yield", ytm_pct) / 100] * n))
    curve = _curve_on(session, today)
    if curve is None:
        raise LookupError("no ECB yield curve loaded yet: run python -m financelab.ingestion.ecb")
    points: dict[Decimal, Decimal] = {p.years: p.spot.value for p in curve.points if p.spot.value is not None}
    return PricedBond("curve", curve.curve_date, CURVE_SOURCE, bond(coupon, n, zero_rates(points, n)))
