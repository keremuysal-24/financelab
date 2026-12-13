from decimal import Decimal

import pytest

from financelab.core.values import Money, Provenance
from financelab.services.earnings import compute_qoe

ADJ = [{"label": "Restructuring", "amount": "150"}, {"label": "Gain on building", "amount": "-50"},
       {"label": "Owner salary", "amount": "100"}, {"label": "", "amount": ""}]


def eur(x: str) -> Money:
    return Money(Decimal(x), "EUR")


def test_hand_example_end_to_end():
    # Illustrative: 1,000 -> 1,200 normalised; peg 120, closing 90 -> -30
    q = compute_qoe("1000", ADJ, ["100"] * 6 + ["140"] * 6, "90", "EUR", "FY2025 management accounts")
    assert q.ebitda.normalised.value == eur("1200")
    assert len(q.ebitda.adjustments) == 3  # the blank row is skipped
    assert q.ebitda.reported.source == "FY2025 management accounts"
    assert q.peg.value == eur("120")
    assert q.completion_adjustment.value == eur("-30")


def test_all_months_blank_means_no_peg():
    q = compute_qoe("1000", [], [""] * 12, "", "EUR", "")
    assert q.months == []
    assert q.peg.missing_reason == "no month-end NWC given"
    assert q.completion_adjustment.value is None


def test_one_blank_month_is_missing_not_zero():
    q = compute_qoe("1000", [], ["100"] * 11 + [""], "90", "EUR", "")
    assert q.peg.value is None
    assert "Month 12 left blank" in q.peg.missing_reason


def test_adjustment_without_amount_makes_normalised_missing():
    q = compute_qoe("1000", [{"label": "Litigation", "amount": ""}], [], "", "EUR", "")
    assert q.ebitda.normalised.value is None
    assert q.ebitda.adjustments[0].amount.provenance is Provenance.ESTIMATED


def test_bad_number_raises_with_field_name():
    with pytest.raises(ValueError, match="Reported EBITDA"):
        compute_qoe("1,000", [], [], "", "EUR", "")
