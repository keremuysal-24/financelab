"""Valuation: FCFF, CAPM, WACC, Gordon terminal value and the DCF that chains them. Pure functions.

Rates are Decimal fractions (0.25 = 25%). Money values must share one currency.
"""

from collections.abc import Callable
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


def capm_cost_of_equity(
    risk_free: Decimal, beta: Decimal, equity_risk_premium: Decimal, country_risk_premium: Decimal = Decimal(0)
) -> Tagged[Decimal]:
    """r_e = r_f + β x (ERP + CRP), where ERP = E[R_m] - r_f in a mature market.

    CRP scales with beta (Damodaran's "beta approach"): a company more exposed to the market
    is assumed to be more exposed to its country's risk too. CRP = 0 for a mature market.
    """
    return Tagged(risk_free + beta * (equity_risk_premium + country_risk_premium), Provenance.CALCULATED)


def annual_from_continuous(rate: Decimal) -> Tagged[Decimal]:
    """r_annual = e^r_cc - 1: the annually compounded rate that grows money as fast as r_cc compounded continuously.

    The DCF discounts with (1 + r)^t, so a continuously compounded yield (the ECB curve) must be converted first.
    """
    return Tagged(rate.exp() - 1, Provenance.CALCULATED)


def cost_of_debt_from_spread(risk_free: Decimal, credit_spread: Decimal) -> Tagged[Decimal]:
    """r_d = r_f + credit spread. Pre-tax; WACC applies the tax shield.

    Use the same currency and maturity for r_f as the debt (e.g. EUR debt over a euro 10y yield).
    """
    return Tagged(risk_free + credit_spread, Provenance.CALCULATED)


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
    associates: Money | None = None,
) -> Tagged[DCFResult]:
    """FCFF DCF: EV = Σ FCFF_t / (1 + WACC)^t + TV_N / (1 + WACC)^N; equity = EV - net debt - minorities + associates.

    mid_year discounts year t at t - 0.5 (cash arrives through the year), and the Gordon TV at N - 0.5:
    its first cash flow then arrives at N + 0.5, and the formula values it one period earlier.
    If FCFF is after IFRS 16 (lease payments excluded), include lease liabilities in net_debt.
    elapsed_years: time already passed since the start of year 1 (valuing today, not at the last year-end);
    every cash flow and the TV are discounted that much less. Past 1, year 1's exponent is negative.
    associates: equity-method investments; their profit sits below EBIT, so FCFF leaves them out and they're added back.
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
    pv_tv = pv(tv.value, Decimal(len(forecast_fcff)) - offset)
    ev = sum(pv_fcffs[1:], pv_fcffs[0]) + pv_tv  # Money + Money checks currencies
    if ev.amount <= 0:
        return _missing("enterprise value is not positive; check the forecast")
    equity = ev - net_debt - minority_interest
    if associates is not None:
        equity = equity + associates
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
    associates: Money | None = None,
) -> list[list[Tagged[Money]]]:
    """Value per share re-run over WACC (rows) x terminal growth (columns); impossible cells keep dcf's reason."""
    grid = []
    for dw in WACC_STEPS:
        row = []
        for dg in GROWTH_STEPS:
            r = dcf(forecast_fcff, discount_rate + dw, terminal_growth + dg, net_debt, minority_interest,
                    diluted_shares, mid_year, elapsed_years, associates)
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


# --- EV-to-equity bridge ---


@dataclass(frozen=True)
class BridgeLine:
    label: str
    amount: Tagged[Money]  # signed effect on equity: claims (debt, minorities) negative, cash and associates positive


def claim(label: str, t: Tagged[Money]) -> BridgeLine:
    """A claim on the business ahead of shareholders (debt, lease, minority): subtracted from EV."""
    if t.value is None:
        return BridgeLine(label, t)
    return BridgeLine(label, Tagged(Money(-t.value.amount, t.value.currency), t.provenance, t.source))


@dataclass(frozen=True)
class EquityBridge:
    enterprise_value: Money
    lines: list[BridgeLine]
    equity_value: Money
    value_per_share: Money
    reconciles: bool | None  # the lines land exactly on the DCF's own equity value; None when there is no DCF (SOTP)


