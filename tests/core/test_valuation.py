"""All inputs are illustrative round numbers, not real company data."""

from decimal import Decimal as D

import pytest

from financelab.core.valuation import (
    BridgeLine, annual_from_continuous, capm_cost_of_equity, claim, cost_of_debt_from_spread, dcf, equity_bridge, fcff, gordon_terminal_value, implied, wacc,
)
from financelab.core.values import Tagged
from financelab.core.values import CurrencyMismatchError, Money, Provenance


def eur(x: str) -> Money:
    return Money(D(x), "EUR")


# --- FCFF ---------------------------------------------------------------

def test_fcff_hand_checkable():
    # 100 x (1 - 0.25) + 20 - 30 - 10 = 75 + 20 - 30 - 10 = 55
    r = fcff(eur("100"), D("0.25"), eur("20"), eur("30"), eur("10"))
    assert r.value == eur("55")
    assert r.provenance is Provenance.CALCULATED


def test_fcff_can_be_negative():
    # heavy investment year: 100 x 0.75 + 20 - 150 - 10 = -65 (a real value, not missing)
    assert fcff(eur("100"), D("0.25"), eur("20"), eur("150"), eur("10")).value == eur("-65")


@pytest.mark.parametrize("t", ["-0.1", "1", "1.5"])
def test_fcff_bad_tax_rate_is_missing(t):
    r = fcff(eur("100"), D(t), eur("20"), eur("30"), eur("10"))
    assert r.value is None and "tax rate" in r.missing_reason


def test_fcff_mixed_currencies_raise():
    with pytest.raises(CurrencyMismatchError):
        fcff(eur("100"), D("0.25"), Money(D("20"), "USD"), eur("30"), eur("10"))


# --- CAPM ---------------------------------------------------------------

def test_capm_hand_checkable():
    # 0.03 + 1.2 x 0.05 = 0.03 + 0.06 = 0.09
    assert capm_cost_of_equity(D("0.03"), D("1.2"), D("0.05")).value == D("0.09")


def test_capm_beta_one_earns_market_return():
    # β = 1 → r_f + ERP = 0.03 + 0.05 = 0.08, the market's expected return
    assert capm_cost_of_equity(D("0.03"), D("1"), D("0.05")).value == D("0.08")


def test_capm_with_country_risk_premium_hand_checkable():
    # Illustrative inputs. 0.03 + 1.2 x (0.05 + 0.01) = 0.03 + 0.072 = 0.102
    assert capm_cost_of_equity(D("0.03"), D("1.2"), D("0.05"), D("0.01")).value == D("0.102")


def test_annual_from_continuous_hand_checkable():
    # e^r - 1 = r + r²/2 + r³/6 + ... ; r = 0.03: 0.03 + 0.00045 + 0.0000045 = 0.0304545 (next term ~3e-8)
    assert annual_from_continuous(D("0.03")).value.quantize(D("0.0000001")) == D("0.0304545")
    assert annual_from_continuous(D("0")).value == D("0")


def test_cost_of_debt_from_spread_hand_checkable():
    # Illustrative inputs. 0.03 + 0.015 = 0.045
    assert cost_of_debt_from_spread(D("0.03"), D("0.015")).value == D("0.045")


def test_euro_wacc_chain_hand_checkable():
    # Illustrative inputs: r_f 3%, β 1.2, ERP 5%, CRP 1%, spread 1.5%, E 600 / D 400, tax 25%.
    # r_e = 0.102, r_d = 0.045
    # WACC = 0.6 x 0.102 + 0.4 x 0.045 x 0.75 = 0.0612 + 0.0135 = 0.0747
    re = capm_cost_of_equity(D("0.03"), D("1.2"), D("0.05"), D("0.01")).value
    rd = cost_of_debt_from_spread(D("0.03"), D("0.015")).value
    assert wacc(eur("600"), eur("400"), re, rd, D("0.25")).value == D("0.0747")


# --- WACC ---------------------------------------------------------------

def test_wacc_hand_checkable():
    # E 600, D 400 → weights 0.6 / 0.4
    # 0.6 x 0.10 + 0.4 x 0.05 x (1 - 0.25) = 0.06 + 0.015 = 0.075
    assert wacc(eur("600"), eur("400"), D("0.10"), D("0.05"), D("0.25")).value == D("0.075")


