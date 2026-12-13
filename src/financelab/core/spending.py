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
from collections import Counter, defaultdict
from statistics import quantiles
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


SPENDING, INCOME, OWN = "spending", "income", "own"  # the role of each transaction


def classify(transactions: list[Transaction], rules: list[Rule]) -> list[tuple[Transaction, str, str]]:
    """(transaction, category, role) for each transaction. Role: own (own transfers and investments), spending (money out,
    or a refund from someone you also paid in these transactions) or income (any other money in)."""
    paid = {_party(t) for t in transactions if t.amount.amount < 0 and _party(t)}
    out = []
    for t in transactions:
        category = categorise(t, rules)
        role = OWN if category in NOT_SPENDING else SPENDING if t.amount.amount < 0 or _party(t) in paid else INCOME
        out.append((t, category, role))
    return out


def monthly_summary(transactions: list[Transaction], rules: list[Rule]) -> list[MonthSummary]:
    """One summary per calendar month that has transactions, oldest first."""
    if not transactions:
        return []
    ccy = _currency(transactions)
    zero = Money(Decimal(0), ccy)
    months: dict[date, list[tuple[Transaction, str, str]]] = defaultdict(list)
    for row in classify(transactions, rules):
        months[row[0].booked.replace(day=1)].append(row)

    out = []
    for month in sorted(months):
        income, spending, own, by_cat = zero, zero, zero, defaultdict(lambda: zero)
        for t, category, role in months[month]:
            out_ = Money(-t.amount.amount, ccy)  # positive for money out, negative for money in
            if role == OWN:
                own += out_
            elif role == SPENDING:  # spending, or a refund that reduces it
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


def budget_vs_actual(month: MonthSummary, budgets: dict[str, Money], groups: "MonthGroups | None" = None) -> list[BudgetLine]:
    """One line per budget, in the budgets' order. A budget names a category or a group (e.g. "Eating & going out");
    a category name wins. One with no spending this month has actual 0.

    Here 0 is a real value (nothing went out), not a gap: the month's transactions were all read.
    """
    by_group = {g.group: g.amount for g in groups.groups} if groups else {}
    out = []
    for category, budget in budgets.items():
        actual = month.by_category.get(category) or by_group.get(category) or Money(Decimal(0), budget.currency)
        out.append(BudgetLine(category, budget, actual, budget - actual))  # raises CurrencyMismatchError
    return out


@dataclass(frozen=True)
class Payee:
    name: str  # as it first appeared, e.g. "Kruidvat 2623"
    pattern: str  # the key all its branches share, e.g. "kruidvat", or a direct debit's creditor ID: a ready-made rule pattern
    payments: int
    total: Money  # positive: what went out


# A SEPA direct debit names the company collecting it by a creditor ID (Incassant ID), e.g. NL98ZZZ999999999999.
# It stays the same when the name text changes, so it makes the most reliable rule.
_CREDITOR = re.compile(r"(?:Incassant(?:\s*ID)?:\s*|/CSID/)([A-Z]{2}\d{2}[A-Z0-9]{3}[A-Z0-9]{1,28})", re.IGNORECASE)


def creditor_id(description: str) -> str | None:
    m = _CREDITOR.search(description)
    return m.group(1).casefold() if m else None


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


def _uncategorised_groups(transactions: list[Transaction], rules: list[Rule]) -> dict[str, list[Transaction]]:
    groups: dict[str, list[Transaction]] = defaultdict(list)
    for t in transactions:
        if t.amount.amount < 0 and categorise(t, rules) == UNCATEGORISED:
            groups[creditor_id(t.description) or payee_key(t.counterparty) or _first_words(t.description)].append(t)
    return groups


def uncategorised_payees(transactions: list[Transaction], rules: list[Rule]) -> list[Payee]:
    """Outgoing payments no rule matched, grouped by creditor ID or payee_key, the largest total first: the rules worth adding next."""
    groups = _uncategorised_groups(transactions, rules)
    out = [Payee(ts[0].counterparty or _first_words(ts[0].description), key, len(ts),
                 Money(-sum(t.amount.amount for t in ts), ts[0].amount.currency)) for key, ts in groups.items()]
    return sorted(out, key=lambda p: p.total.amount, reverse=True)


def _first_words(description: str) -> str:
    return " ".join(description.split()[:4]).casefold()  # whole words, so a rule made from it can match


OTHER = "Other"  # the group for Uncategorised, Cash and any category no group lists


@dataclass(frozen=True)
class Group:
    name: str
    kind: str  # "fixed" (rent, insurance: hard to change this month) or "variable" (groceries, going out)
    categories: tuple[str, ...]


