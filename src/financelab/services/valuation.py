"""Turn raw DCF form input into Money/Decimal, then call core.dcf. No calculations here beyond unit parsing."""

from decimal import Decimal

from financelab.core.valuation import DCFResult, dcf
from financelab.core.values import Money, Tagged, parse_decimal


def _number(label: str, text: str) -> Decimal:
    value = parse_decimal(text)
    if value is None:
        raise ValueError(f"{label}: {text!r} is not a number (use digits and '.', no commas)")
    return value


def compute_dcf(
    fcffs_text: str,
    wacc_pct: str,
    growth_pct: str,
    net_debt: str,
    minority_interest: str,
    diluted_shares: str,
    currency: str,
    mid_year: bool,
) -> Tagged[DCFResult]:
    """Rates are typed as percentages ("10" = 10%); FCFFs as space-separated amounts, year 1 first.

    Raises ValueError with a user-readable message if an input can't be parsed.
    """
    fcffs = [Money(_number(f"Year {i} FCFF", t), currency) for i, t in enumerate(fcffs_text.split(), start=1)]
    return dcf(
        forecast_fcff=fcffs,
        discount_rate=_number("WACC", wacc_pct) / 100,
        terminal_growth=_number("Terminal growth", growth_pct) / 100,
        net_debt=Money(_number("Net debt", net_debt), currency),  # raises ValueError on a bad currency code
        minority_interest=Money(_number("Minority interest", minority_interest), currency),
        diluted_shares=_number("Diluted shares", diluted_shares),
        mid_year=mid_year,
    )
