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


from financelab.core.spending import OWN_TRANSFERS  # noqa: E402


def test_refunds_net_against_their_category_and_own_transfers_are_left_out():
    # January (illustrative): salary +2,000; supermarket -300, then +20 back from the same supermarket (a refund);
    # -500 to my own savings account, +100 back from it. Own transfers net 400 out, left out of both totals.
    # Income 2,000; spending 300 - 20 = 280; net 1,720; savings rate 1,720 / 2,000 = 86%.
    # (Counting the refund as income and the transfer as spending would give 1,220 / 2,020 = 60.4%.)
    month = [
        tx(date(2026, 1, 25), "2000", "Werkgever BV", "Salaris januari"),
        tx(date(2026, 1, 5), "-300", "Supermarkt Noord", "Pinbetaling"),
        tx(date(2026, 1, 8), "20", "Supermarkt Noord", "Retour"),
        tx(date(2026, 1, 26), "-500", "J. Jansen", "Naar spaarrekening"),
        tx(date(2026, 1, 28), "100", "J. Jansen", "Van spaarrekening"),
    ]
    (jan,) = monthly_summary(month, [Rule(OWN_TRANSFERS, "j. jansen")] + RULES)
    assert (jan.income.amount, jan.spending.amount, jan.net.amount) == (2000, 280, 1720)
    assert jan.own_transfers.amount == 400
    assert jan.savings_rate.value == Decimal("0.86")
    assert jan.by_category == {"Groceries": Money(Decimal(280), "EUR")}


def test_a_credit_from_someone_never_paid_is_income_even_if_a_rule_matches():
    # DUO pays a student but is never paid back in this statement: +300 is income, not a refund of "Education".
    (jan,) = monthly_summary([tx(date(2026, 1, 1), "300", "DUO", "Studiefinanciering")], [Rule("Education", "duo")])
    assert jan.income.amount == 300 and jan.spending.amount == 0 and jan.by_category == {}


from financelab.core.spending import INVESTMENTS, payee_key, uncategorised_payees  # noqa: E402


def test_patterns_match_whole_words_only():
    rules = [Rule("Education", "duo")]
    assert categorise(tx(date(2026, 1, 1), "-5", "DUO", "Aflossing"), rules) == "Education"
    assert categorise(tx(date(2026, 1, 1), "-5", "Duopoly Games", ""), rules) == UNCATEGORISED  # not inside a word
    assert categorise(tx(date(2026, 1, 1), "-5", "BCK*AH to go 5869", ""), [Rule("Groceries", "ah to go")]) == "Groceries"


def test_investments_are_saving_not_spending():
    # Illustrative: salary +2,000; groceries -300; -500 to a broker. Spending 300 (not 800); savings rate 1,700 / 2,000 = 85%.
    month = [tx(date(2026, 1, 25), "2000", "Werkgever BV"), tx(date(2026, 1, 5), "-300", "Supermarkt Noord"),
             tx(date(2026, 1, 6), "-500", "Broker BV")]
    (jan,) = monthly_summary(month, [Rule(INVESTMENTS, "broker")] + RULES)
    assert (jan.spending.amount, jan.own_transfers.amount, jan.savings_rate.value) == (300, 500, Decimal("0.85"))


@pytest.mark.parametrize("name, key", [
    ("BCK*AH to go 5869 DenH", "ah to go"),   # processor prefix and store number dropped
    ("KRUIDVAT 7503", "kruidvat"),
    ("Trading 212 EU GmbH", "trading 212 eu gmbh"),  # a short number is part of the name
    ("LIME RIDE NVUM\\Kingsfo", "lime ride nvum"),   # the city after a backslash dropped
])
def test_payee_key_groups_branches_of_one_shop(name, key):
    assert payee_key(name) == key


