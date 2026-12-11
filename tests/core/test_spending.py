"""Hand example (illustrative numbers, no real account):

January: salary +2,000; rent -800; supermarket -150; streaming -10  -> spending 960, net 1,040,
savings rate 1,040 / 2,000 = 52%. February: streaming -10 only -> no income, savings rate missing.
"""

from datetime import date
from decimal import Decimal

import pytest

from financelab.core.spending import UNCATEGORISED, Rule, Transaction, categorise, monthly_summary, recurring
from financelab.core.values import CurrencyMismatchError, Money


def tx(day, amount, party, desc="", ccy="EUR"):
    return Transaction(day, Money(Decimal(amount), ccy), party, desc)


JAN = [
    tx(date(2026, 1, 25), "2000", "Werkgever BV", "Salaris januari"),
    tx(date(2026, 1, 1), "-800", "Verhuurder", "Huur"),
    tx(date(2026, 1, 5), "-150", "Supermarkt Noord", "Pinbetaling"),
    tx(date(2026, 1, 9), "-10", "Streamdienst", "Abonnement"),
]
RULES = [Rule("Housing", "huur"), Rule("Groceries", "supermarkt"), Rule("Subscriptions", "abonnement")]


def test_first_matching_rule_wins_and_case_is_ignored():
    t = tx(date(2026, 1, 1), "-5", "SUPERMARKT", "abonnement")
    assert categorise(t, RULES) == "Groceries"  # Groceries comes before Subscriptions
    assert categorise(t, []) == UNCATEGORISED


def test_monthly_summary_hand_example():
    feb = [tx(date(2026, 2, 9), "-10", "Streamdienst", "Abonnement")]
    jan, febs = monthly_summary(JAN + feb, RULES)
    assert jan.month == date(2026, 1, 1)
    assert jan.income.amount == 2000 and jan.spending.amount == 960 and jan.net.amount == 1040
    assert jan.savings_rate.value == Decimal("0.52")
    assert list(jan.by_category) == ["Housing", "Groceries", "Subscriptions"]  # largest first
    assert febs.savings_rate.value is None and febs.savings_rate.missing_reason == "no income this month"
    assert febs.net.amount == -10


def test_mixed_currencies_are_refused():
    with pytest.raises(CurrencyMismatchError):
        monthly_summary([JAN[0], tx(date(2026, 1, 2), "-5", "Shop", ccy="USD")], RULES)


def test_recurring_needs_three_months_of_same_payee_and_amount():
    stream = [tx(date(2026, m, 9), "-10", "Streamdienst") for m in (1, 2, 3)]
    gym = [tx(date(2026, m, 1), "-30", "Sportschool") for m in (1, 2)]  # only two months
    [found] = recurring(stream + gym)
    assert found.counterparty == "Streamdienst" and found.amount.amount == 10 and found.months == 3
    assert found.last == date(2026, 3, 9)


from financelab.core.spending import budget_vs_actual  # noqa: E402


def test_budget_vs_actual_hand_example():
    # January above: groceries 150 vs a budget of 100 -> 50 over (remaining -50); housing 800 vs 1,000 -> 200 left;
    # a budgeted category with no spending ("Eating out", budget 60) -> actual 0, 60 left.
    (jan,) = monthly_summary(JAN, RULES)
    eur = lambda x: Money(Decimal(x), "EUR")  # noqa: E731
    lines = budget_vs_actual(jan, {"Groceries": eur(100), "Housing": eur(1000), "Eating out": eur(60)})
    assert [(b.category, b.actual.amount, b.remaining.amount) for b in lines] == [
        ("Groceries", 150, -50), ("Housing", 800, 200), ("Eating out", 0, 60)]


def test_budget_in_another_currency_is_refused():
    (jan,) = monthly_summary(JAN, RULES)
    with pytest.raises(CurrencyMismatchError):
        budget_vs_actual(jan, {"Groceries": Money(Decimal(100), "USD")})
