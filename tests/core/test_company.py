"""All figures here are illustrative, not real company data."""

from datetime import date
from decimal import Decimal

from financelab.core.company import IFRS_LINE_ITEMS, LINE_ITEMS, YearFigures, _operating_wc, annual_series
from financelab.core.values import Provenance

URL = "https://www.sec.gov/Archives/edgar/data/42/x/"


def fact(concept="Revenues", value=100, start=date(2024, 1, 1), end=date(2024, 12, 31),
         filed=date(2025, 2, 1), unit="USD", form="10-K", fy=2024):
    return dict(company_id="0000000042", taxonomy="us-gaap", concept=concept, unit=unit, period_start=start,
                period_end=end, fiscal_year=fy, fiscal_period="FY", form=form, accession="a",
                filed=filed, value=Decimal(value), provenance="SOURCED", source=URL)


def test_restated_value_uses_latest_filing():
    s = annual_series([fact(value=100), fact(value=105, filed=date(2026, 2, 1))], "revenue")
    assert s[date(2024, 12, 31)].value == Decimal(105)
    assert "filed 2026-02-01" in s[date(2024, 12, 31)].source


def test_keys_by_period_end_not_fy():
    facts = [fact(value=90, start=date(2023, 1, 1), end=date(2023, 12, 31)), fact(value=100)]  # both fy=2024
    s = annual_series(facts, "revenue")
    assert {d: t.value for d, t in s.items()} == {date(2023, 12, 31): 90, date(2024, 12, 31): 100}


def test_quarter_ignored():
    assert annual_series([fact(start=date(2024, 10, 1))], "revenue") == {}  # 91 days


def test_fallback_is_per_period():
    rfc = "RevenueFromContractWithCustomerExcludingAssessedTax"
    facts = [
        fact(value=50, start=date(2018, 1, 1), end=date(2018, 12, 31)),
        fact(rfc, value=51, start=date(2018, 1, 1), end=date(2018, 12, 31)),
        fact(rfc, value=100),
    ]
    s = annual_series(facts, "revenue")
    assert s[date(2018, 12, 31)].value == 50 and s[date(2018, 12, 31)].source.startswith("Revenues ")
    assert s[date(2024, 12, 31)].value == 100 and s[date(2024, 12, 31)].source.startswith(rfc)


def test_fallback_concept_and_source_named():
    rfc = "RevenueFromContractWithCustomerExcludingAssessedTax"
    t = annual_series([fact(rfc)], "revenue")[date(2024, 12, 31)]
    assert t.provenance is Provenance.SOURCED
    assert t.source == f"{rfc} in 10-K filed 2025-02-01: {URL}"


def test_missing_item_empty():
    assert annual_series([fact()], "capex") == {}


def test_balance_sheet_item_uses_instants():
    cash = [fact("CashAndCashEquivalentsAtCarryingValue", 30, start=None),
            fact("CashAndCashEquivalentsAtCarryingValue", 99)]  # a duration fact can't be a balance
    assert {d: t.value for d, t in annual_series(cash, "cash").items()} == {date(2024, 12, 31): 30}


def test_flow_item_ignores_instants():
    assert annual_series([fact(start=None)], "revenue") == {}



def test_line_items_are_all_fetched():
    # every concept core asks for must be one ingestion stores, or it can never be found
    from financelab.ingestion.edgar import WANTED_CONCEPTS

    wanted = {c for cs in WANTED_CONCEPTS.values() for c in cs}
    assert {c for cs in LINE_ITEMS.values() for c in cs} <= wanted


# --- Task 4: history, drivers, debt (all figures illustrative, years end 31 Dec) ---

import pytest  # noqa: E402

from financelab.core.company import (  # noqa: E402
    INSTANT_ITEMS, cost_of_debt, gross_debt, growth_warning, historical_drivers, history, net_debt,
    net_debt_lines,
)
from financelab.core.values import Money, Tagged  # noqa: E402


def year_facts(year: int, **items) -> list[dict]:
    """Facts for one fiscal year ending 31 Dec, one per given line item (first concept in its list)."""
    out = []
    for item, value in items.items():
        start = None if item in INSTANT_ITEMS else date(year, 1, 1)
        out.append(fact(LINE_ITEMS[item][0], value, start=start, end=date(year, 12, 31)))
    return out


