"""Leveraged buyout (LBO): what a private equity fund earns from buying with debt and selling later. Pure functions.

Entry:  EV_0 = entry multiple x EBITDA_0;  net debt_0 = leverage x EBITDA_0;  equity_0 = EV_0 - net debt_0.
Year t: EBITDA_t = EBITDA_t-1 x (1 + g)
        interest_t = interest rate x net debt_t-1
        cash_t   = cash conversion x EBITDA_t - interest_t + tax x deductible interest_t
        net debt_t = net debt_t-1 - cash_t   (every euro of cash pays down debt: a full "cash sweep")
Exit:   equity_N = max(0, exit multiple x EBITDA_N - net debt_N);  MOIC = equity_N / equity_0;  IRR = MOIC^(1/N) - 1.

Cash conversion is unlevered free cash flow / EBITDA (after tax on EBIT, capex and working capital), so cash_t is
FCFF minus after-tax interest: the cash left for lenders after the interest tax shield. Interest is charged on the
opening balance, which avoids the circularity of interest on the average balance (a workbook would need iteration).
Fees, dividends during the hold and debt tranches are left out. Rates are Decimal fractions (0.10 = 10%).

Interest cap (optional): the Dutch earnings-stripping rule (art. 15b Wet Vpb 1969) lets net interest be deducted only
up to 24.5% of tax EBITDA ("gecorrigeerde winst"), or EUR 1 million if higher, for years from 1 January 2025
(Belastingdienst, checked 10 December 2026). What doesn't fit is carried forward without time limit:
        deductible_t = min(interest_t + carried_t-1, cap x EBITDA_t);  carried_t = interest_t + carried_t-1 - deductible_t
EBITDA stands in for tax EBITDA, and the EUR 1 million floor is left out (it matters only for small deals).
Interest still carried forward at exit is not valued.
"""

from dataclasses import dataclass
from decimal import Decimal

from financelab.core.values import Money, Provenance, Tagged


@dataclass(frozen=True)
class LboInputs:
    entry_ebitda: Money
    entry_multiple: Decimal  # EV / EBITDA paid at entry
    leverage: Decimal  # net debt at entry / EBITDA
    interest_rate: Decimal
    ebitda_growth: Decimal  # per year
    cash_conversion: Decimal  # unlevered free cash flow / EBITDA
    tax_rate: Decimal
    exit_multiple: Decimal  # EV / EBITDA received at exit
    years: int  # holding period
    interest_cap: Decimal | None = None  # deductible net interest / EBITDA; None = all interest deductible


@dataclass(frozen=True)
class LboYear:
    ebitda: Money
    interest: Money  # before tax
    free_cash_flow: Money  # after after-tax interest; all of it repays debt
    net_debt: Money  # closing
    deductible_interest: Money  # this year's deduction, carried-forward interest included
    carried_forward: Money  # interest not yet deducted, at year end


@dataclass(frozen=True)
class LboResult:
    entry_ev: Money
    entry_debt: Money
    entry_equity: Money
    years: list[LboYear]
    exit_ev: Money
    exit_equity: Money  # floored at 0: shareholders cannot lose more than they put in
    moic: Decimal  # multiple on invested capital
    irr: Decimal  # one payout at exit, so IRR = MOIC^(1/N) - 1
    equity_gain: Money  # exit equity - entry equity
    from_ebitda_growth: Money  # (EBITDA_N - EBITDA_0) x entry multiple
    from_multiple: Money  # (exit multiple - entry multiple) x EBITDA_N
    from_deleveraging: Money  # net debt_0 - net debt_N
    bridge_check: Money  # the three parts minus the equity gain: 0 unless the equity was wiped out
    wiped_out: bool  # exit EV below net debt; decided here, since bridge_check carries tiny rounding residues


def _missing(reason: str) -> Tagged:
    return Tagged(None, Provenance.CALCULATED, missing_reason=reason)


def lbo(i: LboInputs) -> Tagged[LboResult]:
    if i.years < 1:
        return _missing("holding period must be at least one year")
    if not 0 <= i.tax_rate < 1:
        return _missing("tax rate must be at least 0% and below 100%")
    if i.interest_cap is not None and i.interest_cap < 0:
        return _missing("the interest deduction cap can't be negative")
    if i.entry_ebitda.amount <= 0:
        return _missing("an LBO needs positive EBITDA to borrow against")
    ccy = i.entry_ebitda.currency
    entry_ev = i.entry_ebitda.amount * i.entry_multiple
    debt = i.entry_ebitda.amount * i.leverage
    equity = entry_ev - debt
    if equity <= 0:
        return _missing("debt is at least the purchase price, so the fund puts in no equity and returns are undefined")
    ebitda, rows, carried = i.entry_ebitda.amount, [], Decimal(0)
    for _ in range(i.years):
        ebitda *= 1 + i.ebitda_growth
        interest = i.interest_rate * debt
        due = interest + carried
        deductible = due if i.interest_cap is None else min(due, i.interest_cap * ebitda)
        carried = due - deductible
        cash = i.cash_conversion * ebitda - interest + i.tax_rate * deductible
        debt -= cash
        rows.append(LboYear(Money(ebitda, ccy), Money(interest, ccy), Money(cash, ccy), Money(debt, ccy),
                            Money(deductible, ccy), Money(carried, ccy)))
    exit_ev = i.exit_multiple * ebitda
    exit_equity = max(Decimal(0), exit_ev - debt)
    moic = exit_equity / equity
    irr = moic ** (Decimal(1) / i.years) - 1 if moic > 0 else Decimal(-1)
    growth = (ebitda - i.entry_ebitda.amount) * i.entry_multiple
    multiple = (i.exit_multiple - i.entry_multiple) * ebitda
    delever = i.entry_ebitda.amount * i.leverage - debt
    check = growth + multiple + delever - (exit_equity - equity)
    m = lambda x: Money(x, ccy)  # noqa: E731
    return Tagged(LboResult(
        m(entry_ev), m(i.entry_ebitda.amount * i.leverage), m(equity), rows, m(exit_ev), m(exit_equity), moic, irr,
        m(exit_equity - equity), m(growth), m(multiple), m(delever), m(check), exit_ev < debt,
    ), Provenance.CALCULATED)


MULTIPLE_STEPS = tuple(Decimal(x) for x in ("-2", "-1", "0", "1", "2"))  # turns of EBITDA, rows and columns


def lbo_sensitivity(i: LboInputs) -> list[list[Tagged[Decimal]]]:
    """IRR re-run over entry multiple (rows) x exit multiple (columns); impossible cells keep lbo's reason."""
    grid = []
    for d_in in MULTIPLE_STEPS:
        row = []
        for d_out in MULTIPLE_STEPS:
            r = lbo(LboInputs(**{**i.__dict__, "entry_multiple": i.entry_multiple + d_in,
                                 "exit_multiple": i.exit_multiple + d_out}))
            row.append(Tagged(r.value.irr, Provenance.CALCULATED) if r.value else r)
        grid.append(row)
    return grid