def equity_bridge(enterprise_value: Money, lines: list[BridgeLine], diluted_shares: Decimal,
                  dcf_equity: Money | None = None) -> Tagged[EquityBridge]:
    """Walk from EV to equity value line by line: equity = EV + Σ lines; per share = equity / diluted shares.

    dcf_equity is the equity value dcf() computed; reconciles checks the itemised lines add up to it.
    """
    for line in lines:
        if line.amount.value is None:
            return _missing(f"{line.label}: {line.amount.missing_reason}")
    if diluted_shares <= 0:
        return _missing("diluted share count must be positive")
    equity = sum((line.amount.value for line in lines), enterprise_value)  # Money + Money checks currencies
    per_share = Money(equity.amount / diluted_shares, equity.currency)
    return Tagged(EquityBridge(enterprise_value, lines, equity, per_share, None if dcf_equity is None else equity == dcf_equity),
                  Provenance.CALCULATED)


# --- sum of the parts ---

@dataclass(frozen=True)
class Segment:
    name: str
    metric: Money  # usually segment EBITDA; negative for central costs
    multiple: Decimal  # e.g. EV/EBITDA chosen for this segment


@dataclass(frozen=True)
class SOTPResult:
    segment_values: list[tuple[str, Money]]  # metric x multiple, per segment
    bridge: EquityBridge  # EV = sum of the segment values, walked to equity per share


def sotp(segments: list[Segment], lines: list[BridgeLine], diluted_shares: Decimal) -> Tagged[SOTPResult]:
    """Sum of the parts: EV = Σ multiple_i x metric_i, then the equity bridge. Raises CurrencyMismatchError on mixed currencies."""
    if not segments:
        return _missing("enter at least one segment")
    if bad := next((s.name for s in segments if s.multiple <= 0), None):
        return _missing(f"{bad}: the multiple must be positive")
    values = [(s.name, Money(s.metric.amount * s.multiple, s.metric.currency)) for s in segments]
    ev = values[0][1]
    for _, v in values[1:]:
        ev = ev + v
    b = equity_bridge(ev, lines, diluted_shares)
    return b if b.value is None else Tagged(SOTPResult(values, b.value), Provenance.CALCULATED)


# --- reverse DCF ---

SOLVE_TOLERANCE = Decimal("0.000001")  # stop once the bracket is narrower than 0.0001 percentage points


def implied(value_at: Callable[[Decimal], Tagged[DCFResult]], price: Money, lo: Decimal, hi: Decimal) -> Tagged[Decimal]:
    """Reverse DCF: the input x in [lo, hi] at which the DCF value per share equals the price.

    value_at(x) re-runs the DCF with one input set to x (e.g. WACC, or starting growth), everything else fixed.
    Bisection: keep the half of the bracket where value - price changes sign. It needs the two ends to
    straddle the price; if they don't, no answer is forced.
    """
    def gap(x: Decimal) -> Tagged[Decimal]:
        r = value_at(x)
        if r.value is None:
            return r
        return Tagged((r.value.value_per_share - price).amount, Provenance.CALCULATED)  # Money - checks currency

    a, b = gap(lo), gap(hi)
    for end in (a, b):
        if end.value is None:
            return _missing(f"no DCF value at the end of the search range: {end.missing_reason}")
    if (a.value > 0) == (b.value > 0) and a.value != 0 and b.value != 0:
        return _missing(f"no value between {lo:.2%} and {hi:.2%} gives the price {price.amount:,.2f}")
    a_positive = a.value > 0
    while hi - lo > SOLVE_TOLERANCE:
        mid = (lo + hi) / 2
        m = gap(mid)
        if m.value is None:
            return _missing(f"no DCF value at {mid:.2%}: {m.missing_reason}")
        if (m.value > 0) == a_positive:
            lo = mid
        else:
            hi = mid
    return Tagged((lo + hi) / 2, Provenance.CALCULATED, source=f"solved so the DCF value per share = {price.amount:,.2f}")