BASE = dict(revenue=100, ebit=20, income_tax=5, pretax_income=20, d_and_a=5, capex=6, change_in_nwc=1)


def test_fcff_year():
    (y,) = history(year_facts(2024, **BASE))
    assert y.tax_rate.value == Decimal("0.25")
    assert y.fcff.value == Money(Decimal(13), "USD")  # 20 x 0.75 + 5 - 6 - 1


def test_nwc_fallback_from_balance_sheet():
    no_nwc = {k: v for k, v in BASE.items() if k != "change_in_nwc"}
    facts = (year_facts(2023, assets_current=50, cash=10, liabilities_current=30, long_term_debt_current=5)
             + year_facts(2024, assets_current=60, cash=12, liabilities_current=33, long_term_debt_current=5, **no_nwc))
    y = history(facts)[-1]
    assert y.change_in_nwc.value == Decimal(5)  # operating WC 15 -> 20
    assert y.fcff.value == Money(Decimal(9), "USD")  # 15 + 5 - 6 - 5


def three_years(overrides: dict | None = None):
    rows = {2022: dict(BASE, revenue=100, ebit=20), 2023: dict(BASE, revenue=110, ebit=22),
            2024: dict(BASE, revenue=121, ebit=Decimal("24.2"))}
    for year, items in (overrides or {}).items():
        rows[year] = items
    return [f for year, items in rows.items() for f in year_facts(year, **items)]


def test_drivers_average():
    d = historical_drivers(history(three_years()))
    assert d.start_growth.value == pytest.approx(Decimal("0.10"))  # (121/100)^(1/2) - 1
    assert d.ebit_margin.value == Decimal("0.20")
    assert "2022-12-31, 2023-12-31, 2024-12-31" in d.ebit_margin.source


def test_missing_capex_one_year():
    hist = history(three_years({2023: {k: v for k, v in dict(BASE, revenue=110, ebit=22).items() if k != "capex"}}))
    assert hist[1].fcff.value is None and "capex" in hist[1].fcff.missing_reason
    assert hist[0].fcff.value is not None and hist[2].fcff.value is not None
    d = historical_drivers(hist)
    assert d.capex_pct.value == (Decimal(6) / 100 + Decimal(6) / 121) / 2
    assert "2022-12-31, 2024-12-31" in d.capex_pct.source


def test_driver_missing_everywhere():
    no_capex = {k: v for k, v in BASE.items() if k != "capex"}
    d = historical_drivers(history(three_years({y: dict(no_capex, revenue=100 + y - 2022) for y in (2022, 2023, 2024)})))
    assert d.capex_pct.value is None and "enter it yourself" in d.capex_pct.missing_reason


def test_growth_warning():
    assert growth_warning(Decimal("0.16"))
    assert growth_warning(Decimal("0.15")) is None


def test_net_debt():
    (y,) = history(year_facts(2024, long_term_debt=100, finance_lease=10, cash=30))
    assert gross_debt(y).value == Money(Decimal(110), "USD")
    nd = net_debt(y)
    assert nd.value == Money(Decimal(80), "USD")
    assert "finance_lease" in nd.source and "commercial_paper" not in nd.source  # absent pieces aren't 0


def test_net_debt_lines_match_net_debt():
    # bridge lines: -100 debt, -10 finance lease, +30 cash; they sum to minus net debt (80)
    (y,) = history(year_facts(2024, long_term_debt=100, finance_lease=10, cash=30, operating_lease=40))
    lines = net_debt_lines(y)
    assert [(l.label, l.amount.value.amount) for l in lines] == [
        ("long_term_debt", -100), ("finance_lease", -10), ("cash", 30)]  # operating lease is not a line
    assert sum(l.amount.value.amount for l in lines) == -net_debt(y).value.amount


def test_net_debt_uses_noncurrent_plus_current():
    (y,) = history(year_facts(2024, long_term_debt_noncurrent=70, long_term_debt_current=20, cash=10))
    assert net_debt(y).value == Money(Decimal(80), "USD")


