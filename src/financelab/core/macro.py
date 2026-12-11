"""Macro calculations. Pure functions: no I/O, DB, network or UI."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from financelab.core.values import Provenance, Tagged


def year_on_year(index: dict[date, Decimal], month: date) -> Tagged[Decimal]:
    """Year-on-year change of a monthly index, as a fraction: pi_t = P_t / P_(t-12) - 1.

    For the CPI this is the headline inflation rate. Months are keyed by their first day.
    """
    year_ago = month.replace(year=month.year - 1)
    now, then = index.get(month), index.get(year_ago)
    if now is None:
        return Tagged(None, Provenance.CALCULATED, missing_reason=f"no index for {month:%Y-%m}")
    if then is None:
        return Tagged(None, Provenance.CALCULATED, missing_reason=f"no index for {year_ago:%Y-%m}")
    if then <= 0:
        return Tagged(None, Provenance.CALCULATED, missing_reason="index a year earlier must be positive")
    return Tagged(now / then - 1, Provenance.CALCULATED)


@dataclass(frozen=True)
class PeriodInflation:
    total: Decimal  # P_end / P_start - 1
    per_year: Decimal  # (1 + total) ** (12 / months) - 1
    months: int


def period_inflation(index: dict[date, Decimal], start: date, end: date) -> Tagged[PeriodInflation]:
    """Price change of a monthly index between two months (keyed by their first day), in total and per year.

    Both levels must share one base year; the caller checks the unit.
    """
    months = (end.year - start.year) * 12 + end.month - start.month
    if months <= 0:
        return Tagged(None, Provenance.CALCULATED, missing_reason="end month must be after start month")
    for m in (start, end):
        if index.get(m) is None:
            return Tagged(None, Provenance.CALCULATED, missing_reason=f"no index for {m:%Y-%m}")
    if index[start] <= 0:
        return Tagged(None, Provenance.CALCULATED, missing_reason="start index must be positive")
    total = index[end] / index[start] - 1
    return Tagged(PeriodInflation(total, (1 + total) ** (Decimal(12) / months) - 1, months), Provenance.CALCULATED)


def term_spread(long_yield: Decimal, short_yield: Decimal) -> Tagged[Decimal]:
    """Slope of the yield curve: s = y_long - y_short, as a fraction (0.005 = +50 bp); negative = inverted.

    Both yields must use the same compounding (FinanceLab: annual) and the same issuer.
    """
    return Tagged(long_yield - short_yield, Provenance.CALCULATED)


def gap(home: Decimal, benchmark: Decimal) -> Tagged[Decimal]:
    """Difference between two rates for the same period, as a fraction: gap = x_home - x_benchmark (0.005 = +0.5 pp).

    Both must share one definition and unit (e.g. HICP inflation for NL and the euro area); the caller checks that.
    """
    return Tagged(home - benchmark, Provenance.CALCULATED)


TAYLOR_WEIGHT = Decimal("0.5")  # Taylor (1993): the same 0.5 on the inflation gap and the output gap


def taylor_rule(neutral_real_rate: Decimal, inflation: Decimal, target: Decimal, output_gap: Decimal) -> Tagged[Decimal]:
    """Policy rate the Taylor rule prescribes, as a fraction: i = r* + pi + 0.5(pi - pi*) + 0.5 y.

    r*: neutral real rate; pi: inflation now; pi*: the target; y: output gap (% of potential GDP). All fractions.
    """
    return Tagged(neutral_real_rate + inflation + TAYLOR_WEIGHT * (inflation - target) + TAYLOR_WEIGHT * output_gap,
                  Provenance.CALCULATED)


@dataclass(frozen=True)
class DebtYear:
    """One year of the debt identity, all as fractions of GDP except r and g (rates)."""
    debt_ratio: Decimal  # d_t = D_t / Y_t
    change: Decimal  # d_t - d_(t-1)
    r: Decimal  # implicit interest rate: I_t / D_(t-1)
    g: Decimal  # nominal GDP growth: Y_t / Y_(t-1) - 1
    primary_balance: Decimal  # pb_t = (B_t + I_t) / Y_t; surplus positive
    snowball: Decimal  # (r - g) / (1 + g) * d_(t-1)
    stock_flow: Decimal  # residual: change - snowball + pb


def debt_year(debt_prev: Decimal, debt: Decimal, interest: Decimal, balance: Decimal,
              gdp_prev: Decimal, gdp: Decimal) -> Tagged[DebtYear]:
    """Split one year's change in the debt ratio: delta d = (r - g)/(1 + g) * d_(t-1) - pb + sfa.

    Amounts in one currency and unit (e.g. EUR million). balance: budget balance, deficit negative.
    """
    for name, v in (("debt a year earlier", debt_prev), ("GDP a year earlier", gdp_prev), ("GDP", gdp)):
        if v <= 0:
            return Tagged(None, Provenance.CALCULATED, missing_reason=f"{name} must be positive")
    d_prev, d = debt_prev / gdp_prev, debt / gdp
    r, g = interest / debt_prev, gdp / gdp_prev - 1
    pb = (balance + interest) / gdp
    snowball = (r - g) / (1 + g) * d_prev
    change = d - d_prev
    return Tagged(DebtYear(d, change, r, g, pb, snowball, change - snowball + pb), Provenance.CALCULATED)


def debt_path(start_ratio: Decimal, r: Decimal, g: Decimal, primary_balance: Decimal, years: int) -> list[Decimal]:
    """Debt ratio for each of the next `years` years: d_(t+1) = d_t (1 + r) / (1 + g) - pb, with r, g, pb held fixed."""
    path, d = [], start_ratio
    for _ in range(years):
        d = d * (1 + r) / (1 + g) - primary_balance
        path.append(d)
    return path


def debt_stabilising_balance(debt_ratio: Decimal, r: Decimal, g: Decimal) -> Tagged[Decimal]:
    """Primary balance that keeps the debt ratio flat: pb* = (r - g) / (1 + g) * d."""
    return Tagged((r - g) / (1 + g) * debt_ratio, Provenance.CALCULATED)


@dataclass(frozen=True)
class ForecastErrors:
    count: int
    mean_error: Decimal  # bias: positive = forecasts too low on average
    mean_absolute_error: Decimal
    rmse: Decimal  # root mean squared error: punishes big misses more


def forecast_errors(pairs: list[tuple[Decimal, Decimal]]) -> Tagged[ForecastErrors]:
    """Accuracy of (forecast, outcome) pairs, error e = outcome - forecast:
    ME = mean(e), MAE = mean(|e|), RMSE = sqrt(mean(e^2)). Needs at least one pair."""
    if not pairs:
        return Tagged(None, Provenance.CALCULATED, missing_reason="no forecast with a known outcome")
    errors = [outcome - forecast for forecast, outcome in pairs]
    n = Decimal(len(errors))
    return Tagged(ForecastErrors(len(errors), sum(errors) / n, sum(abs(e) for e in errors) / n,
                                 (sum(e * e for e in errors) / n).sqrt()), Provenance.CALCULATED)


def theil_u(model_rmse: Decimal, naive_rmse: Decimal) -> Tagged[Decimal]:
    """Theil's U = RMSE(model) / RMSE(naive), both on the same years. Below 1: the model beats the naive forecast."""
    if naive_rmse == 0:
        return Tagged(None, Provenance.CALCULATED, missing_reason="the naive forecast made no error, so the ratio is undefined")
    return Tagged(model_rmse / naive_rmse, Provenance.CALCULATED)


def interpolate_yield(maturity: Decimal, lower: tuple[Decimal, Decimal], upper: tuple[Decimal, Decimal]) -> Decimal:
    """Straight-line yield at `maturity` (years) between two curve points (years, yield), lower[0] <= maturity <= upper[0]."""
    (t0, y0), (t1, y1) = lower, upper
    if not t0 <= maturity <= t1 or t0 == t1:
        raise ValueError(f"maturity {maturity} is not between {t0} and {t1} years")
    return y0 + (maturity - t0) / (t1 - t0) * (y1 - y0)


def breakeven_inflation(nominal: Decimal, real: Decimal) -> Tagged[Decimal]:
    """Fisher breakeven: (1 + nominal yield) / (1 + real yield) - 1, both over the same maturity, as fractions."""
    if real <= -1:
        return Tagged(None, Provenance.CALCULATED, missing_reason="real yield must be above -100%")
    return Tagged((1 + nominal) / (1 + real) - 1, Provenance.CALCULATED)
