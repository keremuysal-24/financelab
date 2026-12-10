"""Turn typed pension inputs into Decimal, then call core.pension. Every input is the user's assumption."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from financelab.core.pension import Funding, funding, funding_on_curve
from financelab.core.values import Money, Tagged
from financelab.services.macro import _curve_on
from financelab.services.parsing import number


@dataclass(frozen=True)
class CurveFunding:
    curve_date: date  # the ECB business day of the curve used
    source: str
    funding: Tagged[Funding]


def _whole_years(years: str) -> int:
    n = number("Years of payments", years)
    if n != n.to_integral_value() or not 1 <= n <= 100:
        raise ValueError("Years of payments: a whole number from 1 to 100")
    return int(n)


def compute_funding(assets: str, asset_duration: str, payment: str, years: str, rate_pct: str, currency: str = "EUR") -> Tagged[Funding]:
    """Amounts in `currency`; durations in years; the discount rate in percent. Raises ValueError on bad input."""
    return funding(Money(number("Assets", assets), currency), number("Asset duration", asset_duration),
                   Money(number("Annual payment", payment), currency),
                   _whole_years(years), number("Discount rate", rate_pct) / Decimal(100))


def compute_funding_on_curve(session: Session, today: date, assets: str, asset_duration: str, payment: str,
                             years: str) -> CurveFunding:
    """Euro liabilities discounted on the stored ECB euro area AAA spot curve (annual rates). Raises LookupError if none."""
    curve = _curve_on(session, today)
    if curve is None:
        raise LookupError("no ECB yield curve loaded yet: run python -m financelab.ingestion.ecb")
    points = {p.years: p.spot.value for p in curve.points if p.spot.value is not None}
    result = funding_on_curve(Money(number("Assets", assets), "EUR"), number("Asset duration", asset_duration),
                              Money(number("Annual payment", payment), "EUR"), _whole_years(years), points)
    return CurveFunding(curve.curve_date, "ECB euro area AAA government bond spot curve (Svensson), converted to annual "
                        "rates; linear between maturities, flat beyond 30 years", result)
