"""Turn typed pension inputs into Decimal, then call core.pension. Every input is the user's assumption."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from financelab.core.stress import Fund, Outcome, Shocks, stress
from financelab.core.curve_risk import CurveRisk, curve_risk
from financelab.core.pension import Funding, TwistFunding, funding, funding_on_curve, funding_twists, zero_rates
from financelab.core.values import Money, Tagged
from financelab.services.macro import CURVE_SOURCE, curve_points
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
    day, points = curve_points(session, today)
    result = funding_on_curve(Money(number("Assets", assets), "EUR"), number("Asset duration", asset_duration),
                              Money(number("Annual payment", payment), "EUR"), _whole_years(years), points)
    return CurveFunding(day, CURVE_SOURCE, result)


@dataclass(frozen=True)
class FundingExport:
    """Everything the funding workbook needs: the typed inputs, each year's discount rate and FinanceLab's answer."""
    assets: Money
    asset_duration: Decimal
    payment: Money
    flat_rate: Decimal | None  # None when discounting on the curve
    zeros: list[Decimal]  # discount rate for years 1..N
    curve_date: date | None
    source: str | None
    funding: Funding


@dataclass(frozen=True)
class _Inputs:
    assets: Money
    asset_duration: Decimal
    payment: Money
    years: int
    flat_rate: Decimal | None
    zeros: list[Decimal]
    points: dict[Decimal, Decimal] | None  # the curve's own points, when discounting on it
    curve_date: date | None
    source: str | None


def _inputs(session: Session, today: date, assets: str, asset_duration: str, payment: str, years: str,
            rate_pct: str, currency: str, on_curve: bool) -> _Inputs:
    ccy = currency.strip().upper()
    if on_curve and ccy != "EUR":
        raise ValueError("the euro curve discounts euro liabilities only")
    a, c = Money(number("Assets", assets), ccy), Money(number("Annual payment", payment), ccy)
    d, n = number("Asset duration", asset_duration), _whole_years(years)
    if on_curve:
        day, points = curve_points(session, today)
        return _Inputs(a, d, c, n, None, zero_rates(points, n), points, day, CURVE_SOURCE)
    flat = number("Discount rate", rate_pct) / Decimal(100)
    return _Inputs(a, d, c, n, flat, [flat] * n, None, None, None)


def funding_export(session: Session, today: date, assets: str, asset_duration: str, payment: str, years: str,
                   rate_pct: str, currency: str, on_curve: bool) -> FundingExport:
    """Raises ValueError on bad input or a result that can't be computed, LookupError with no curve stored."""
    x = _inputs(session, today, assets, asset_duration, payment, years, rate_pct, currency, on_curve)
    result = (funding_on_curve(x.assets, x.asset_duration, x.payment, x.years, x.points) if on_curve
              else funding(x.assets, x.asset_duration, x.payment, x.years, x.flat_rate))
    if result.value is None:
        raise ValueError(f"no funding ratio to export: {result.missing_reason}")
    return FundingExport(x.assets, x.asset_duration, x.payment, x.flat_rate, x.zeros, x.curve_date, x.source, result.value)


@dataclass(frozen=True)
class FundingCurveRisk:
    curve_date: date | None
    liabilities: Tagged[CurveRisk]  # where on the curve the promised payments are exposed
    twists: Tagged[list[TwistFunding]]  # assets, liabilities and funding ratio under each scenario


def funding_curve_risk(session: Session, today: date, assets: str, asset_duration: str, payment: str, years: str,
                       rate_pct: str, currency: str, on_curve: bool) -> FundingCurveRisk:
    """Raises ValueError on bad input, LookupError with no curve stored."""
    x = _inputs(session, today, assets, asset_duration, payment, years, rate_pct, currency, on_curve)
    return FundingCurveRisk(x.curve_date, curve_risk([x.payment.amount] * x.years, x.zeros),
                            funding_twists(x.assets, x.asset_duration, x.payment, x.zeros))


def compute_stress(f: dict[str, str], currency: str = "EUR") -> Tagged[list[Outcome]]:
    """Typed fund, liabilities and shocks (percent, bp for rates) -> base, combined and each shock alone. Raises ValueError."""
    return stress(*parse_stress(f, currency))


def parse_stress(f: dict[str, str], currency: str = "EUR") -> tuple[Fund, Shocks]:
    money = lambda k, label: Money(number(label, f.get(k, "")), currency)  # noqa: E731
    pct = lambda k, label: number(label, f.get(k, "")) / Decimal(100)  # noqa: E731
    fund = Fund(money("equities", "Equities"), pct("usd_share", "Dollar share of equities"), money("bonds", "Bonds"),
                number("Bond duration", f.get("bond_duration", "")), money("payment", "Annual payment"),
                _whole_years(f.get("years", "")), pct("rate", "Discount rate"))
    shocks = Shocks(pct("equity_shock", "Equity shock"), number("Rate shock", f.get("rate_shock", "")) / Decimal(10_000),
                    pct("eurusd_shock", "EUR/USD shock"))
    return fund, shocks