def test_interest_falls_back_to_nonoperating_tag():
    # filers like MSFT moved from InterestExpense to InterestExpenseNonoperating; 3 on debt 50 -> 6%
    facts = year_facts(2024, long_term_debt=50) + [fact("InterestExpenseNonoperating", 3)]
    (y,) = history(facts)
    assert y["interest_expense"].value == 3 and "InterestExpenseNonoperating" in y["interest_expense"].source
    assert cost_of_debt(y["interest_expense"], gross_debt(y), gross_debt(y)).value == Decimal("0.06")


def test_d_and_a_from_parts_when_no_total():
    # no total D&A tag: depreciation 4 + amortisation of intangibles 1 = 5, so FCFF stays 20 x 0.75 + 5 - 6 - 1 = 13
    no_da = {k: v for k, v in BASE.items() if k != "d_and_a"}
    (y,) = history(year_facts(2024, depreciation=4, amortization=1, **no_da))
    assert y["d_and_a"].value == 5 and y["d_and_a"].provenance is Provenance.CALCULATED
    assert y.fcff.value == Money(Decimal(13), "USD")


def test_d_and_a_parts_need_both():
    no_da = {k: v for k, v in BASE.items() if k != "d_and_a"}
    (y,) = history(year_facts(2024, depreciation=4, **no_da))  # amortisation unknown: not treated as 0
    assert y["d_and_a"].value is None and y.fcff.value is None


def test_reported_d_and_a_beats_parts():
    (y,) = history(year_facts(2024, depreciation=4, amortization=1, **BASE))
    assert y["d_and_a"].value == 5 and y["d_and_a"].provenance is Provenance.SOURCED


def test_cost_of_debt():
    usd = lambda x: Tagged(Money(Decimal(x), "USD"), Provenance.CALCULATED)
    interest = lambda x: Tagged(Decimal(x), Provenance.SOURCED, source="s")
    assert cost_of_debt(interest(5), usd(90), usd(110)).value == Decimal("0.05")
    implausible = cost_of_debt(interest(50), usd(90), usd(110))
    assert implausible.value is None and "enter it yourself" in implausible.missing_reason


# --- Task 7: forecast (illustrative inputs) ---

from financelab.core.company import Drivers, forecast  # noqa: E402


def drivers(**overrides) -> Drivers:
    pct = lambda x: Tagged(Decimal(x), Provenance.ASSUMPTION)
    values = dict(start_growth="0.10", ebit_margin="0.20", tax_rate="0.25", d_and_a_pct="0.05",
                  capex_pct="0.05", nwc_pct_of_change="0.10") | overrides
    return Drivers(**{k: v if isinstance(v, Tagged) else pct(v) for k, v in values.items()})


def test_forecast_two_years():
    f = forecast(Money(Decimal(100), "USD"), drivers(), terminal_growth=Decimal("0.02"), years=2)
    assert f.provenance is Provenance.ESTIMATED
    # year 1: growth 10% -> revenue 110; 22 x 0.75 + 5.5 - 5.5 - 0.1 x 10 = 15.5
    # year 2: growth 2%  -> revenue 112.2; 22.44 x 0.75 + 5.61 - 5.61 - 0.1 x 2.2 = 16.61
    assert f.value == [Money(Decimal("15.5"), "USD"), Money(Decimal("16.61"), "USD")]


def test_forecast_growth_fades_linearly():
    f = forecast(Money(Decimal(100), "USD"), drivers(ebit_margin="1", tax_rate="0", d_and_a_pct="0",
                                                     capex_pct="0", nwc_pct_of_change="0"),
                 terminal_growth=Decimal("0.02"), years=5)
    # FCFF = revenue here; growth 10, 8, 6, 4, 2 %
    assert [m.amount for m in f.value] == [Decimal("110"), Decimal("118.8"), Decimal("125.928"),
                                           Decimal("130.96512"), Decimal("133.5844224")]


def test_forecast_missing_driver():
    gap = Tagged(None, Provenance.CALCULATED, missing_reason="no year has capex and revenue; enter it yourself")
    f = forecast(Money(Decimal(100), "USD"), drivers(capex_pct=gap), terminal_growth=Decimal("0.02"))
    assert f.value is None and f.missing_reason.startswith("capex_pct: no year has capex")


