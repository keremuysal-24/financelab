"""The made-up statement from tests/ingestion/test_camt.py: rent -800 (1 Jan), salary +2,000 (25 Jan), illustrative."""

from decimal import Decimal

import pytest

from financelab.core.spending import Rule
from financelab.services.spending import analyze_statement, default_rules
from tests.ingestion.test_camt import STATEMENT


def test_statement_summary_with_a_budget():
    # January: income 2,000, spending 800 (rent) -> savings rate 1,200 / 2,000 = 60%; housing budget 750 -> 50 over
    r = analyze_statement(STATEMENT, {"Housing": "750"}, rules=[Rule("Housing", "huur")])
    assert (r.transactions, r.currency, r.uncategorised) == (2, "EUR", 0)
    (jan,) = r.months
    assert jan.summary.savings_rate.value == Decimal("0.6")
    (line,) = jan.budget
    assert (line.actual.amount, line.remaining.amount) == (800, -50)


def test_without_rules_rent_is_uncategorised():
    assert analyze_statement(STATEMENT, rules=[]).uncategorised == 1


@pytest.mark.parametrize("xml, message", [
    (b"not xml at all", "not an XML or .xls file"),
    (b"<Document/>", "no booked entries"),
    (b"<a>" + b" " * 5_000_001 + b"</a>", "the limit is"),
])
def test_bad_files_are_refused_with_a_reason(xml, message):
    with pytest.raises(ValueError, match=message):
        analyze_statement(xml)


def test_bad_budget_names_the_category():
    with pytest.raises(ValueError, match="Budget for Housing"):
        analyze_statement(STATEMENT, {"Housing": "lots"})


def test_default_rules_load_and_never_match_short_fragments():
    rules = default_rules()
    assert rules and all(len(r.pattern) >= 3 for r in rules)


def test_own_accounts_become_own_transfer_rules_and_too_short_names_are_refused():
    # The rent payee "Verhuurder" named as an own account (illustrative): its -800 leaves spending; only income remains.
    (jan,) = analyze_statement(STATEMENT, rules=[], own_accounts=["Verhuurder"]).months
    assert (jan.summary.spending.amount, jan.summary.own_transfers.amount) == (0, 800)
    with pytest.raises(ValueError, match="at least 3 characters"):
        analyze_statement(STATEMENT, own_accounts=["ab"])


def test_an_abn_amro_xls_export_is_recognised_and_its_own_accounts_used():
    # tests/ingestion/abn_sample.xls (illustrative): income 2,000, spending 50, own transfers cancel -> 97.5%
    from tests.ingestion.test_abn_xls import SAMPLE
    r = analyze_statement(SAMPLE, rules=[])
    (jan,) = r.months
    assert (r.transactions, r.currency) == (7, "EUR")
    assert (jan.summary.spending.amount, jan.summary.own_transfers.amount) == (50, 0)
    assert jan.summary.savings_rate.value == Decimal("0.975")


def test_user_rules_come_before_defaults_and_coverage_is_reported():
    # The made-up statement: rent 800 out. Without a matching rule 0% of spending is categorised; a user rule
    # "verhuurder" -> Housing categorises all of it (100%) and leaves no uncategorised payee.
    before = analyze_statement(STATEMENT, rules=[])
    assert before.categorised_share.value == 0 and [p.pattern for p in before.uncategorised_payees] == ["verhuurder"]
    after = analyze_statement(STATEMENT, rules=[], user_rules=[Rule("Housing", "verhuurder")])
    assert after.categorised_share.value == 1 and after.uncategorised_payees == [] and after.categories == ["Housing"]
    with pytest.raises(ValueError, match="at least 3 characters"):
        analyze_statement(STATEMENT, user_rules=[Rule("Housing", "vh")])


def test_every_default_rule_category_has_a_group_except_the_non_spending_ones():
    from financelab.services.spending import default_groups
    grouped = {c for g in default_groups() for c in g.categories}
    assert {r.category for r in default_rules()} - grouped == {"Investments", "Own transfers", "Cash"}  # Cash -> Other


def test_kvk_suggestions_map_the_main_sbi_activity(monkeypatch):
    from financelab.providers import kvk
    from financelab.services.spending import suggest_with_kvk
    monkeypatch.setattr(kvk, "find_company", lambda name, key: "12345678" if name == "cafe belgique" else None)
    monkeypatch.setattr(kvk, "sbi_activities", lambda number, key: [("56302", "Cafés", True)])
    out = suggest_with_kvk(["Cafe Belgique", "J. de Vries"], "test-key")
    assert out["Cafe Belgique"].category == "Going out" and "SBI 56302" in out["Cafe Belgique"].reason
    assert "J. de Vries" not in out
    with pytest.raises(ValueError, match="KVK_API_KEY"):
        suggest_with_kvk(["Cafe Belgique"], None)

