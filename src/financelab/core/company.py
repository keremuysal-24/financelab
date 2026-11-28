"""Turn raw XBRL facts (one row per filing) into one figure per fiscal year. Pure functions.

Facts are plain dicts with the financial_facts column names.
"""

from datetime import date
from decimal import Decimal

from financelab.core.values import Provenance, Tagged

# Ordered fallbacks: companies tag the same line differently, and switch tags over the years.
LINE_ITEMS: dict[str, tuple[str, ...]] = {
    "revenue": ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"),
    "ebit": ("OperatingIncomeLoss",),  # operating income, used as EBIT
    "pretax_income": (
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
    ),
    "income_tax": ("IncomeTaxExpenseBenefit",),
    "d_and_a": ("DepreciationDepletionAndAmortization", "DepreciationAndAmortization",
                "DepreciationAmortizationAndAccretionNet"),
    "capex": ("PaymentsToAcquirePropertyPlantAndEquipment",),
    "change_in_nwc": ("IncreaseDecreaseInOperatingCapital",),
    "long_term_debt": ("LongTermDebt",),
    "long_term_debt_noncurrent": ("LongTermDebtNoncurrent",),
    "long_term_debt_current": ("LongTermDebtCurrent",),
    "short_term_borrowings": ("ShortTermBorrowings",),
    "commercial_paper": ("CommercialPaper",),
    "finance_lease": ("FinanceLeaseLiability",),
    "cash": ("CashAndCashEquivalentsAtCarryingValue",),
    "marketable_securities": ("MarketableSecuritiesCurrent",),
    "minority_interest": ("MinorityInterest",),
    "diluted_shares": ("WeightedAverageNumberOfDilutedSharesOutstanding",),
    "interest_expense": ("InterestExpense",),
    "assets_current": ("AssetsCurrent",),
    "liabilities_current": ("LiabilitiesCurrent",),
}

# Balance-sheet items are measured at one date (no period_start); everything else is a flow over a year.
INSTANT_ITEMS = frozenset({
    "long_term_debt", "long_term_debt_noncurrent", "long_term_debt_current", "short_term_borrowings",
    "commercial_paper", "finance_lease", "cash", "marketable_securities", "minority_interest",
    "assets_current", "liabilities_current",
})
ANNUAL_DAYS = range(350, 381)  # 52/53-week fiscal years land in here; quarters don't


def _qualifies(f: dict, instant: bool) -> bool:
    if instant:
        return f["period_start"] is None
    return f["period_start"] is not None and (f["period_end"] - f["period_start"]).days in ANNUAL_DAYS


def annual_series(facts: list[dict], item: str) -> dict[date, Tagged[Decimal]]:
    """One SOURCED value per fiscal year-end for a line item; years with no fact are simply absent."""
    concepts = LINE_ITEMS[item]
    instant = item in INSTANT_ITEMS
    latest: dict[tuple[str, date], dict] = {}  # (concept, period_end) -> latest-filed fact
    for f in facts:
        if f["concept"] not in concepts or not _qualifies(f, instant):
            continue
        key = (f["concept"], f["period_end"])
        if key not in latest or f["filed"] > latest[key]["filed"]:  # restatements: newest filing wins
            latest[key] = f

    series = {}
    for end in sorted({end for _, end in latest}):
        # fallback per period: a company may switch tags between years
        f = next(latest[(c, end)] for c in concepts if (c, end) in latest)
        series[end] = Tagged(f["value"], Provenance.SOURCED,
                             source=f"{f['concept']} in {f['form']} filed {f['filed']}: {f['source']}")
    return series


def is_usd(facts: list[dict]) -> bool:
    """False if any fact is in a currency other than USD (units like 'shares' aren't currencies)."""
    return not any(len(u := f["unit"]) == 3 and u.isalpha() and u.isupper() and u != "USD" for f in facts)