def test_shares_fall_back_to_basic_and_diluted():
    """Filers with no dilution (often loss-makers) tag one combined count; it is the diluted count."""
    combined = "WeightedAverageNumberOfShareOutstandingBasicAndDiluted"
    t = annual_series([fact(combined, value=10, unit="shares")], "diluted_shares")[date(2024, 12, 31)]
    assert t.value == 10 and t.source.startswith(combined)


# --- snapshot measures (illustrative figures) ---

from financelab.core.company import ebit_margin, net_debt_to_ebitda, revenue_cagr  # noqa: E402


def years_of_revenue(revenues) -> list:
    return history([f for i, r in enumerate(revenues) for f in year_facts(2021 + i, revenue=r)])


def test_revenue_cagr_three_periods():
    # 100 -> 133.1 over 3 years: (1.331)^(1/3) - 1 = 10%
    g = revenue_cagr(years_of_revenue([100, 110, 121, Decimal("133.1")]))
    assert abs(g.value - Decimal("0.1")) < Decimal("1e-12")  # a fractional power isn't exact
    assert g.provenance is Provenance.CALCULATED


def test_revenue_cagr_needs_four_years():
    g = revenue_cagr(years_of_revenue([110, 121, Decimal("133.1")]))
    assert g.value is None and "4 fiscal years" in g.missing_reason


def test_ebit_margin_latest_year():
    (y,) = history(year_facts(2024, revenue=100, ebit=20))
    assert ebit_margin(y).value == Decimal("0.2")


def test_net_debt_to_ebitda():
    # net debt 200 - 50 = 150; EBITDA 40 + 20 = 60; 150 / 60 = 2.5x
    (y,) = history(year_facts(2024, ebit=40, d_and_a=20, long_term_debt=200, cash=50))
    assert net_debt_to_ebitda(y).value == Decimal("2.5")


def test_net_debt_to_ebitda_negative_ebitda():
    (y,) = history(year_facts(2024, ebit=-30, d_and_a=10, long_term_debt=200, cash=50))
    r = net_debt_to_ebitda(y)
    assert r.value is None and "not positive" in r.missing_reason


def test_implied_start_growth_hand_checkable():
    # FCFF = 10% of revenue, 2 years, terminal growth 0, WACC 10%, no debt, 1 share:
    # revenue 100(1+g) both years -> EV = 10(1+g)/1.1 + 10(1+g)/1.21 + 100(1+g)/1.21 = 100(1+g)
    # so a price of 110 implies g = 10%
    from dataclasses import replace
    from financelab.core.valuation import dcf, implied
    usd = lambda x: Money(Decimal(x), "USD")
    d = drivers(ebit_margin="0.1", tax_rate="0", d_and_a_pct="0", capex_pct="0", nwc_pct_of_change="0")

    def value_at(g):
        fc = forecast(usd(100), replace(d, start_growth=Tagged(g, Provenance.ASSUMPTION)), Decimal(0), years=2)
        return dcf(fc.value, Decimal("0.10"), Decimal(0), usd(0), usd(0), Decimal(1))

    r = implied(value_at, usd(110), Decimal("-0.5"), Decimal("1"))
    assert abs(r.value - Decimal("0.10")) < Decimal("0.000001")


# --- debt tag changes (illustrative; KO moved to the "...AndCapitalLeaseObligations" tags from FY2024) ---

def lease_inclusive_debt(year: int, noncurrent, current) -> list[dict]:
    end = date(year, 12, 31)
    return [fact("LongTermDebtAndCapitalLeaseObligations", noncurrent, start=None, end=end),
            fact("LongTermDebtAndCapitalLeaseObligationsCurrent", current, start=None, end=end)]


def test_lease_inclusive_debt_tags_are_read_without_double_counting_leases():
    # 70 + 20 already includes finance leases, so the separately tagged lease (10) must not be added again
    (y,) = history(lease_inclusive_debt(2024, 70, 20) + year_facts(2024, finance_lease=10, cash=10))
    assert gross_debt(y).value == Money(Decimal(90), "USD")
    assert net_debt(y).value == Money(Decimal(80), "USD")  # 90 - 10 cash
    assert [l.label for l in net_debt_lines(y)] == ["long_term_debt_noncurrent", "long_term_debt_current", "cash"]


