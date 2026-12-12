"""Personal spending: categorise bank transactions, sum them per month, and find recurring payments.

Pure code only: no I/O, DB, network or UI. Parsing a bank export lives in ingestion/camt.py.

Savings rate = (income - spending) / income, per month. It is missing when the month has no income
(dividing by zero would invent a number).

Two kinds of money are not income or spending:
- Own transfers (category OWN_TRANSFERS, e.g. to your savings account) are left out of both totals and
  reported on their own. One statement can't see the other account, so a rule has to name it.
- Refunds: a credit from a counterparty you also paid in these transactions is money back, netted against
  that category's spending. A refund for a purchase outside the file can't be recognised and counts as income.
"""

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from financelab.core.values import CurrencyMismatchError, Money, Provenance, Tagged

UNCATEGORISED = "Uncategorised"
OWN_TRANSFERS = "Own transfers"
INVESTMENTS = "Investments"  # buying investments is saving, not spending: left out like own transfers
NOT_SPENDING = (OWN_TRANSFERS, INVESTMENTS)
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
    pattern: str  # a whole word or phrase, matched case-insensitively in the counterparty and the description


@dataclass(frozen=True)
class MonthSummary:
    month: date  # first day of the month
    income: Money
    spending: Money  # a positive number: the money that went out, less refunds
    net: Money
    own_transfers: Money  # net moved to your own accounts or investments (negative: net moved in); in neither total
    savings_rate: Tagged[Decimal]
    by_category: dict[str, Money]  # spending per category net of refunds, largest first (negative: net refund)


@dataclass(frozen=True)
class Recurring:
    counterparty: str
    amount: Money  # positive: what goes out each time
    months: int
    last: date


def categorise(t: Transaction, rules: list[Rule]) -> str:
    """The first rule whose pattern appears as whole words in the counterparty or description wins; order matters.

    Whole words: "duo" matches "DUO Aflossing" but not "Duopoly"; "ah to go" matches "BCK*AH to go 5869".
    """
    text = f"{t.counterparty} {t.description}".casefold()
    return next((r.category for r in rules if _word(r.pattern).search(text)), UNCATEGORISED)


def _word(pattern: str) -> re.Pattern:
    return re.compile(rf"(?<!\w){re.escape(pattern.strip().casefold())}(?!\w)")  # re caches compiled patterns


def _party(t: Transaction) -> str:
    return t.counterparty.strip().casefold()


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

    paid = {_party(t) for t in transactions if t.amount.amount < 0 and _party(t)}

    out = []
    for month in sorted(months):
        income, spending, own, by_cat = zero, zero, zero, defaultdict(lambda: zero)
        for t in months[month]:
            category = categorise(t, rules)
            out_ = Money(-t.amount.amount, ccy)  # positive for money out, negative for money in
            if category in NOT_SPENDING:
                own += out_
            elif t.amount.amount < 0 or _party(t) in paid:  # spending, or a refund that reduces it
                spending += out_
                by_cat[category] += out_
            else:
                income += t.amount
        net = income - spending
        rate = (
            Tagged(net.amount / income.amount, Provenance.CALCULATED)
            if income.amount > 0
            else Tagged(None, Provenance.CALCULATED, missing_reason="no income this month")
        )
        ranked = dict(sorted(by_cat.items(), key=lambda kv: kv[1].amount, reverse=True))
        out.append(MonthSummary(month, income, spending, net, own, rate, ranked))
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


@dataclass(frozen=True)
class Payee:
    name: str  # as it first appeared, e.g. "Kruidvat 2623"
    pattern: str  # the key all its branches share, e.g. "kruidvat": a ready-made rule pattern
    payments: int
    total: Money  # positive: what went out


def payee_key(name: str) -> str:
    """One key for every branch of a shop: drop a card processor's prefix ("BCK*"), the store number and what follows it
    (4+ digits), and a city after a backslash."""
    name = re.sub(r"^[\w&.]{1,6}\*\s*", "", name.split("\\")[0])
    words = []
    for w in name.split():
        if sum(c.isdigit() for c in w) >= 4:
            break
        words.append(w)
    return " ".join(words).casefold()


def uncategorised_payees(transactions: list[Transaction], rules: list[Rule]) -> list[Payee]:
    """Outgoing payments no rule matched, grouped by payee_key, the largest total first: the rules worth adding next."""
    groups: dict[str, list[Transaction]] = defaultdict(list)
    for t in transactions:
        if t.amount.amount < 0 and categorise(t, rules) == UNCATEGORISED:
            groups[payee_key(t.counterparty) or _first_words(t.description)].append(t)
    out = [Payee(ts[0].counterparty or _first_words(ts[0].description), key, len(ts),
                 Money(-sum(t.amount.amount for t in ts), ts[0].amount.currency)) for key, ts in groups.items()]
    return sorted(out, key=lambda p: p.total.amount, reverse=True)


def _first_words(description: str) -> str:
    return " ".join(description.split()[:4]).casefold()  # whole words, so a rule made from it can match
