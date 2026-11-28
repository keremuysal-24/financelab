"""Valuation: FCFF, CAPM, WACC, Gordon terminal value and the DCF that chains them. Pure functions.

Rates are Decimal fractions (0.25 = 25%). Money values must share one currency.
"""

from dataclasses import dataclass
from decimal import Decimal

from financelab.core.values import Money, Provenance, Tagged


def _missing(reason: str) -> Tagged:
    return Tagged(None, Provenance.CALCULATED, missing_reason=reason)


def _bad_tax_rate(tax_rate: Decimal) -> bool:
    return not (0 <= tax_rate < 1)


def fcff(ebit: Money, tax_rate: Decimal, d_and_a: Money, capex: Money, change_in_nwc: Money) -> Tagged[Money]:
    """FCFF = EBIT x (1 - t) + D&A - CapEx - ΔNWC.

    capex is spending as a positive number; change_in_nwc is positive when working capital grows.
    """
    if _bad_tax_rate(tax_rate):
        return _missing("tax rate must be between 0 and 1")
    nopat = Money(ebit.amount * (1 - tax_rate), ebit.currency)
    return Tagged(nopat + d_and_a - capex - change_in_nwc, Provenance.CALCULATED)  # + / - check currencies


def capm_cost_of_equity(risk_free: Decimal, beta: Decimal, equity_risk_premium: Decimal) -> Tagged[Decimal]:
    """r_e = r_f + β x ERP, where ERP = E[R_m] - r_f."""
    return Tagged(risk_free + beta * equity_risk_premium, Provenance.CALCULATED)


def wacc(
    equity_value: Money, debt_value: Money, cost_of_equity: Decimal, cost_of_debt: Decimal, tax_rate: Decimal
) -> Tagged[Decimal]:
    """WACC = E/(D+E) x r_e + D/(D+E) x r_d x (1 - t). Use market values of E and D where available."""
    total = equity_value + debt_value  # raises CurrencyMismatchError if currencies differ
    if equity_value.amount < 0 or debt_value.amount < 0:
        return _missing("equity and debt values must not be negative")
    if total.amount == 0:
        return _missing("equity plus debt is zero")
    if _bad_tax_rate(tax_rate):
        return _missing("tax rate must be between 0 and 1")
    we = equity_value.amount / total.amount
    wd = debt_value.amount / total.amount
    return Tagged(we * cost_of_equity + wd * cost_of_debt * (1 - tax_rate), Provenance.CALCULATED)


def gordon_terminal_value(final_year_fcff: Money, discount_rate: Decimal, growth: Decimal) -> Tagged[Money]:
    """TV_N = FCFF_N x (1 + g) / (WACC - g). Value at the END of year N; still needs discounting to today."""
    if growth >= discount_rate:
        return _missing("growth must be below the discount rate, or the formula has no finite value")
    tv = final_year_fcff.amount * (1 + growth) / (discount_rate - growth)
    return Tagged(Money(tv, final_year_fcff.currency), Provenance.CALCULATED)


@dataclass(frozen=True)
class DCFResult:
    pv_fcffs: list[Money]  # present value of each forecast year's FCFF
    terminal_value: Money  # at the end of year N, undiscounted
    pv_terminal_value: Money
    enterprise_value: Money
    equity_value: Money  # can be negative when net debt exceeds EV
    value_per_share: Money
    terminal_share_of_ev: Decimal  # above ~0.75 means the answer rests mostly on the "forever" assumption


