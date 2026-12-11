"""One-page macro memo (Guide: one-page macro memo): key messages first, then every figure with its source, then the
assumptions. Built from the same services as the Macro page; a missing figure is reported as missing, never filled."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from financelab.core.values import Provenance, Tagged
from financelab.ingestion.bundesbank import LINKER_SOURCE, curve_source as bund_source
from financelab.ingestion.ecb import SPF_SOURCE
from financelab.services.macro import (
    ECB_TARGET, debt_dynamics, dutch_inflation, euro_real_policy_rate, euro_yield_curve, nl_vs_euro_area,
    real_long_rates, taylor_vs_ecb,
)

TAYLOR_NEUTRAL, TAYLOR_GAP = "0.5", "0"  # the Macro page's illustrative defaults, listed as assumptions on the memo


@dataclass(frozen=True)
class MemoLine:
    label: str
    figure: Tagged[Decimal]
    period: str  # the month, quarter or year the figure is for; "" when missing


@dataclass(frozen=True)
class MacroMemo:
    as_of: date
    messages: list[str]  # the answer first: at most three sentences
    lines: list[MemoLine]
    assumptions: list[str]
    sources: list[str]  # the data publishers behind every figure, calculated ones included, each once


def _pct(x: Decimal) -> str:
    return f"{x * 100:.1f}%"


def _pp(x: Decimal) -> str:
    return f"{abs(x) * 100:.1f} pp"


def _missing(reason: str) -> Tagged:
    return Tagged(None, Provenance.CALCULATED, missing_reason=reason)


def _try(fn):
    try:
        return fn(), None
    except LookupError as e:
        return None, str(e)


def macro_memo(session: Session, today: date) -> MacroMemo:
    lines: list[MemoLine] = []
    messages: list[str] = []

    # 1. inflation: same measure (HICP) for NL and the euro area, and against the ECB's target
    comps, why = _try(lambda: nl_vs_euro_area(session))
    by_name = {c.indicator: c for c in comps or []}
    hicp = next((c for c in comps or [] if c.indicator.startswith("Inflation")), None)
    for c in comps or []:
        period = f"{c.period:%b %Y}" if c.period else ""
        lines.append(MemoLine(f"{c.indicator}, Netherlands", c.nl, period))
        lines.append(MemoLine(f"{c.indicator}, euro area", c.euro_area, period))
    if hicp and hicp.nl.value is not None and hicp.gap.value is not None:
        side = "above" if hicp.gap.value > 0 else "below" if hicp.gap.value < 0 else "level with"
        target = "above" if hicp.nl.value > ECB_TARGET else "at or below"
        messages.append(f"Dutch inflation was {_pct(hicp.nl.value)} in {hicp.period:%B %Y} (HICP), "
                        f"{_pp(hicp.gap.value) + ' ' if side != 'level with' else ''}{side} the euro area's "
                        f"{_pct(hicp.euro_area.value)} and {target} the ECB's 2% target.")
    elif why:
        lines.append(MemoLine("Inflation, Netherlands vs euro area", _missing(why), ""))
    cpi, why = _try(lambda: dutch_inflation(session, months=1))
    if cpi:
        m = cpi.months[0]
        lines.append(MemoLine("CPI inflation, Netherlands (CBS)", m.published, f"{m.month:%b %Y}"))

    # 2. the ECB's stance: in real terms, and against a Taylor rule on core inflation
    real_policy = euro_real_policy_rate(session, today)
    lines += [MemoLine("ECB deposit facility rate", real_policy.policy_rate, f"{today:%d %b %Y}"),
              MemoLine("Real ECB policy rate (deflated by SPF expectations)", real_policy.real_rate, f"{today:%d %b %Y}")]
    taylor, why = _try(lambda: taylor_vs_ecb(session, today, TAYLOR_NEUTRAL, TAYLOR_GAP, measure="core"))
    if taylor:
        lines += [MemoLine("Taylor rule rate (core HICP)", taylor.rule_rate, f"{taylor.month:%b %Y}"),
                  MemoLine("Deposit rate minus Taylor rule", taylor.actual_minus_rule, f"{taylor.month:%b %Y}")]
    else:
        lines.append(MemoLine("Taylor rule rate (core HICP)", _missing(why), ""))
    if real_policy.real_rate.value is not None:
        stance = "positive" if real_policy.real_rate.value > 0 else "negative"
        tail = ""
        if taylor and taylor.actual_minus_rule.value is not None:
            d = taylor.actual_minus_rule.value
            tail = (f", {_pp(d)} {'looser' if d < 0 else 'tighter'} than a simple Taylor rule on core inflation"
                    if d != 0 else ", in line with a simple Taylor rule on core inflation")
        messages.append(f"The ECB deposit rate of {_pct(real_policy.policy_rate.value)} is {stance} in real terms "
                        f"({_pct(real_policy.real_rate.value)}){tail}.")

    # 3. long rates: real 10y on the market's breakeven, and the curve's slope
    long, why = _try(lambda: real_long_rates(session, today, "market"))
    if long:
        period = f"{long.month:%b %Y}"
        lines += [MemoLine("10y government yield, Netherlands", long.nl_nominal, period),
                  MemoLine("10y government yield, euro area", long.euro_area_nominal, period),
                  MemoLine("Breakeven inflation (inflation-linked Bund)", long.expected_inflation, period),
                  MemoLine("Real 10y yield, Netherlands", long.nl_real, period)]
        spread = long.nl_nominal.value - long.euro_area_nominal.value
        messages.append(f"The Dutch 10-year yield is {_pct(long.nl_nominal.value)}, {_pct(long.nl_real.value)} after "
                        f"the market's {_pct(long.expected_inflation.value)} breakeven inflation, and "
                        f"{_pp(spread)} {'below' if spread < 0 else 'above'} the euro area average.")
    else:
        lines.append(MemoLine("Real 10y yield, Netherlands", _missing(why), ""))
    curve, why = _try(lambda: euro_yield_curve(session, today))
    lines.append(MemoLine("Euro AAA curve slope, 10y minus 2y", curve.latest.slope_10y_2y if curve else _missing(why),
                          f"{curve.latest.curve_date:%d %b %Y}" if curve else ""))

    # 4. public finances
    debt, why = _try(lambda: debt_dynamics(session, "NL"))
    if debt:
        lines += [MemoLine("Government debt, Netherlands (% of GDP)", debt.debt_ratio, str(debt.latest_year)),
                  MemoLine("Primary balance that keeps debt stable (% of GDP)", debt.stabilising_balance, str(debt.latest_year))]
    else:
        lines.append(MemoLine("Government debt, Netherlands (% of GDP)", _missing(why), ""))

    assumptions = [
        f"Taylor rule: r* {TAYLOR_NEUTRAL}%, output gap {TAYLOR_GAP}%, weights 0.5 and 0.5 (Taylor 1993), on core HICP; "
        "illustrative inputs, not estimates.",
        "Expected inflation for the real 10y yield: breakeven from the inflation-linked Bund 2033 (inflation "
        "compensation incl. risk and liquidity premia, about six years ahead, euro area).",
        "Real policy rate: deposit rate deflated by the ECB SPF forecast for next year.",
        "Debt-stabilising balance: next year's r and g held at the latest observed values.",
    ]
    if not by_name:
        assumptions.append("Eurostat comparison not loaded: run python -m financelab.ingestion.eurostat.")

    sources = [l.figure.source.split(", euro area")[0] for l in lines
               if l.figure.value is not None and l.figure.provenance == Provenance.SOURCED and l.figure.source]
    if real_policy.real_rate.value is not None:
        sources.append(SPF_SOURCE)
    if long:
        sources += [LINKER_SOURCE, bund_source(6).replace(", 6 years residual maturity", "")]
    if debt:
        sources.append(debt.sources)
    return MacroMemo(today, messages[:3], lines, assumptions, list(dict.fromkeys(sources)))