def test_wacc_all_equity_equals_cost_of_equity():
    assert wacc(eur("1000"), eur("0"), D("0.10"), D("0.05"), D("0.25")).value == D("0.10")


@pytest.mark.parametrize(
    ("e", "d", "t", "fragment"),
    [("0", "0", "0.25", "zero"), ("-1", "400", "0.25", "negative"), ("600", "400", "1", "tax rate")],
)
def test_wacc_missing_with_reason(e, d, t, fragment):
    r = wacc(eur(e), eur(d), D("0.10"), D("0.05"), D(t))
    assert r.value is None and fragment in r.missing_reason


def test_wacc_mixed_currencies_raise():
    with pytest.raises(CurrencyMismatchError):
        wacc(eur("600"), Money(D("400"), "USD"), D("0.10"), D("0.05"), D("0.25"))


# --- Terminal value ------------------------------------------------------

def test_gordon_terminal_value_hand_checkable():
    # 100 x 1.02 / (0.07 - 0.02) = 102 / 0.05 = 2040
    assert gordon_terminal_value(eur("100"), D("0.07"), D("0.02")).value == eur("2040")


@pytest.mark.parametrize("g", ["0.07", "0.08"])
def test_terminal_value_growth_at_or_above_discount_rate_is_missing(g):
    r = gordon_terminal_value(eur("100"), D("0.07"), D(g))
    assert r.value is None and "growth must be below" in r.missing_reason


# --- DCF -----------------------------------------------------------------

def run_dcf(**overrides):
    args = dict(
        forecast_fcff=[eur("110"), eur("121")],
        discount_rate=D("0.10"),
        terminal_growth=D("0"),
        net_debt=eur("200"),
        minority_interest=eur("0"),
        diluted_shares=D("100"),
    )
    return dcf(**(args | overrides))


def test_dcf_hand_checkable():
    # PV1 = 110/1.1 = 100; PV2 = 121/1.21 = 100
    # TV = 121 x 1.00 / (0.10 - 0) = 1210; PV(TV) = 1210/1.21 = 1000
    # EV = 1200; equity = 1200 - 200 = 1000; per share = 1000/100 = 10
    r = run_dcf().value
    assert r.pv_fcffs == [eur("100"), eur("100")]
    assert r.terminal_value == eur("1210")
    assert r.pv_terminal_value == eur("1000")
    assert r.enterprise_value == eur("1200")
    assert r.equity_value == eur("1000")
    assert r.value_per_share == eur("10")
    assert round(r.terminal_share_of_ev, 4) == D("0.8333")  # 1000 / 1200


def test_dcf_minority_interest_reduces_equity():
    # 1200 - 200 - 100 = 900 → 9 per share
    assert run_dcf(minority_interest=eur("100")).value.value_per_share == eur("9")


def test_dcf_associates_add_to_equity():
    # 1200 - 200 - 0 + 100 = 1100 -> 11 per share
    assert run_dcf(associates=eur("100")).value.value_per_share == eur("11")


def test_dcf_mid_year_discounts_half_a_year_less():
    # 1.1025 = 1.05², so year 1 at t = 0.5: 105 / 1.1025^0.5 = 105 / 1.05 = 100
    r = run_dcf(forecast_fcff=[eur("105")], discount_rate=D("0.1025"), mid_year=True).value
    assert r.pv_fcffs == [eur("100")]
    # Gordon TV values cash from N + 0.5 on, so it sits at N - 0.5 = 0.5: TV / 1.05
    assert r.pv_terminal_value == Money(r.terminal_value.amount / D("1.05"), "EUR")


def test_dcf_mid_year_matches_a_mid_year_perpetuity():
    # 100 a year forever, paid mid-year, at 10%: 100 / 0.10 x 1.1^0.5 = 1048.81 (the guide's worked check)
    r = run_dcf(forecast_fcff=[eur("100")], mid_year=True).value
    assert round(r.enterprise_value.amount, 2) == D("1048.81")