def test_long_term_debt_that_vanishes_is_missing_not_zero():
    # 2023 reports 100 of long-term debt; 2024 reports none: repaid or re-tagged? The data can't say.
    *_, y = history(year_facts(2023, long_term_debt=100, cash=10) + year_facts(2024, cash=10))
    for t in (net_debt(y), gross_debt(y)):
        assert t.value is None and "2023-12-31" in t.missing_reason and "enter net debt" in t.missing_reason
    assert any(l.amount.value is None for l in net_debt_lines(y))


def test_long_term_debt_switching_to_noncurrent_plus_current_is_not_vanishing():
    *_, y = history(year_facts(2023, long_term_debt=100) + year_facts(2024, long_term_debt_noncurrent=90))
    assert net_debt(y).value == Money(Decimal(90), "USD")


def test_net_income_falls_back_to_available_to_common():
    (y,) = history([fact("NetIncomeLossAvailableToCommonStockholdersBasic", 7, start=date(2024, 1, 1),
                         end=date(2024, 12, 31))])
    assert y["net_income"].value == Decimal(7)


# --- IFRS debt and IFRS 16 leases (round numbers, worked through in the Finance Guide, section 3.6) ---

def ifrs_year(**items) -> list[YearFigures]:
    facts = [dict(fact(IFRS_LINE_ITEMS[k][0], v, start=None if k in INSTANT_ITEMS else date(2024, 1, 1)),
                  taxonomy="ifrs-full", unit="EUR", form="ESEF") for k, v in items.items()]
    return history(facts, line_items=IFRS_LINE_ITEMS, currency="EUR")


def test_ifrs_totals_plus_separate_leases():
    # the usual layout: 400 + 50 borrowings, leases 30 + 10 on their own lines, cash 90 -> net debt 400
    (y,) = ifrs_year(long_term_debt_noncurrent=400, short_term_borrowings=50, lease_noncurrent=30, lease_current=10,
                     cash=90)
    assert gross_debt(y).value == Money(Decimal(490), "EUR")
    assert net_debt(y).value == Money(Decimal(400), "EUR")


def test_ifrs_subtotal_holding_the_leases_is_not_counted_twice():
    # Wolters-style: LongtermBorrowings 430 = bonds 300 + other 100 + non-current leases 30.
    # Debt = 430 + current bonds 50 + current other 20 + current leases 10 = 510; net of cash 90 -> 420
    (y,) = ifrs_year(long_term_debt_noncurrent=430, bonds_noncurrent=300, other_borrowings_noncurrent=100,
                     lease_noncurrent=30, bonds_current=50, other_borrowings_current=20, lease_current=10, cash=90)
    assert y.debt_warning is None
    assert gross_debt(y).value == Money(Decimal(510), "EUR")
    assert net_debt(y).value == Money(Decimal(420), "EUR")
    assert [l.label for l in net_debt_lines(y)] == [
        "long_term_debt_noncurrent", "bonds_current", "other_borrowings_current", "lease_current", "cash"]


def test_ifrs_subtotal_without_the_leases_adds_them():
    # LongtermBorrowings 400 = bonds 300 + other 100 exactly, so the 30 of leases come on top: 400 + 30 + 10 = 440
    (y,) = ifrs_year(long_term_debt_noncurrent=400, bonds_noncurrent=300, other_borrowings_noncurrent=100,
                     lease_noncurrent=30, lease_current=10)
    assert gross_debt(y).value == Money(Decimal(440), "EUR")


def test_ifrs_subtotal_that_does_not_tie_asks_for_net_debt():
    # 999 is neither 400 (the lines) nor 430 (lines + leases): no guess, the user enters net debt
    (y,) = ifrs_year(long_term_debt_noncurrent=999, bonds_noncurrent=300, other_borrowings_noncurrent=100,
                     lease_noncurrent=30, cash=90)
    assert "don't tie to their detail lines (400)" in y.debt_warning
    assert net_debt(y).value is None and "enter net debt yourself" in net_debt(y).missing_reason


def test_ifrs_working_capital_strips_current_debt_and_leases():
    # current assets 200 - cash 90 = 110; current liabilities 150 - bonds 50 - other 20 - leases 10 = 70 -> 40
    (y,) = ifrs_year(assets_current=200, liabilities_current=150, cash=90, bonds_current=50,
                     other_borrowings_current=20, lease_current=10)
    assert _operating_wc(y.figures) == 40


