"""Hand-checkable bonds. Illustrative numbers, not market data."""

from decimal import Decimal as D

from financelab.core.bonds import bond, cash_flows, yield_to_maturity


def test_par_bond_by_hand():
    # 2-year 10% coupon at a 10% yield: price 10/1.1 + 110/1.21 = 9.0909 + 90.9091 = 100 (par).
    # Macaulay = (1 x 9.0909 + 2 x 90.9091) / 100 = 1.9091; modified = 1.9091 / 1.1 = 1.7355
    # Convexity = (2 x 9.0909 + 6 x 90.9091) / (100 x 1.21) = 563.64 / 121 = 4.658
    b = bond(D("0.1"), 2, [D("0.1")] * 2).value
    assert round(b.price_per_100, 6) == 100 and b.ytm == D("0.1")
    assert round(b.macaulay, 4) == D("1.9091") and round(b.modified, 4) == D("1.7355")
    assert round(b.convexity, 3) == D("4.658") and round(b.dv01, 6) == D("0.017355")


def test_shock_exact_vs_duration_vs_convexity():
    # +1 point: exact price at 11% = 10/1.11 + 110/1.2321 = 9.0090 + 89.2785 = 98.2875 (-1.7125%);
    # duration alone says -1.7355%; adding 1/2 x 4.658 x 0.0001 = +0.0233% gives -1.7122%: much closer
    up = bond(D("0.1"), 2, [D("0.1")] * 2).value.shocked[-1]
    assert round(up.price_per_100, 4) == D("98.2875") and round(up.price_change, 6) == D("-0.017125")
    assert round(up.duration_only, 6) == D("-0.017355") and round(up.with_convexity, 6) == D("-0.017122")


def test_zero_coupon_duration_is_its_maturity():
    # 100 in 2 years at 5%: price 100 / 1.1025 = 90.70; all the cash comes at year 2, so Macaulay = 2
    b = bond(D(0), 2, [D("0.05")] * 2).value
    assert round(b.price_per_100, 2) == D("90.70") and b.macaulay == 2


def test_on_a_curve_and_back_to_one_yield():
    # zero rates 0% and 10%: price = 10 + 110 / 1.21 = 100.9091; its YTM lies between 0% and 10%
    b = bond(D("0.1"), 2, [D(0), D("0.1")]).value
    assert round(b.price_per_100, 4) == D("100.9091") and D(0) < b.ytm < D("0.1")
    assert round(yield_to_maturity(cash_flows(D("0.1"), 2), D("98.28748")), 4) == D("0.11")


def test_bad_inputs_are_missing_not_zero():
    assert bond(D("0.1"), 0, []).value is None
    assert "negative" in bond(D("-0.01"), 2, [D(0)] * 2).missing_reason
