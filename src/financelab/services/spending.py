"""Spending analyzer: parse an uploaded CAMT.053 statement in memory, categorise, summarise. No formulas here.

Nothing is stored: a bank statement is personal data, so it lives only for the length of one request.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from xml.etree.ElementTree import ParseError

from financelab.core.spending import (
    BudgetLine, MonthSummary, OWN_TRANSFERS, Recurring, Rule, UNCATEGORISED, budget_vs_actual, categorise, monthly_summary, recurring,
)
from financelab.core.values import Money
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


def analyze_statement(xml: bytes, budgets_text: dict[str, str] | None = None,
                      rules: list[Rule] | None = None, own_accounts: list[str] | None = None) -> SpendingReport:
    """Raises ValueError with a readable reason on a file that is too big, not XML, or not a CAMT.053 statement.

    own_accounts: names on your other accounts (e.g. your own name); payments to or from them are own transfers.
    """
    own = [a.strip() for a in own_accounts or [] if a.strip()]
    if any(len(a) < 3 for a in own):
        raise ValueError("an own-account name needs at least 3 characters, or it would match unrelated payments")
    if len(xml) > MAX_STATEMENT_BYTES:
        raise ValueError(f"the file is {len(xml):,} bytes; the limit is {MAX_STATEMENT_BYTES:,}")
    try:
        transactions = parse_camt053(xml)
    except ParseError:
        raise ValueError("not an XML file: download the statement as CAMT.053 (XML) from your bank") from None
    if not transactions:
        raise ValueError("no booked entries found: is this a CAMT.053 statement?")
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