def test_ifrs_capex_combined_tag_wins_over_parts():
    # illustrative: a combined line of 30 is the company's own total; the parts aren't added on top
    (y,) = ifrs_year(capex=30, capex_ppe=20, capex_intangibles=5)
    assert y["capex"].value == 30 and y["capex"].provenance == Provenance.SOURCED


def test_ifrs_capex_adds_ppe_and_intangibles():
    # PP&E 20 + capitalised software 5 = 25: software is amortised inside D&A, so its spending counts too
    (y,) = ifrs_year(capex_ppe=20, capex_intangibles=5)
    assert y["capex"].value == 25 and y["capex"].provenance == Provenance.CALCULATED


def test_ifrs_capex_without_an_intangibles_line_is_the_ppe_line():
    (y,) = ifrs_year(capex_ppe=20)
    assert y["capex"].value == 20 and y["capex"].provenance == Provenance.SOURCED
    (none,) = ifrs_year(revenue=100)
    assert none["capex"].value is None and none["capex"].missing_reason


def test_ifrs_reported_working_capital_used_when_it_ties():
    # illustrative: profit 100 + non-cash 50 - (working capital fell 10, i.e. -10) = 160 cash from operations
    (y,) = ifrs_year(profit_loss=100, noncash_adjustments=50, change_in_nwc=-10, cash_from_operations=160)
    assert y.change_in_nwc.value == -10 and y.change_in_nwc.provenance == Provenance.SOURCED


def test_ifrs_reported_working_capital_with_the_wrong_sign_is_not_used():
    # the same line tagged the other way round: 100 + 50 - 10 = 140, not the 160 reported -> fall back
    (y,) = ifrs_year(profit_loss=100, noncash_adjustments=50, change_in_nwc=10, cash_from_operations=160)
    assert y.change_in_nwc.value is None and "rebuild" in y.change_in_nwc.missing_reason
    (z,) = ifrs_year(change_in_nwc=-10)  # nothing to tie it to: not trusted either
    assert z.change_in_nwc.value is None


# --- diluted shares recovered from EPS (Guide 3.6): profit 1,000 million / diluted EPS 4.00 = 250 million shares ---

def _eps_facts(eps_unit: str) -> list[dict]:
    base = dict(taxonomy="ifrs-full", form="ESEF")
    return [dict(fact("Revenue", 5_000_000_000), **base, unit="EUR"),
            dict(fact("ProfitLossAttributableToOwnersOfParent", 1_000_000_000), **base, unit="EUR"),
            dict(fact("DilutedEarningsLossPerShare", "4.00"), **base, unit=eps_unit)]


def test_ifrs_diluted_shares_from_profit_and_eps():
    from financelab.core.company import implied_diluted_shares
    y = history(_eps_facts("EUR/shares"), line_items=IFRS_LINE_ITEMS, currency="EUR")[-1]
    shares = y["diluted_shares"]
    assert shares.value == Decimal(250_000_000) and shares.provenance.value == "CALCULATED" and "IAS 33" in shares.source
    assert implied_diluted_shares(Decimal(100), Decimal(0)).value is None  # zero EPS: no count, never a division error


def test_ifrs_eps_in_another_currency_is_not_used():
    shares = history(_eps_facts("AED/shares"), line_items=IFRS_LINE_ITEMS, currency="EUR")[-1]["diluted_shares"]
    assert shares.value is None and "AED/shares" in shares.missing_reason


def test_interest_without_debt_means_the_debt_is_missing():
    # 30 of interest but no debt line: cash alone must not turn into "net cash"
    (y,) = history(year_facts(2024, interest_expense=30, cash=50))
    assert "no debt" in y.debt_warning
    assert net_debt(y).value is None and gross_debt(y).value is None


def test_interest_too_high_for_the_debt_means_debt_is_missing():
    # only finance leases of 100 stored: interest 21 is 21% of them, above the 20% limit; 20 is not
    (y,) = history(year_facts(2024, interest_expense=21, finance_lease=100, cash=50))
    assert "21.0%" in y.debt_warning and net_debt(y).value is None
    (ok,) = history(year_facts(2024, interest_expense=20, finance_lease=100, cash=50))
    assert ok.debt_warning is None and net_debt(ok).value == Money(Decimal(50), "USD")