def test_dcf_equity_can_be_negative():
    # net debt 1500 > EV 1200 → equity -300, a real (bad) result, not missing
    assert run_dcf(net_debt=eur("1500")).value.equity_value == eur("-300")


@pytest.mark.parametrize(
    ("overrides", "fragment"),
    [
        ({"forecast_fcff": []}, "no forecast"),
        ({"diluted_shares": D("0")}, "share count"),
        ({"terminal_growth": D("0.10")}, "growth must be below"),
        ({"discount_rate": D("-1")}, "above -100%"),
        ({"forecast_fcff": [eur("-110"), eur("-121")]}, "enterprise value"),
    ],
)
def test_dcf_missing_with_reason(overrides, fragment):
    r = run_dcf(**overrides)
    assert r.value is None and fragment in r.missing_reason


def test_dcf_mixed_currencies_raise():
    with pytest.raises(CurrencyMismatchError):
        run_dcf(net_debt=Money(D("200"), "USD"))


# --- dated DCF and sensitivity (illustrative) ---

from financelab.core.valuation import GROWTH_STEPS, WACC_STEPS, sensitivity  # noqa: E402


def test_dcf_elapsed_half_year():
    # 1.21 ^ 0.5 = 1.1, so half a year already gone discounts year 1 by 1.1 instead of 1.21
    r = run_dcf(forecast_fcff=[eur("121")], discount_rate=D("0.21"), terminal_growth=D("0.01"),
                net_debt=eur("0"), elapsed_years=D("0.5")).value
    assert r.pv_fcffs == [eur("110")]
    assert r.terminal_value == eur("611.05")  # 121 x 1.01 / 0.20
    assert r.pv_terminal_value == eur("555.5")
    assert r.enterprise_value == eur("665.5")


def test_dcf_elapsed_one_year():
    # The next 10-K isn't filed yet, so forecast year 1 is already over: its cash is grown forward, not discounted.
    # 110 / 1.1^0 = 110; TV = 110 / 0.10 = 1,100 at the end of year 1, which is today: EV = 1,210.
    r = run_dcf(forecast_fcff=[eur("110")], discount_rate=D("0.10"), terminal_growth=D("0"),
                net_debt=eur("0"), elapsed_years=D("1")).value
    assert r.pv_fcffs == [eur("110")] and r.pv_terminal_value == eur("1100") and r.enterprise_value == eur("1210")


@pytest.mark.parametrize("e", [D("-0.1"), D("2")])
def test_dcf_elapsed_out_of_range(e):
    r = run_dcf(elapsed_years=e)
    assert r.value is None and "elapsed" in r.missing_reason


def test_sensitivity_centre_matches_dcf():
    args = dict(forecast_fcff=[eur("110"), eur("121")], discount_rate=D("0.10"), terminal_growth=D("0"),
                net_debt=eur("200"), minority_interest=eur("0"), diluted_shares=D("100"))
    grid = sensitivity(**args)
    assert len(grid) == len(WACC_STEPS) == 5 and all(len(row) == len(GROWTH_STEPS) == 5 for row in grid)
    assert grid[2][2].value == eur("10")  # same as test_dcf_hand_checkable


def test_sensitivity_impossible_cell():
    grid = sensitivity(forecast_fcff=[eur("100")], discount_rate=D("0.03"), terminal_growth=D("0.02"),
                       net_debt=eur("0"), minority_interest=eur("0"), diluted_shares=D("1"))
    corner = grid[0][4]  # WACC 3% - 2 = 1%, growth 2% + 1 = 3%
    assert corner.value is None and "growth must be below the discount rate" in corner.missing_reason


# --- value range over the inner sensitivity grid (illustrative values) ---

from financelab.core.valuation import value_range  # noqa: E402
from financelab.core.values import Tagged  # noqa: E402


def test_value_range_inner_3x3():
    m = lambda x: Tagged(Money(D(x), "USD"), Provenance.CALCULATED)  # noqa: E731
    gap = Tagged(None, Provenance.CALCULATED, missing_reason="growth >= WACC")
    edge = [m("999")] * 5
    grid = [edge,
            [m("999"), m("10"), m("12"), gap, m("999")],
            [m("999"), m("8"), m("11"), m("14"), m("999")],
            [m("999"), m("9"), m("11"), m("13"), m("999")],
            [m("1")] * 5]
    r = value_range(grid).value
    assert (r.low.amount, r.high.amount, r.missing) == (D("8"), D("14"), 1)


