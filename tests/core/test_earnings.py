from decimal import Decimal

import pytest

from financelab.core.earnings import Adjustment, completion_adjustment, normalised_ebitda, nwc_peg
from financelab.core.values import CurrencyMismatchError, Money, Provenance, Tagged


def eur(x: str) -> Money:
    return Money(Decimal(x), "EUR")


def adj(label: str, x: str) -> Adjustment:
    return Adjustment(label, Tagged(eur(x), Provenance.ESTIMATED))


REPORTED = Tagged(eur("1000"), Provenance.SOURCED, source="FY2025 annual report")


def test_hand_example():
    # Illustrative numbers: 1,000 + 150 restructuring - 50 asset-sale gain + (300 - 200) owner salary = 1,200
    result = normalised_ebitda(
        REPORTED,
        [
            adj("Restructuring (one-off)", "150"),
            adj("Gain on sale of building", "-50"),
            adj("Owner salary above market (300 - 200)", "100"),
        ],
    )
    assert result.normalised.value == eur("1200")
    assert result.normalised.provenance is Provenance.CALCULATED
    assert result.total_adjustments == eur("200")


def test_no_adjustments_returns_reported():
    assert normalised_ebitda(REPORTED, []).normalised.value == eur("1000")


def test_missing_adjustment_makes_result_missing():
    unknown = Adjustment("Litigation", Tagged(None, Provenance.ESTIMATED, missing_reason="amount not yet known"))
    result = normalised_ebitda(REPORTED, [adj("Restructuring", "150"), unknown])
    assert result.normalised.value is None
    assert "Litigation" in result.normalised.missing_reason


def test_missing_reported_makes_result_missing():
    reported = Tagged(None, Provenance.SOURCED, source="FY2025", missing_reason="no EBITDA reported")
    assert normalised_ebitda(reported, [adj("Restructuring", "150")]).normalised.value is None


def test_currency_mix_raises():
    usd = Adjustment("US one-off", Tagged(Money(Decimal("10"), "USD"), Provenance.ESTIMATED))
    with pytest.raises(CurrencyMismatchError):
        normalised_ebitda(REPORTED, [usd])


def months(*amounts: str) -> list[Tagged[Money]]:
    return [Tagged(eur(a), Provenance.SOURCED, source="management accounts") for a in amounts]


def test_peg_hand_example():
    # Illustrative: six month-ends at 100, six at 140 -> peg 1,440 / 12 = 120
    peg = nwc_peg(months(*["100"] * 6, *["140"] * 6))
    assert peg.value == eur("120")
    assert peg.provenance is Provenance.CALCULATED


def test_completion_adjustment_hand_example():
    # Closing NWC 90 against a peg of 120: buyer pays 30 less
    assert completion_adjustment(eur("90"), eur("120")) == eur("-30")


def test_peg_missing_month_makes_peg_missing():
    gap = Tagged(None, Provenance.SOURCED, source="management accounts", missing_reason="March not closed")
    peg = nwc_peg([*months("100", "140"), gap])
    assert peg.value is None
    assert "month 3" in peg.missing_reason


def test_peg_no_months_is_missing():
    assert nwc_peg([]).value is None


def test_peg_currency_mix_raises():
    usd = Tagged(Money(Decimal("100"), "USD"), Provenance.SOURCED, source="x")
    with pytest.raises(CurrencyMismatchError):
        nwc_peg([*months("100"), usd])
