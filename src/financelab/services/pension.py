"""Turn typed pension inputs into Decimal, then call core.pension. Every input is the user's assumption."""

from decimal import Decimal

from financelab.core.pension import Funding, funding
from financelab.core.values import Money, Tagged
from financelab.services.parsing import number


def compute_funding(assets: str, asset_duration: str, payment: str, years: str, rate_pct: str, currency: str = "EUR") -> Tagged[Funding]:
    """Amounts in `currency`; durations in years; the discount rate in percent. Raises ValueError on bad input."""
    n = number("Years of payments", years)
    if n != n.to_integral_value() or not 1 <= n <= 100:
        raise ValueError("Years of payments: a whole number from 1 to 100")
    return funding(Money(number("Assets", assets), currency), number("Asset duration", asset_duration),
                   Money(number("Annual payment", payment), currency),
                   int(n), number("Discount rate", rate_pct) / Decimal(100))