def test_value_range_all_missing():
    gap = Tagged(None, Provenance.CALCULATED, missing_reason="growth >= WACC")
    r = value_range([[gap] * 5 for _ in range(5)])
    assert r.value is None and r.missing_reason


# --- EV-to-equity bridge -------------------------------------------------

def sourced(x: str) -> Tagged:
    return Tagged(eur(x), Provenance.SOURCED, source="illustrative")


BRIDGE = [claim("long_term_debt", sourced("300")), claim("finance_lease", sourced("20")),
          BridgeLine("cash", sourced("100")), claim("minority_interest", sourced("50")),
          BridgeLine("associates", sourced("30"))]


def test_equity_bridge_hand_checkable():
    # 1000 - 300 - 20 + 100 - 50 + 30 = 760; 760 / 10 shares = 76
    b = equity_bridge(eur("1000"), BRIDGE, D("10"), dcf_equity=eur("760")).value
    assert [line.amount.value for line in b.lines][:2] == [eur("-300"), eur("-20")]  # claims are subtracted
    assert b.equity_value == eur("760")
    assert b.value_per_share == eur("76")
    assert b.reconciles


def test_equity_bridge_flags_mismatch():
    assert not equity_bridge(eur("1000"), BRIDGE, D("10"), dcf_equity=eur("700")).value.reconciles


def test_equity_bridge_missing_line():
    gap = BridgeLine("associates", Tagged(None, Provenance.SOURCED, source="x", missing_reason="not reported"))
    r = equity_bridge(eur("1000"), [gap], D("10"), dcf_equity=eur("1000"))
    assert r.value is None and "associates" in r.missing_reason


# --- reverse DCF -----------------------------------------------------------

def test_implied_wacc_hand_checkable():
    # run_dcf() is worth exactly 10 per share at a 10% WACC, so a price of 10 implies 10%
    r = implied(lambda w: run_dcf(discount_rate=w), eur("10"), D("0.01"), D("0.50"))
    assert r.provenance is Provenance.CALCULATED
    assert abs(r.value - D("0.10")) < D("0.000001")


def test_implied_out_of_range():
    # even at a 1% WACC the value doesn't reach 10,000 per share
    r = implied(lambda w: run_dcf(discount_rate=w), eur("10000"), D("0.01"), D("0.50"))
    assert r.value is None and "between 1.00% and 50.00%" in r.missing_reason


def test_implied_undefined_end():
    # growth >= WACC at the top of the range: dcf has no value there, and the reason is passed on
    r = implied(lambda g: run_dcf(terminal_growth=g), eur("10"), D("-0.05"), D("0.20"))
    assert r.value is None and "growth must be below" in r.missing_reason


def test_sotp_hand_example():
    # Guide 6.6, illustrative: 100 x 8 + 50 x 12 = 1,400 EV; - net debt 400 - minorities 100 + associates 50 = 950; / 10 = 95
    from financelab.core.valuation import BridgeLine, Segment, claim, sotp
    from financelab.core.values import Money, Provenance, Tagged
    eur = lambda x: Money(D(x), "EUR")  # noqa: E731
    a = lambda x: Tagged(eur(x), Provenance.ASSUMPTION, source="illustrative")  # noqa: E731
    lines = [claim("net_debt", a(400)), claim("minority_interest", a(100)), BridgeLine("associates", a(50))]
    r = sotp([Segment("A", eur(100), D(8)), Segment("B", eur(50), D(12))], lines, D(10)).value
    assert r.segment_values == [("A", eur(800)), ("B", eur(600))]
    assert (r.bridge.enterprise_value, r.bridge.equity_value, r.bridge.value_per_share) == (eur(1400), eur(950), eur(95))
    assert r.bridge.reconciles is None
    assert "positive" in sotp([Segment("A", eur(100), D(0))], lines, D(10)).missing_reason
