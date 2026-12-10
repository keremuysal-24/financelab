"""Hand example (illustrative numbers): a US share gains R = 10% in a month while the dollar falls 20%
(S, dollars per euro, goes 1.00 -> 1.25, so a dollar is worth 0.80 euro).

unhedged  1.10 x 0.80 - 1 = -12%
hedged, equal rates      1 + 0.10 x 0.80 - 1 = +8%      (only the 10-cent gain was exposed)
hedged, i_EUR 2%, i_USD 4% (per month, to keep it visible): 1.02 / 1.04 + 0.08 - 1 = 0.98077 + 0.08 - 1 = +6.08%
"""

from datetime import date
from decimal import Decimal as D

from financelab.core.hedging import compare, month


def test_one_month_by_hand():
    unhedged, hedged = month(D("0.10"), D(1), D("1.25"), D(0), D(0))
    assert (unhedged, hedged) == (D("-0.12"), D("0.08"))
    _, hedged = month(D("0.10"), D(1), D("1.25"), D("0.02"), D("0.04"))
    assert round(hedged, 4) == D("0.0608")  # the 2-point rate gap is the cost of hedging


def test_flat_currency_and_equal_rates_make_all_three_the_same():
    months = [date(2025, m, 1) for m in range(1, 13)]
    local = {m: D("0.01") * (1 if m.month % 2 else -1) for m in months}
    fx = {date(2024, 12, 1): D("1.1"), **{m: D("1.1") for m in months}}
    rates = {m: D("0.002") for m in months}
    c = compare(local, fx, rates, rates).value
    assert c.months == 12 and c.start == date(2025, 1, 1)
    assert c.unhedged == c.local and c.hedged == c.local
    assert c.currency_effect == 0 and c.hedge_carry == 0


def test_too_few_months_is_missing():
    m = date(2025, 1, 1)
    r = compare({m: D("0.01")}, {date(2024, 12, 1): D(1), m: D(1)}, {m: D(0)}, {m: D(0)})
    assert r.value is None and "only 1 months" in r.missing_reason