def test_uncategorised_payees_grouped_and_largest_first():
    # Two Kruidvat branches -10 and -15 -> one payee, 2 payments, 25; a snack bar -30; the matched supermarket is left out.
    month = [tx(date(2026, 1, 1), "-10", "Kruidvat 2623"), tx(date(2026, 1, 2), "-15", "KRUIDVAT 7503"),
             tx(date(2026, 1, 3), "-30", "Snackbar Zuid"), tx(date(2026, 1, 4), "-50", "Supermarkt Noord")]
    payees = uncategorised_payees(month, RULES)
    assert [(p.pattern, p.payments, p.total.amount) for p in payees] == [("snackbar zuid", 1, 30), ("kruidvat", 2, 25)]


def test_a_payee_without_a_name_gets_a_whole_word_pattern_that_matches_it():
    t = tx(date(2026, 1, 1), "-5", "", "Kosten basispakket januari 2026 betaalrekening")
    (p,) = uncategorised_payees([t], [])
    assert p.pattern == "kosten basispakket januari 2026"
    assert categorise(t, [Rule("Bank costs", p.pattern)]) == "Bank costs"


from financelab.core.spending import Group, group_month  # noqa: E402

GROUPS = [Group("Housing & utilities", "fixed", ("Housing",)), Group("Groceries", "variable", ("Groceries",)),
          Group("Eating & going out", "variable", ("Eating out",))]
GROUP_RULES = [Rule("Housing", "huur"), Rule("Groceries", "supermarkt"), Rule("Eating out", "snackbar")]


def _spend(month, housing, groceries, eating, other=0):
    d = date(2026, month, 1)
    out = [tx(d, f"-{housing}", "Verhuurder", "Huur"), tx(d, f"-{groceries}", "Supermarkt Noord")]
    out += [tx(d, f"-{eating}", "Snackbar Zuid")] if eating else []
    return out + ([tx(d, f"-{other}", "Hobbywinkel")] if other else [])


def test_groups_sum_to_spending_with_shares_and_3_month_average():
    # Illustrative. Jan-Mar: housing 600 each; groceries 200, 220, 240 (average 220); eating out 0, 50, 100 (average 50).
    # April: housing 600, groceries 250, eating out 100, an unmatched hobby shop 50 -> "Other". Spending 1,000.
    # Shares 60% / 25% / 10% / 5%; fixed 600 = 60%. Groceries vs its 3-month average: 250 - 220 = +30.
    months = monthly_summary(_spend(1, 600, 200, 0) + _spend(2, 600, 220, 50) + _spend(3, 600, 240, 100)
                             + _spend(4, 600, 250, 100, other=50), GROUP_RULES)
    view = group_month(months, 3, GROUPS)
    assert [(g.group, g.amount.amount, g.share.value) for g in view.groups] == [
        ("Housing & utilities", 600, Decimal("0.6")), ("Groceries", 250, Decimal("0.25")),
        ("Eating & going out", 100, Decimal("0.1")), ("Other", 50, Decimal("0.05"))]
    assert sum(g.amount.amount for g in view.groups) == months[3].spending.amount  # the check: groups add up
    assert (view.fixed.amount, view.variable.amount, view.fixed_share.value) == (600, 400, Decimal("0.6"))
    groceries = view.groups[1]
    assert (groceries.average_3m.value.amount, groceries.change.value.amount) == (220, 30)
    assert groceries.categories == {"Groceries": Money(Decimal(250), "EUR")}


def test_no_average_without_three_earlier_months():
    months = monthly_summary(_spend(1, 600, 200, 0) + _spend(2, 600, 220, 50), GROUP_RULES)
    g = group_month(months, 1, GROUPS).groups[0]
    assert g.average_3m.value is None and g.average_3m.missing_reason == "fewer than 3 earlier months in the file"


# --- suggestions, creditor IDs, large payments, group budgets (illustrative names and amounts) -------------------

from financelab.core.spending import (  # noqa: E402
    Group, budget_vs_actual, creditor_id, group_month, large_payments, suggest_categories, uncategorised_payees,
)


