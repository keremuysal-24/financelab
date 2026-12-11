"""Guide 8.9b worked example, illustrative: Tech 60%/10% vs 50%/8%, Energy 40%/2% vs 50%/4%."""

from decimal import Decimal as D

from financelab.core.attribution import SectorInput, brinson

ROWS = [SectorInput("Tech", D("0.6"), D("0.10"), D("0.5"), D("0.08")),
        SectorInput("Energy", D("0.4"), D("0.02"), D("0.5"), D("0.04"))]


def test_brinson_hand_example():
    r = brinson(ROWS).value
    tech, energy = r.sectors
    assert (tech.allocation, tech.selection, tech.interaction) == (D("0.008"), D("0.01"), D("0.002"))
    assert (energy.allocation, energy.selection, energy.interaction) == (D("-0.004"), D("-0.01"), D("0.002"))
    assert (r.allocation, r.selection, r.interaction) == (D("0.004"), D("0"), D("0.004"))
    assert (r.portfolio_return, r.benchmark_return, r.active_return) == (D("0.068"), D("0.06"), D("0.008"))
    assert r.reconciles


def test_weights_must_sum_to_100():
    bad = [ROWS[0], SectorInput("Energy", D("0.3"), D("0.02"), D("0.5"), D("0.04"))]
    assert brinson(bad).missing_reason == "Portfolio weights sum to 90.00%, not 100%"