@dataclass(frozen=True)
class GroupLine:
    group: str
    kind: str
    amount: Money  # this month's spending in the group, net of refunds
    share: Tagged[Decimal]  # of the month's spending
    average_3m: Tagged[Money]  # the 3 months before this one
    change: Tagged[Money]  # amount - average_3m
    categories: dict[str, Money]  # the detail underneath, largest first


@dataclass(frozen=True)
class MonthGroups:
    groups: list[GroupLine]  # largest first; their amounts add up to the month's spending
    fixed: Money
    variable: Money
    fixed_share: Tagged[Decimal]


def _group_totals(month: MonthSummary, groups: list[Group]) -> dict[str, tuple[str, dict[str, Money]]]:
    """group -> (kind, {category: amount}); a category no group lists goes to Other."""
    owner = {c: g for g in groups for c in g.categories}
    out: dict[str, tuple[str, dict[str, Money]]] = {}
    for category, amount in month.by_category.items():
        g = owner.get(category)
        name, kind = (g.name, g.kind) if g else (OTHER, "variable")
        out.setdefault(name, (kind, {}))[1][category] = amount
    return out


def _previous(month: date, n: int) -> date:
    y, m = divmod(month.year * 12 + month.month - 1 - n, 12)
    return date(y, m + 1, 1)


def group_month(months: list[MonthSummary], i: int, groups: list[Group]) -> MonthGroups:
    """Roll months[i]'s categories up into groups, each with its share and its change against the 3 months before.

    The average needs the 3 calendar months right before to be in the file; otherwise it is missing, not 0.
    """
    month = months[i]
    ccy = month.spending.currency
    zero = Money(Decimal(0), ccy)
    totals = _group_totals(month, groups)
    earlier = months[max(0, i - 3):i]
    has_history = [m.month for m in earlier] == [_previous(month.month, n) for n in (3, 2, 1)]
    history = [_group_totals(m, groups) for m in earlier] if has_history else []
    names = set(totals) | {name for h in history for name in h}
    kinds = {g.name: g.kind for g in groups} | {OTHER: "variable"}

    lines = []
    for name in names:
        cats = totals.get(name, (kinds[name], {}))[1]
        amount = sum(cats.values(), zero)
        share = (Tagged(amount.amount / month.spending.amount, Provenance.CALCULATED) if month.spending.amount
                 else Tagged(None, Provenance.CALCULATED, missing_reason="no spending this month"))
        if has_history:
            avg = Money(sum((sum(h.get(name, ("", {}))[1].values(), zero).amount for h in history), Decimal(0)) / 3, ccy)
            average, change = Tagged(avg, Provenance.CALCULATED), Tagged(amount - avg, Provenance.CALCULATED)
        else:
            average = change = Tagged(None, Provenance.CALCULATED, missing_reason="fewer than 3 earlier months in the file")
        ranked = dict(sorted(cats.items(), key=lambda kv: kv[1].amount, reverse=True))
        lines.append(GroupLine(name, kinds[name], amount, share, average, change, ranked))
    lines.sort(key=lambda g: g.amount.amount, reverse=True)
    fixed = sum((g.amount for g in lines if g.kind == "fixed"), zero)
    fixed_share = (Tagged(fixed.amount / month.spending.amount, Provenance.CALCULATED) if month.spending.amount
                   else Tagged(None, Provenance.CALCULATED, missing_reason="no spending this month"))
    return MonthGroups(lines, fixed, month.spending - fixed, fixed_share)


# --- suggestions for uncategorised payees -----------------------------------------------------------------------

# Words too common in shop names to say anything about the shop (legal forms, articles, places).
_STOP = {"b.v.", "n.v.", "holding", "the", "and", "van", "het", "een", "voor", "shop", "store", "winkel", "nederland",
         "amsterdam", "rotterdam", "utrecht", "haag", "eindhoven", "groningen", "via", "betaling", "payment", "online"}
_PROCESSOR = re.compile(r"^([\w&.]{1,6})\*")
SUBSCRIPTIONS = "Subscriptions"


@dataclass(frozen=True)
class Suggestion:
    category: str
    reason: str  # why, in words the user can check
    provenance: Provenance = Provenance.ESTIMATED  # a guess until the user accepts it as a rule


