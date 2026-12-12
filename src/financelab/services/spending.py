"""Spending analyzer: parse an uploaded CAMT.053 statement or ABN AMRO .xls export in memory, categorise, summarise. No formulas here.

Nothing is stored: a bank statement is personal data, so it lives only for the length of one request.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from xml.etree.ElementTree import ParseError

from xlrd import XLRDError

from financelab.core.spending import (
    BudgetLine, MonthSummary, OWN_TRANSFERS, Recurring, Rule, UNCATEGORISED, budget_vs_actual, categorise, monthly_summary, recurring,
)
from financelab.core.values import Money
from financelab.ingestion.abn_xls import parse_abn_xls
from financelab.ingestion.camt import parse_camt053
from financelab.services.parsing import number

RULES_FILE = Path(__file__).parent / "data" / "spending_rules.json"
MAX_STATEMENT_BYTES = 5_000_000  # a year of a busy current account is well under 1 MB


def default_rules() -> list[Rule]:
    return [Rule(category, pattern) for category, pattern in json.loads(RULES_FILE.read_text("utf-8"))["rules"]]


@dataclass(frozen=True)
class MonthReport:
    summary: MonthSummary
    budget: list[BudgetLine]  # empty when no budgets were given


@dataclass(frozen=True)
class SpendingReport:
    transactions: int
    currency: str
    months: list[MonthReport]  # oldest first
    recurring: list[Recurring]
    uncategorised: int  # outgoing transactions no rule matched: candidates for a new rule


XLS_MAGIC = b"\xd0\xcf\x11\xe0"  # the first bytes of every old-format (.xls) Office file


def analyze_statement(data: bytes, budgets_text: dict[str, str] | None = None,
                      rules: list[Rule] | None = None, own_accounts: list[str] | None = None) -> SpendingReport:
    """data: a CAMT.053 statement (XML) or an ABN AMRO export (.xls), told apart by the file's first bytes.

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
    rules = [Rule(OWN_TRANSFERS, a) for a in own] + (default_rules() if rules is None else rules)  # own first: first match wins
    months = monthly_summary(transactions, rules)  # raises CurrencyMismatchError on mixed currencies
    currency = transactions[0].amount.currency
    budgets = {c.strip(): Money(number(f"Budget for {c}", v), currency)
               for c, v in (budgets_text or {}).items() if c.strip() and str(v).strip()}
    for b in budgets.values():
        if b.amount < 0:
            raise ValueError("a budget can't be negative")
    uncategorised = sum(1 for t in transactions if t.amount.amount < 0 and categorise(t, rules) == UNCATEGORISED)
    return SpendingReport(len(transactions), currency, [MonthReport(m, budget_vs_actual(m, budgets) if budgets else [])
                                                        for m in months], recurring(transactions), uncategorised)


