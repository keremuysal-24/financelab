"""Personal spending: categorise bank transactions, sum them per month, and find recurring payments.

Pure code only: no I/O, DB, network or UI. Parsing a bank export lives in ingestion/camt.py.

Savings rate = (income - spending) / income, per month. It is missing when the month has no income
(dividing by zero would invent a number). Transfers between your own accounts count as income or
spending here, because one statement can't see the other account: add a rule that tags them
"Own transfers" and read the totals without that category.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from financelab.core.values import CurrencyMismatchError, Money, Provenance, Tagged

UNCATEGORISED = "Uncategorised"
RECURRING_MONTHS = 3  # the same payee and amount in at least 3 different months looks like a subscription


@dataclass(frozen=True)
class Transaction:
    booked: date
    amount: Money  # signed: negative is money out, positive is money in
    counterparty: str
    description: str


@dataclass(frozen=True)
class Rule:
    category: str
    pattern: str  # matched case-insensitively against the counterparty and the description


@dataclass(frozen=True)
class MonthSummary:
    month: date  # first day of the month
    income: Money
    spending: Money  # a positive number: the money that went out
    net: Money
    savings_rate: Tagged[Decimal]
    by_category: dict[str, Money]  # spending per category, positive, largest first


@dataclass(frozen=True)
class Recurring:
    counterparty: str
    amount: Money  # positive: what goes out each time
    months: int
    last: date


def categorise(t: Transaction, rules: list[Rule]) -> str:
    """The first rule whose pattern appears in the counterparty or description wins; order matters."""
    text = f"{t.counterparty} {t.description}".casefold()
    return next((r.category for r in rules if r.pattern.casefold() in text), UNCATEGORISED)


def _currency(transactions: list[Transaction]) -> str:
    currencies = {t.amount.currency for t in transactions}
    if len(currencies) > 1:
        raise CurrencyMismatchError(f"transactions in {sorted(currencies)}: convert explicitly first")
    return currencies.pop()


def monthly_summary(transactions: list[Transaction], rules: list[Rule]) -> list[MonthSummary]:
    """One summary per calendar month that has transactions, oldest first."""
    if not transactions:
        return []
    ccy = _currency(transactions)
    zero = Money(Decimal(0), ccy)
    months: dict[date, list[Transaction]] = defaultdict(list)
    for t in transactions:
        months[t.booked.replace(day=1)].append(t)

    out = []
    for month in sorted(months):
        income, spending, by_cat = zero, zero, defaultdict(lambda: zero)
        for t in months[month]:
            if t.amount.amount > 0:
                income += t.amount
            else:
                out_ = Money(-t.amount.amount, ccy)
                spending += out_
                by_cat[categorise(t, rules)] += out_
        net = income - spending
        rate = (
            Tagged(net.amount / income.amount, Provenance.CALCULATED)
            if income.amount > 0
            else Tagged(None, Provenance.CALCULATED, missing_reason="no income this month")
        )
        ranked = dict(sorted(by_cat.items(), key=lambda kv: kv[1].amount, reverse=True))
        out.append(MonthSummary(month, income, spending, net, rate, ranked))
    return out


def recurring(transactions: list[Transaction]) -> list[Recurring]:
    """Payments to the same counterparty for the same amount in at least RECURRING_MONTHS months.

    These are the subscriptions and standing orders worth a second look. A price change splits a
    subscription into two groups, so one that rose mid-year may drop below the threshold.
    """
    seen: dict[tuple[str, Money], set[date]] = defaultdict(set)
    for t in transactions:
        if t.amount.amount < 0 and t.counterparty:
            key = (t.counterparty.strip().casefold(), Money(-t.amount.amount, t.amount.currency))
            seen[key].add(t.booked)
    names = {t.counterparty.strip().casefold(): t.counterparty.strip() for t in transactions}
    found = [
        Recurring(names[name], amount, len({d.replace(day=1) for d in days}), max(days))
        for (name, amount), days in seen.items()
        if len({d.replace(day=1) for d in days}) >= RECURRING_MONTHS
    ]
    return sorted(found, key=lambda r: r.amount.amount, reverse=True)


@dataclass(frozen=True)
class BudgetLine:
    category: str
    budget: Money  # what the user plans to spend per month (an ASSUMPTION)
    actual: Money  # what went out that month (CALCULATED)
    remaining: Money  # budget - actual: negative means over budget


def budget_vs_actual(month: MonthSummary, budgets: dict[str, Money]) -> list[BudgetLine]:
    """One line per budgeted category, in the budgets' order; a category with no spending this month has actual 0.

    Here 0 is a real value (nothing went out), not a gap: the month's transactions were all read.
    """
    out = []
    for category, budget in budgets.items():
        actual = month.by_category.get(category, Money(Decimal(0), budget.currency))
        out.append(BudgetLine(category, budget, actual, budget - actual))  # raises CurrencyMismatchError
    return out