def dcf(
    forecast_fcff: list[Money],
    discount_rate: Decimal,
    terminal_growth: Decimal,
    net_debt: Money,
    minority_interest: Money,
    diluted_shares: Decimal,
    mid_year: bool = False,
    elapsed_years: Decimal = Decimal(0),
) -> Tagged[DCFResult]:
    """FCFF DCF: EV = Σ FCFF_t / (1 + WACC)^t + TV_N / (1 + WACC)^N; equity = EV - net debt - minorities.

    mid_year discounts year t at t - 0.5 (cash arrives through the year); TV stays at N.
    If FCFF is after IFRS 16 (lease payments excluded), include lease liabilities in net_debt.
    elapsed_years: time already passed since the start of year 1 (valuing today, not at the last year-end);
    every cash flow and the TV are discounted that much less. Past 1, year 1's exponent is negative.
    """
    if not forecast_fcff:
        return _missing("no forecast years given")
    if discount_rate <= -1:
        return _missing("discount rate must be above -100%")
    # Up to 2: after a year-end the next 10-K takes 2-3 months, so year 1 may already be over (its cash grows forward).
    if not (0 <= elapsed_years < 2):
        return _missing("elapsed years since the last fiscal year-end must be at least 0 and under 2")
    if diluted_shares <= 0:
        return _missing("diluted share count must be positive")
    tv = gordon_terminal_value(forecast_fcff[-1], discount_rate, terminal_growth)
    if tv.value is None:
        return _missing(tv.missing_reason)

    def pv(amount: Money, t: Decimal) -> Money:
        return Money(amount.amount / (1 + discount_rate) ** t, amount.currency)

    offset = (Decimal("0.5") if mid_year else Decimal(0)) + elapsed_years
    pv_fcffs = [pv(f, Decimal(t) - offset) for t, f in enumerate(forecast_fcff, start=1)]
    pv_tv = pv(tv.value, Decimal(len(forecast_fcff)) - elapsed_years)
    ev = sum(pv_fcffs[1:], pv_fcffs[0]) + pv_tv  # Money + Money checks currencies
    if ev.amount <= 0:
        return _missing("enterprise value is not positive; check the forecast")
    equity = ev - net_debt - minority_interest
    per_share = Money(equity.amount / diluted_shares, equity.currency)
    return Tagged(
        DCFResult(pv_fcffs, tv.value, pv_tv, ev, equity, per_share, pv_tv.amount / ev.amount),
        Provenance.CALCULATED,
    )


WACC_STEPS = tuple(Decimal(x) for x in ("-0.02", "-0.01", "0", "0.01", "0.02"))  # rows
GROWTH_STEPS = tuple(Decimal(x) for x in ("-0.01", "-0.005", "0", "0.005", "0.01"))  # columns


def sensitivity(
    forecast_fcff: list[Money],
    discount_rate: Decimal,
    terminal_growth: Decimal,
    net_debt: Money,
    minority_interest: Money,
    diluted_shares: Decimal,
    mid_year: bool = False,
    elapsed_years: Decimal = Decimal(0),
) -> list[list[Tagged[Money]]]:
    """Value per share re-run over WACC (rows) x terminal growth (columns); impossible cells keep dcf's reason."""
    grid = []
    for dw in WACC_STEPS:
        row = []
        for dg in GROWTH_STEPS:
            r = dcf(forecast_fcff, discount_rate + dw, terminal_growth + dg, net_debt, minority_interest,
                    diluted_shares, mid_year, elapsed_years)
            row.append(Tagged(r.value.value_per_share, Provenance.CALCULATED) if r.value else r)
        grid.append(row)
    return grid


@dataclass(frozen=True)
class ValueRange:
    low: Money
    high: Money
    missing: int  # cells left out because the DCF had no value there (e.g. growth >= WACC)


def value_range(grid: list[list[Tagged[Money]]]) -> Tagged[ValueRange]:
    """Lowest and highest value per share in the inner 3x3 of the sensitivity grid (WACC +-1pp, growth +-0.5pp)."""
    cells = [c for row in grid[1:4] for c in row[1:4]]
    values = [c.value for c in cells if c.value is not None]
    if not values:
        return _missing("no valid values in the inner sensitivity grid")
    return Tagged(ValueRange(min(values, key=lambda m: m.amount), max(values, key=lambda m: m.amount),
                             len(cells) - len(values)), Provenance.CALCULATED)
