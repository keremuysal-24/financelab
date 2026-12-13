"""Spending analyzer: parse an uploaded CAMT.053 statement or ABN AMRO .xls export in memory, categorise, summarise. No formulas here.

Nothing is stored: a bank statement is personal data, so it lives only for the length of one request.
"""

import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from xml.etree.ElementTree import ParseError

from xlrd import XLRDError

from financelab.core.spending import (
    NOT_SPENDING, OTHER, BudgetLine, Group, LargePayment, MonthGroups, group_month, MonthSummary, OWN_TRANSFERS, Payee,
    Recurring, Suggestion, Transaction, uncategorised_payees, Rule, budget_vs_actual, categorise, classify,
    large_payments, monthly_summary, recurring, suggest_categories,
)
from financelab.core.values import Money, Provenance, Tagged
from financelab.ingestion.abn_xls import parse_abn_xls
from financelab.ingestion.camt import parse_camt053
from financelab.services.parsing import number

RULES_FILE = Path(__file__).parent / "data" / "spending_rules.json"
MAX_STATEMENT_BYTES = 5_000_000  # a year of a busy current account is well under 1 MB


def default_groups() -> list[Group]:
    return [Group(name, kind, tuple(cats)) for name, kind, cats in json.loads(RULES_FILE.read_text("utf-8"))["groups"]]


def default_rules() -> list[Rule]:
    return [Rule(category, pattern) for category, pattern in json.loads(RULES_FILE.read_text("utf-8"))["rules"]]


@dataclass(frozen=True)
class MonthReport:
    summary: MonthSummary
    budget: list[BudgetLine]  # empty when no budgets were given
    groups: MonthGroups  # the categories rolled up into about 8 groups, fixed vs variable


@dataclass(frozen=True)
class SpendingReport:
    transactions: int
    currency: str
    months: list[MonthReport]  # oldest first
    recurring: list[Recurring]
    uncategorised: int  # outgoing transactions no rule matched: candidates for a new rule
    uncategorised_payees: list[Payee]  # the same, grouped by payee, the largest total first
    categorised_share: Tagged[Decimal]  # share of money spent that some rule categorised
    categories: list[str]  # every category the rules in use know, in rule order
    groups: list[str]  # the group names, which a budget may also name
    suggestions: dict[str, Suggestion]  # uncategorised payee pattern -> a suggested category (ESTIMATED)
    large_payment_fence: Tagged[Money]  # payments above this are far above your usual size
    large_payments: list[LargePayment]  # one-off payments above the fence, largest first


XLS_MAGIC = b"\xd0\xcf\x11\xe0"  # the first bytes of every old-format (.xls) Office file


def load_statement(data: bytes, own_accounts: list[str] | None = None, user_rules: list[Rule] | None = None,
                   rules: list[Rule] | None = None) -> tuple[list[Transaction], list[Rule]]:
    """Parse the file and build the rule list: (transactions, rules). Shared by the report and the Excel export.

    data: a CAMT.053 statement (XML) or an ABN AMRO export (.xls), told apart by the file's first bytes.
    Raises ValueError with a readable reason on a file that is too big, unreadable, or in another layout.
    own_accounts: names on your other accounts (e.g. your own name); payments to or from them are own transfers.
    An .xls export names its own accounts itself, so transfers between them are found without this.
    """
    own = [a.strip() for a in own_accounts or [] if a.strip()]
    if any(len(a) < 3 for a in own):
        raise ValueError("an own-account name needs at least 3 characters, or it would match unrelated payments")
    if len(data) > MAX_STATEMENT_BYTES:
        raise ValueError(f"the file is {len(data):,} bytes; the limit is {MAX_STATEMENT_BYTES:,}")
    if data.startswith(XLS_MAGIC):
        try:
            transactions, file_accounts = parse_abn_xls(data)
        except XLRDError as e:
            raise ValueError(f"unreadable .xls file: {e}") from None
        own += file_accounts
    else:
        try:
            transactions = parse_camt053(data)
        except ParseError:
            raise ValueError("not an XML or .xls file: download CAMT.053 (XML) or, at ABN AMRO, XLS") from None
    if not transactions:
        raise ValueError("no booked entries found: is this a statement with transactions?")
    for r in user_rules or []:
        if len(r.pattern.strip()) < 3 or not r.category.strip():
            raise ValueError(f"rule {r.category!r} / {r.pattern!r}: needs a category and a pattern of at least 3 characters")
    # first match wins: own accounts, then your rules, then the defaults
    return transactions, [Rule(OWN_TRANSFERS, a) for a in own] + list(user_rules or []) + (default_rules() if rules is None else rules)