def _tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[^\W\d_][\w&.'-]*", text.casefold()) if len(w) >= 4 and w not in _STOP}


def suggest_categories(transactions: list[Transaction], rules: list[Rule]) -> dict[str, Suggestion]:
    """A suggested category per uncategorised payee (keyed by its pattern), learned from the payments already labelled.

    Tried in order, the first that fires wins:
    1. shared word: the payee's name shares a word (4+ letters, not a legal form or city) with labelled payees,
       e.g. "Cafe Belgique" and a labelled "Cafe de Zwart": the category most of those payments have;
    2. recurring: the same amount in RECURRING_MONTHS+ different months looks like a subscription;
    3. same processor: paid through the same card processor (e.g. "CCV*") as 2+ labelled payments, 60%+ of them in one category.
    Payments to people rarely fire any of them: nothing in a bank line says what they were for.
    """
    words: dict[str, Counter] = defaultdict(Counter)
    processors: dict[str, Counter] = defaultdict(Counter)
    for t, category, role in classify(transactions, rules):
        if role != SPENDING or t.amount.amount >= 0 or category == UNCATEGORISED:
            continue
        for w in _tokens(payee_key(t.counterparty)):
            words[w][category] += 1
        if m := _PROCESSOR.match(t.counterparty.strip()):
            processors[m.group(1).casefold()][category] += 1

    out = {}
    for key, ts in _uncategorised_groups(transactions, rules).items():
        known = [(w, words[w].most_common(1)[0]) for w in sorted(_tokens(payee_key(ts[0].counterparty))) if w in words]
        if known:
            w, (category, n) = max(known, key=lambda k: k[1][1])
            out[key] = Suggestion(category, f'shares "{w}" with {n} labelled payment{"s" * (n != 1)} in {category}')
            continue
        by_amount: dict[Decimal, set[date]] = defaultdict(set)
        for t in ts:
            by_amount[t.amount.amount].add(t.booked.replace(day=1))
        months = max(len(v) for v in by_amount.values())
        if months >= RECURRING_MONTHS:
            out[key] = Suggestion(SUBSCRIPTIONS, f"the same amount in {months} different months")
            continue
        if (m := _PROCESSOR.match(ts[0].counterparty.strip())) and (c := processors.get(m.group(1).casefold())):
            category, n = c.most_common(1)[0]
            if n >= 2 and n / c.total() >= Decimal("0.6"):
                out[key] = Suggestion(category, f"paid through {m.group(1)}* like {n} labelled payments in {category}")
    return out


# --- large one-off payments ----------------------------------------------------------------------------------------

OUTLIER_MIN_PAYMENTS = 8  # with fewer payments the quartiles say little


@dataclass(frozen=True)
class LargePayment:
    booked: date
    counterparty: str
    amount: Money  # positive: what went out
    category: str


def large_payments(transactions: list[Transaction], rules: list[Rule]) -> tuple[Tagged[Money], list[LargePayment]]:
    """Payments far above your usual size: above Q3 x (Q3 / Q1)^3 (Tukey's "far out" fence, on a ratio scale).

    Q1 and Q3 are the 25th and 75th percentiles of all spending payment amounts (inclusive method). Spending sizes are
    skewed (many small coffees, a few big purchases), so the fence is set on ratios, not differences: the plain
    Q3 + 3 x IQR would flag every ordinary grocery run when most payments are a few euros. Recurring payments (rent)
    are left out: big but not one-off. Returns (fence, payments largest first); the fence is missing with fewer than
    OUTLIER_MIN_PAYMENTS spending payments.
    """
    rows = [(t, c) for t, c, role in classify(transactions, rules) if role == SPENDING and t.amount.amount < 0]
    if len(rows) < OUTLIER_MIN_PAYMENTS:
        return Tagged(None, Provenance.CALCULATED,
                      missing_reason=f"fewer than {OUTLIER_MIN_PAYMENTS} payments to compare with"), []
    ccy = rows[0][0].amount.currency
    q1, _, q3 = quantiles([-t.amount.amount for t, _ in rows], n=4, method="inclusive")
    fence = (q3 * (q3 / q1) ** 3).quantize(Decimal("0.01"))
    regular = {(r.counterparty.casefold(), r.amount.amount) for r in recurring(transactions)}
    found = [LargePayment(t.booked, t.counterparty, Money(-t.amount.amount, ccy), c) for t, c in rows
             if -t.amount.amount > fence and (t.counterparty.strip().casefold(), -t.amount.amount) not in regular]
    return Tagged(Money(fence, ccy), Provenance.CALCULATED), sorted(found, key=lambda p: p.amount.amount, reverse=True)


def category_for_sbi(code: str, mapping: dict[str, str]) -> str | None:
    """The category of the longest SBI prefix in mapping, e.g. "4711" (supermarket) -> Groceries; None if none matches."""
    digits = "".join(c for c in code if c.isdigit())
    return next((mapping[digits[:n]] for n in range(len(digits), 1, -1) if digits[:n] in mapping), None)
