from decimal import Decimal as D

from financelab.core.lbo import LboInputs, MULTIPLE_STEPS, lbo, lbo_sensitivity
from financelab.core.values import Money


def eur(x) -> Money:
    return Money(D(x), "EUR")


# Illustrative worked example, not company data. Buy at 10x EBITDA 100 (EV 1,000) with 5x debt (500),
# EBITDA grows 10% a year, half of EBITDA turns into cash before interest, interest 10%, no tax, sell after 2 years at 10x.
BASE = LboInputs(
    entry_ebitda=eur(100), entry_multiple=D(10), leverage=D(5), interest_rate=D("0.10"), ebitda_growth=D("0.10"),
    cash_conversion=D("0.5"), tax_rate=D(0), exit_multiple=D(10), years=2,
)


def test_lbo_by_hand():
    # Year 1: EBITDA 110, interest 10% x 500 = 50, cash 55 - 50 = 5, net debt 495.
    # Year 2: EBITDA 121, interest 49.5, cash 60.5 - 49.5 = 11, net debt 484.
    # Exit: EV 10 x 121 = 1,210, equity 1,210 - 484 = 726. MOIC 726 / 500 = 1.452, IRR sqrt(1.452) - 1 = 20.50%.
    r = lbo(BASE).value
    assert [y.ebitda for y in r.years] == [eur(110), eur(121)]
    assert [y.free_cash_flow for y in r.years] == [eur(5), eur(11)]
    assert [y.net_debt for y in r.years] == [eur(495), eur(484)]
    assert r.entry_equity == eur(500) and r.exit_equity == eur(726)
    assert r.moic == D("1.452")
    assert round(r.irr, 4) == D("0.2050")


def test_value_creation_bridge_adds_up_to_the_equity_gain():
    # growth (121 - 100) x 10 = 210, multiple (10 - 10) x 121 = 0, deleveraging 500 - 484 = 16: 226 = 726 - 500
    r = lbo(BASE).value
    assert (r.from_ebitda_growth, r.from_multiple, r.from_deleveraging) == (eur(210), eur(0), eur(16))
    assert r.equity_gain == eur(226) and r.bridge_check == eur(0) and not r.wiped_out


def test_tax_shield_lowers_the_cost_of_interest():
    # Year 1 with 25% tax: interest 50 costs 37.5 after tax, so cash 55 - 37.5 = 17.5
    r = lbo(LboInputs(**{**BASE.__dict__, "tax_rate": D("0.25")})).value
    assert r.years[0].free_cash_flow == eur("17.5")


def test_dutch_interest_cap_shrinks_the_tax_shield_and_carries_the_rest_forward():
    # Year 1, 25% tax, cap 24.5% of EBITDA: room 0.245 x 110 = 26.95 of the 50 interest; 23.05 carried forward.
    # Cash 55 - 50 + 0.25 x 26.95 = 11.7375 (17.5 without the cap). Year 2: net debt 488.2625, interest 48.82625,
    # due 48.82625 + 23.05 = 71.87625, room 0.245 x 121 = 29.645, carried 42.23125.
    r = lbo(LboInputs(**{**BASE.__dict__, "tax_rate": D("0.25"), "interest_cap": D("0.245")})).value
    y1, y2 = r.years
    assert (y1.deductible_interest, y1.carried_forward, y1.free_cash_flow) == (eur("26.95"), eur("23.05"), eur("11.7375"))
    assert y2.net_debt == eur("488.2625") - y2.free_cash_flow and y2.carried_forward == eur("42.23125")
    uncapped = lbo(LboInputs(**{**BASE.__dict__, "tax_rate": D("0.25")})).value
    assert uncapped.years[0].carried_forward == eur(0) and r.irr < uncapped.irr


def test_equity_wiped_out_is_a_total_loss():
    r = lbo(LboInputs(**{**BASE.__dict__, "exit_multiple": D(4)})).value  # exit EV 484 = net debt
    assert r.exit_equity == eur(0) and r.moic == 0 and r.irr == -1
    assert not r.wiped_out  # EV exactly covers the debt: nothing left, but the bridge still adds up
    # Exit at 3x: EV 363 < net debt 484. Parts 210 - 847 + 16 = -621, the gain is floored at -500: check -121.
    r = lbo(LboInputs(**{**BASE.__dict__, "exit_multiple": D(3)})).value
    assert r.wiped_out and r.bridge_check == eur(-121)


def test_debt_at_or_above_price_is_missing():
    r = lbo(LboInputs(**{**BASE.__dict__, "leverage": D(10)}))
    assert r.value is None and "equity" in r.missing_reason


def test_sensitivity_centre_is_the_base_case():
    grid = lbo_sensitivity(BASE)
    assert len(grid) == len(MULTIPLE_STEPS) and all(len(row) == len(MULTIPLE_STEPS) for row in grid)
    assert grid[2][2].value == lbo(BASE).value.irr
    # buying cheaper (row 0, entry 8x) or selling dearer (column 4, exit 12x) both raise the IRR
    assert grid[0][2].value > grid[2][2].value < grid[2][4].value
