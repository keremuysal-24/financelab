"""Base / bull / bear: the company DCF re-run with starting growth and EBIT margin shifted up and down.

The base case is the valuation as the user has set it up. Bull adds the shifts to its starting growth and
EBIT margin, bear subtracts them; every other input stays. The shifts are the user's assumption.
"""

from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from financelab.core.values import Money, Provenance, Tagged
from financelab.services.company_valuation import CompanyValuation, Overrides, value_company


@dataclass(frozen=True)
class Scenario:
    name: str  # bear, base or bull
    start_growth: Tagged[Decimal]
    ebit_margin: Tagged[Decimal]
    value_per_share: Tagged[Money]
    upside: Tagged[Decimal]  # value per share / price - 1


def _scenario(name: str, v: CompanyValuation, growth: Tagged[Decimal], margin: Tagged[Decimal]) -> Scenario:
    d = v.dcf
    per_share = Tagged(d.value.value_per_share, d.provenance) if d.value else Tagged(None, d.provenance, missing_reason=d.missing_reason)
    return Scenario(name, growth, margin, per_share, v.upside)


def dcf_scenarios(session: Session, ticker: str, ov: Overrides, today: date,
                  growth_shift: Decimal, margin_shift: Decimal) -> list[Scenario]:
    """Bear, base and bull, in that order. Shifts are fractions (0.02 = 2 percentage points)."""
    base = value_company(session, ticker, ov, today)
    g, m = base.drivers.start_growth, base.drivers.ebit_margin
    cases = []
    for name, sign in (("bear", -1), ("bull", 1)):
        if g.value is None or m.value is None:
            gap = Tagged(None, Provenance.CALCULATED, missing_reason="the base case has no starting growth or EBIT margin to shift")
            cases.append(Scenario(name, gap, gap, gap, gap))
            continue
        g2 = Tagged(g.value + sign * growth_shift, Provenance.ASSUMPTION, source="base case + your shift")
        m2 = Tagged(m.value + sign * margin_shift, Provenance.ASSUMPTION, source="base case + your shift")
        cases.append(_scenario(name, value_company(session, ticker, replace(ov, start_growth=g2.value, ebit_margin=m2.value), today), g2, m2))
    return [cases[0], _scenario("base", base, g, m), cases[1]]