def analyze_statement(data: bytes, budgets_text: dict[str, str] | None = None,
                      rules: list[Rule] | None = None, own_accounts: list[str] | None = None,
                      user_rules: list[Rule] | None = None) -> SpendingReport:
    """The whole report for one uploaded file; see load_statement for the arguments and errors."""
    transactions, rules = load_statement(data, own_accounts, user_rules, rules)
    months = monthly_summary(transactions, rules)  # raises CurrencyMismatchError on mixed currencies
    currency = transactions[0].amount.currency
    budgets = {c.strip(): Money(number(f"Budget for {c}", v), currency)
               for c, v in (budgets_text or {}).items() if c.strip() and str(v).strip()}
    for b in budgets.values():
        if b.amount < 0:
            raise ValueError("a budget can't be negative")
    payees = uncategorised_payees(transactions, rules)
    spent = sum((-t.amount.amount for t in transactions
                 if t.amount.amount < 0 and categorise(t, rules) not in NOT_SPENDING), Decimal(0))
    share = (Tagged(1 - sum((p.total.amount for p in payees), Decimal(0)) / spent, Provenance.CALCULATED) if spent
             else Tagged(None, Provenance.CALCULATED, missing_reason="no money spent"))
    groups = default_groups()
    reports = []
    for i, m in enumerate(months):
        g = group_month(months, i, groups)
        reports.append(MonthReport(m, budget_vs_actual(m, budgets, g) if budgets else [], g))
    fence, large = large_payments(transactions, rules)
    return SpendingReport(len(transactions), currency, reports, recurring(transactions),
                          sum(p.payments for p in payees), payees, share, list(dict.fromkeys(r.category for r in rules)),
                          [g.name for g in groups] + [OTHER], suggest_categories(transactions, rules), fence, large)


@dataclass(frozen=True)
class Row:
    """One transaction as the Excel export lists it."""
    transaction: Transaction
    category: str
    role: str  # spending, income or own
    group: str  # the spending group; empty for income and own transfers
    kind: str  # fixed or variable; empty for income and own transfers


def statement_rows(data: bytes, own_accounts: list[str] | None = None,
                   user_rules: list[Rule] | None = None) -> tuple[SpendingReport, list[Row]]:
    """The report plus every transaction with its category, role and group, oldest first: the Excel export's input."""
    report = analyze_statement(data, own_accounts=own_accounts, user_rules=user_rules)
    transactions, rules = load_statement(data, own_accounts, user_rules)
    owner = {c: g for g in default_groups() for c in g.categories}
    rows = []
    for t, category, role in sorted(classify(transactions, rules), key=lambda r: r[0].booked):
        g = owner.get(category)
        group, kind = ((g.name, g.kind) if g else (OTHER, "variable")) if role == "spending" else ("", "")
        rows.append(Row(t, category, role, group, kind))
    return report, rows


# --- opt-in KvK lookup for payees no rule or suggestion covers ------------------------------------------------

SBI_FILE = Path(__file__).parent / "data" / "sbi_categories.json"
MAX_LOOKUPS = 20  # KvK charges EUR 0.02 per company profile: at most EUR 0.40 per click


def suggest_with_kvk(names: list[str], key: str | None) -> dict[str, Suggestion]:
    """Look each name up in the KvK register and map the main SBI activity to a category. Raises ValueError."""
    from urllib.error import HTTPError, URLError

    from financelab.core.spending import category_for_sbi, payee_key
    from financelab.providers.kvk import find_company, sbi_activities

    if not key:
        raise ValueError("set KVK_API_KEY in .env (a KvK API subscription: EUR 6.40 a month, EUR 0.02 per company)")
    mapping = json.loads(SBI_FILE.read_text("utf-8"))["map"]
    out = {}
    for name in [n for n in names if len(payee_key(n)) >= 3][:MAX_LOOKUPS]:
        try:
            number = find_company(payee_key(name), key)
            acts = sbi_activities(number, key) if number else []
        except HTTPError as e:
            if e.code in (401, 403):
                raise ValueError("KvK refused the API key (KVK_API_KEY)") from None
            continue  # 404 and the like: no profile for this name
        except URLError:
            raise ValueError("can't reach the KvK API: check the internet connection") from None
        for code, description, _ in acts:
            if category := category_for_sbi(code, mapping):
                out[name] = Suggestion(category, f"KvK {number}: SBI {code} {description}".strip())
                break
    return out
