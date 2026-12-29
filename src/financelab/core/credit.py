"""Credit analysis: can a company carry its debt, and how far can EBITDA fall before a covenant breaks? Pure functions.

Leverage = net debt / EBITDA.  Cover = EBITDA (or EBIT) / interest expense.
A covenant is a loan term: leverage may not exceed a maximum, cover may not drop below a minimum.
Headroom = the fall in EBITDA that takes the ratio exactly to its limit, net debt and interest unchanged:
  leverage: EBITDA floor = net debt / maximum;       cover: EBITDA floor = minimum x interest
  headroom = 1 - EBITDA floor / EBITDA               (negative = already in breach)
Room for more debt = maximum x EBITDA - net debt.
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from financelab.core.values import CurrencyMismatchError, Money, Provenance, Tagged


class Status(StrEnum):
    OK = "ok"
    BREACH = "breach"
    NOT_APPLICABLE = "not applicable"  # net cash, or no interest to pay
    UNKNOWN = "unknown"  # an input is missing


@dataclass(frozen=True)
class CovenantTest:
    status: Status
    ebitda_floor: Tagged[Money]  # the EBITDA at which the covenant is exactly met
    headroom: Tagged[Decimal]


def _missing(reason: str) -> Tagged:
    return Tagged(None, Provenance.CALCULATED, missing_reason=reason)


def _gap(**inputs: Tagged[Money]) -> str | None:
    """Why an input is missing, or None. Raises on a currency mix."""
    for name, t in inputs.items():
        if t.value is None:
            return f"{name.replace('_', ' ')} missing: {t.missing_reason}"
    if len({t.value.currency for t in inputs.values()}) > 1:
        raise CurrencyMismatchError("credit ratios need every amount in one currency")
    return None


def leverage(net_debt: Tagged[Money], ebitda: Tagged[Money]) -> Tagged[Decimal]:
    """Net debt / EBITDA. Negative when the company holds net cash."""
    if gap := _gap(net_debt=net_debt, EBITDA=ebitda):
        return _missing(gap)
    if ebitda.value.amount <= 0:
        return _missing("EBITDA is not positive, so the multiple is meaningless")
    return Tagged(net_debt.value.amount / ebitda.value.amount, Provenance.CALCULATED, source="net debt / EBITDA")


def cover(earnings: Tagged[Money], interest: Tagged[Money]) -> Tagged[Decimal]:
    """Earnings (EBITDA or EBIT) / interest expense: how many times over the interest is earned."""
    if gap := _gap(earnings=earnings, interest=interest):
        return _missing(gap)
    if interest.value.amount <= 0:
        return _missing("no interest expense to cover")
    return Tagged(earnings.value.amount / interest.value.amount, Provenance.CALCULATED, source="earnings / interest expense")


def _test(floor: Money, ebitda: Money) -> CovenantTest:
    tagged = Tagged(floor, Provenance.CALCULATED)
    if ebitda.amount <= 0:
        return CovenantTest(Status.BREACH, tagged, _missing("EBITDA is not positive, so there is no headroom left"))
    headroom = 1 - floor.amount / ebitda.amount
    return CovenantTest(Status.BREACH if headroom < 0 else Status.OK, tagged, Tagged(headroom, Provenance.CALCULATED))


def _no_test(status: Status, reason: str) -> CovenantTest:
    return CovenantTest(status, _missing(reason), _missing(reason))


def leverage_covenant(net_debt: Tagged[Money], ebitda: Tagged[Money], maximum: Decimal) -> CovenantTest:
    """Test net debt / EBITDA <= maximum. `maximum` must be above 0."""
    if gap := _gap(net_debt=net_debt, EBITDA=ebitda):
        return _no_test(Status.UNKNOWN, gap)
    if net_debt.value.amount <= 0:
        return _no_test(Status.NOT_APPLICABLE, "net cash: there is no net debt to test")
    return _test(Money(net_debt.value.amount / maximum, net_debt.value.currency), ebitda.value)


def cover_covenant(ebitda: Tagged[Money], interest: Tagged[Money], minimum: Decimal) -> CovenantTest:
    """Test EBITDA / interest >= minimum. `minimum` must be above 0."""
    if gap := _gap(EBITDA=ebitda, interest=interest):
        return _no_test(Status.UNKNOWN, gap)
    if interest.value.amount <= 0:
        return _no_test(Status.NOT_APPLICABLE, "no interest expense to cover")
    return _test(Money(minimum * interest.value.amount, interest.value.currency), ebitda.value)


def tighter(leverage_test: CovenantTest, cover_test: CovenantTest) -> str | None:
    """"leverage" or "cover": the one that breaks first, i.e. the higher EBITDA floor.
    None when they tie, when neither applies, or when one is unknown (it could be the tighter one)."""
    tests = {"leverage": leverage_test, "cover": cover_test}
    if any(t.status is Status.UNKNOWN for t in tests.values()):
        return None
    floors = {name: t.ebitda_floor.value.amount for name, t in tests.items() if t.ebitda_floor.value is not None}
    if not floors or len(floors) == 2 and floors["leverage"] == floors["cover"]:
        return None
    return max(floors, key=floors.get)


def debt_room(net_debt: Tagged[Money], ebitda: Tagged[Money], maximum: Decimal) -> Tagged[Money]:
    """Extra net debt the leverage covenant allows at today's EBITDA; negative = debt to repay to comply."""
    if gap := _gap(net_debt=net_debt, EBITDA=ebitda):
        return _missing(gap)
    if ebitda.value.amount <= 0:
        return _missing("EBITDA is not positive")
    return Tagged(Money(maximum * ebitda.value.amount, ebitda.value.currency) - net_debt.value, Provenance.CALCULATED)