def test_suggestions_learn_from_labelled_payees():
    rules = [Rule("Going out", "cafe de zwart"), Rule("Shopping", "kledingzaak")]
    txs = [
        tx(date(2026, 1, 3), "-20", "Cafe de Zwart"), tx(date(2026, 1, 9), "-15", "Cafe de Zwart"),
        tx(date(2026, 1, 12), "-30", "Cafe Belgique"),  # shares "cafe" with 2 labelled payments
        *[tx(date(2026, m, 2), "-9.99", "Obscura Media Ltd") for m in (1, 2, 3)],  # same amount, 3 months
        tx(date(2026, 1, 4), "-40", "CCV*Kledingzaak Oost"), tx(date(2026, 2, 4), "-35", "CCV*Kledingzaak Oost"),
        tx(date(2026, 2, 7), "-25", "CCV*Lumen"),  # same processor as 2 Shopping payments, 100% of them
        tx(date(2026, 2, 8), "-50", "J. de Vries"),  # a person: nothing to go on
    ]
    s = suggest_categories(txs, rules)
    assert s["cafe belgique"].category == "Going out" and '"cafe"' in s["cafe belgique"].reason
    assert s["obscura media ltd"].category == "Subscriptions" and "3 different months" in s["obscura media ltd"].reason
    assert s["lumen"].category == "Shopping" and "CCV*" in s["lumen"].reason
    assert "j. de vries" not in s
    assert str(s["lumen"].provenance) == "ESTIMATED"


def test_direct_debits_group_by_creditor_id():
    desc = "SEPA Incasso algemeen doorlopend Incassant: NL98ZZZ999999999999 Naam: Verzekeraar"
    assert creditor_id(desc) == "nl98zzz999999999999"
    assert creditor_id("/TRTP/SEPA Incasso/CSID/NL98ZZZ999999999999/NAME/X") == "nl98zzz999999999999"
    txs = [tx(date(2026, 1, 1), "-50", "Verzekeraar NV", desc), tx(date(2026, 2, 1), "-50", "VERZEKERAAR N.V.", desc)]
    (p,) = uncategorised_payees(txs, [])
    assert p.pattern == "nl98zzz999999999999" and p.payments == 2 and p.total.amount == 100
    assert categorise(txs[0], [Rule("Insurance", p.pattern)]) == "Insurance"  # the ID works as a rule


def test_large_payments_hand_example():
    """Payments 10, 20, ..., 80 and 1,000 (9 in all). Inclusive quartiles: Q1 = 30, Q3 = 70,
    fence = 70 x (70 / 30)^3 = 70 x 343 / 27 = 889.26, so only the 1,000 is flagged."""
    txs = [tx(date(2026, 1, d), f"-{a}", f"Shop {d}") for d, a in enumerate((10, 20, 30, 40, 50, 60, 70, 80), start=1)]
    txs.append(tx(date(2026, 1, 20), "-1000", "Laptopwinkel"))
    fence, found = large_payments(txs, [])
    assert fence.value.amount == Decimal("889.26")
    assert [(p.counterparty, p.amount.amount) for p in found] == [("Laptopwinkel", 1000)]
    assert large_payments(txs[:7], [])[0].value is None  # too few payments to judge


def test_budget_can_name_a_group():
    rules = [Rule("Eating out", "pizzeria"), Rule("Going out", "bioscoop")]
    txs = [tx(date(2026, 1, 2), "-40", "Pizzeria Roma"), tx(date(2026, 1, 3), "-20", "Bioscoop Noord")]
    (month,) = monthly_summary(txs, rules)
    groups = group_month([month], 0, [Group("Eating & going out", "variable", ("Eating out", "Going out"))])
    (line,) = budget_vs_actual(month, {"Eating & going out": Money(Decimal(100), "EUR")}, groups)
    assert line.actual.amount == 60 and line.remaining.amount == 40


def test_sbi_code_maps_by_longest_prefix():
    from financelab.core.spending import category_for_sbi
    mapping = {"47": "Shopping", "4711": "Groceries", "56": "Eating out", "563": "Going out"}
    assert category_for_sbi("47111", mapping) == "Groceries"  # supermarket, not just retail
    assert category_for_sbi("4771", mapping) == "Shopping"
    assert category_for_sbi("56302", mapping) == "Going out"  # cafe/bar
    assert category_for_sbi("46461", mapping) is None  # wholesale: nothing a person buys from
