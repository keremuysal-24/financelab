"""Turn raw XBRL facts (one row per filing) into one figure per fiscal year. Pure functions.

Facts are plain dicts with the financial_facts column names.
"""

from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal

from financelab.core.credit import leverage
from financelab.core.returns import cagr
from financelab.core.valuation import BridgeLine, claim, fcff
from financelab.core.values import Money, Provenance, Tagged

USD = "USD"  # SEC filers: EDGAR ingestion refuses any other reporting currency

# Ordered fallbacks: companies tag the same line differently, and switch tags over the years.
LINE_ITEMS: dict[str, tuple[str, ...]] = {
    "revenue": ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"),
    "ebit": ("OperatingIncomeLoss",),  # operating income, used as EBIT
    "pretax_income": (
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
    ),
    "income_tax": ("IncomeTaxExpenseBenefit",),
    "net_income": ("NetIncomeLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"),  # attributable to the parent's shareholders, the P/E numerator's match
    "d_and_a": ("DepreciationDepletionAndAmortization", "DepreciationAndAmortization",
                "DepreciationAmortizationAndAccretionNet"),
    # parts, for filers with no total D&A tag (e.g. MSFT tags its cash-flow total in its own taxonomy)
    "depreciation": ("Depreciation",),
    "amortization": ("AmortizationOfIntangibleAssets",),
    "capex": ("PaymentsToAcquirePropertyPlantAndEquipment",),
    "capex_ppe": (),  # IFRS parts only: see _capex
    "capex_intangibles": (),
    "change_in_nwc": ("IncreaseDecreaseInOperatingCapital",),
    "profit_loss": (),  # IFRS only: the cash-flow tie-out in _reported_wc_ties
    "noncash_adjustments": (),
    "cash_from_operations": (),
    # the "...AndCapitalLeaseObligations" tags (KO from FY2024) include finance leases: see _debt_parts
    "long_term_debt": ("LongTermDebt", "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities"),
    "long_term_debt_noncurrent": ("LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations"),
    "long_term_debt_current": ("LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent"),
    "short_term_borrowings": ("ShortTermBorrowings",),
    "commercial_paper": ("CommercialPaper",),
    "finance_lease": ("FinanceLeaseLiability",),
    "operating_lease": ("OperatingLeaseLiability",),  # memo only under US GAAP: see net_debt_lines
    "operating_lease_cost": ("OperatingLeaseCost",),  # ASC 842 straight-line cost, inside EBITDA: see core/comps.ifrs16_basis
    # IFRS-only detail lines (see IFRS_LINE_ITEMS); US GAAP filers report none of them
    "bonds_noncurrent": (), "notes_noncurrent": (), "other_borrowings_noncurrent": (),
    "bonds_current": (), "other_borrowings_current": (), "lease_noncurrent": (), "lease_current": (),
    "cash": ("CashAndCashEquivalentsAtCarryingValue",),
    "marketable_securities": ("MarketableSecuritiesCurrent",),
    "minority_interest": ("MinorityInterest",),
    "associates": ("EquityMethodInvestments",),  # carrying (book) value of 20-50% stakes
    "diluted_shares": ("WeightedAverageNumberOfDilutedSharesOutstanding",
                       "WeightedAverageNumberOfShareOutstandingBasicAndDiluted"),  # filers with no dilution
    "interest_expense": ("InterestExpense", "InterestExpenseNonoperating"),  # MSFT switched tags after FY2024
    "assets_current": ("AssetsCurrent",),
    "liabilities_current": ("LiabilitiesCurrent",),
}

# The same line items in the IFRS taxonomy (ESEF filings). Tags checked against 24 Dutch 2024 filings.
# An empty tuple means not mapped yet, so the item comes back missing with a reason, never 0.
IFRS_LINE_ITEMS: dict[str, tuple[str, ...]] = {
    "revenue": ("Revenue", "RevenueFromContractsWithCustomers"),
    "ebit": ("ProfitLossFromOperatingActivities",),  # IFRS has no defined "operating profit"; this is the company's own subtotal
    "pretax_income": ("ProfitLossBeforeTax",),
    "income_tax": ("IncomeTaxExpenseContinuingOperations",),
    "net_income": ("ProfitLossAttributableToOwnersOfParent", "ProfitLossAttributableToOrdinaryEquityHoldersOfParentEntity"),
    # the last two include impairments, so they can overstate D&A in a write-down year
    "d_and_a": ("DepreciationAndAmortisationExpense", "AdjustmentsForDepreciationAndAmortisationExpense",
                "DepreciationAmortisationAndImpairmentLossReversalOfImpairmentLossRecognisedInProfitOrLoss",
                "AdjustmentsForDepreciationAndAmortisationExpenseAndImpairmentLossReversalOfImpairmentLossRecognisedInProfitOrLoss"),
    "depreciation": (),
    "amortization": (),
    # CapEx includes capitalised software and development (intangibles): their amortisation is in D&A, so leaving
    # the spending out would overstate FCFF. A combined tag first (Wolters tags its own); else _capex adds the parts.
    "capex": ("wklPurchaseOfPropertyPlantAndEquipmentAndIntangibleAssets", "CapitalExpenditure",  # Wolters' own tags
              "PurchaseOfPropertyPlantAndEquipmentIntangibleAssetsOtherThanGoodwillInvestmentPropertyAndOtherNoncurrentAssets"),
    "capex_ppe": ("PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",),
    "capex_intangibles": ("PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities",),
    # positive = working capital grew (fcff's convention), but filers' signs vary: used only when it ties, see _change_in_nwc
    "change_in_nwc": ("IncreaseDecreaseInWorkingCapital",),
    "profit_loss": ("ProfitLoss",),
    "noncash_adjustments": ("AdjustmentsToReconcileProfitLossOtherThanChangesInWorkingCapital",),
    "cash_from_operations": ("CashFlowsFromUsedInOperations",),
    # Debt: most filers tag LongtermBorrowings + ShorttermBorrowings (or the current total), with IFRS 16
    # leases on their own lines. Some tag bonds/notes/other lines instead, and a LongtermBorrowings subtotal
    # that may already hold the non-current leases (Wolters Kluwer): _debt_parts reads the detail to tell.
    "long_term_debt": ("Borrowings",),  # all borrowings, current part included
    "long_term_debt_noncurrent": ("LongtermBorrowings",),
    "long_term_debt_current": ("CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings",),
    "short_term_borrowings": ("ShorttermBorrowings",),
    "commercial_paper": (),
    "finance_lease": ("LeaseLiabilities",),  # IFRS 16: every lease is on the balance sheet, so all of it is debt
    "operating_lease": (),  # no such split under IFRS 16
    "operating_lease_cost": (),  # IFRS 16 has no operating lease cost above EBITDA
    "bonds_noncurrent": ("NoncurrentPortionOfNoncurrentBondsIssued",),
    "notes_noncurrent": ("NoncurrentPortionOfNoncurrentNotesAndDebenturesIssued",),
    "other_borrowings_noncurrent": ("NoncurrentPortionOfOtherNoncurrentBorrowings",),
    "bonds_current": ("CurrentBondsIssuedAndCurrentPortionOfNoncurrentBondsIssued",),
    "other_borrowings_current": ("OtherCurrentBorrowingsAndCurrentPortionOfOtherNoncurrentBorrowings",),
    "lease_noncurrent": ("NoncurrentLeaseLiabilities",),
    "lease_current": ("CurrentLeaseLiabilities",),
    "cash": ("CashAndCashEquivalents",),
    "marketable_securities": (),
    "minority_interest": ("NoncontrollingInterests",),
    "associates": ("InvestmentAccountedForUsingEquityMethod", "InvestmentsInAssociatesAccountedForUsingEquityMethod"),
    "diluted_shares": ("AdjustedWeightedAverageShares",),  # IAS 33 diluted weighted average; few companies tag it
    "interest_expense": ("InterestExpense", "FinanceCosts"),  # FinanceCosts also holds lease and pension interest
    "assets_current": ("CurrentAssets",),
    "liabilities_current": ("CurrentLiabilities",),
}

# Balance-sheet items are measured at one date (no period_start); everything else is a flow over a year.
INSTANT_ITEMS = frozenset({
    "long_term_debt", "long_term_debt_noncurrent", "long_term_debt_current", "short_term_borrowings",
    "commercial_paper", "finance_lease", "operating_lease", "cash", "marketable_securities", "minority_interest",
    "associates", "bonds_noncurrent", "notes_noncurrent", "other_borrowings_noncurrent", "bonds_current",
    "other_borrowings_current", "lease_noncurrent", "lease_current",
    "assets_current", "liabilities_current",
})
ANNUAL_DAYS = range(350, 381)  # 52/53-week fiscal years land in here; quarters don't


def _qualifies(f: dict, instant: bool) -> bool:
    if instant:
        return f["period_start"] is None
    return f["period_start"] is not None and (f["period_end"] - f["period_start"]).days in ANNUAL_DAYS


def annual_series(facts: list[dict], item: str, line_items: dict = LINE_ITEMS) -> dict[date, Tagged[Decimal]]:
    """One SOURCED value per fiscal year-end for a line item; years with no fact are simply absent.

    `line_items` is LINE_ITEMS for US GAAP facts or IFRS_LINE_ITEMS for ESEF facts.
    """
    concepts = line_items[item]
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


# --- one fiscal year, and the history built from it ---


def _absent(item: str, report: str) -> Tagged:
    return Tagged(None, Provenance.SOURCED, source=report, missing_reason=f"no {report} figure for {item}")


def _calc_missing(reason: str) -> Tagged:
    return Tagged(None, Provenance.CALCULATED, missing_reason=reason)


@dataclass(frozen=True)
class YearFigures:
    period_end: date
    figures: dict[str, Tagged[Decimal]]  # every LINE_ITEMS key; absent ones carry a missing_reason
    change_in_nwc: Tagged[Decimal]  # reported, or rebuilt from the balance sheet
    tax_rate: Tagged[Decimal]
    fcff: Tagged[Money]
    currency: str  # every amount above is in the company's reporting currency
    debt_warning: str | None = None  # why this year's debt can't be trusted; net and gross debt are then missing

    def __getitem__(self, item: str) -> Tagged[Decimal]:
        return self.figures[item]


def _d_and_a(f: dict[str, Tagged]) -> Tagged[Decimal]:
    """Reported total D&A, else depreciation + amortisation of intangibles; both parts needed, absent isn't 0."""
    if f["d_and_a"].value is not None or f["depreciation"].value is None or f["amortization"].value is None:
        return f["d_and_a"]
    return Tagged(f["depreciation"].value + f["amortization"].value, Provenance.CALCULATED,
                  source="Depreciation + AmortizationOfIntangibleAssets (no total D&A tag); "
                         "may miss other non-cash items in the cash-flow line")


def _capex(f: dict[str, Tagged]) -> Tagged[Decimal]:
    """Reported combined CapEx, else PP&E purchases + intangible-asset purchases (IFRS filers that tag them apart)."""
    if f["capex"].value is not None or f["capex_ppe"].value is None:
        return f["capex"]
    if f["capex_intangibles"].value is None:  # no intangibles line presented: PP&E is all the CapEx reported
        return Tagged(f["capex_ppe"].value, Provenance.SOURCED, source=f["capex_ppe"].source)
    return Tagged(f["capex_ppe"].value + f["capex_intangibles"].value, Provenance.CALCULATED,
                  source="PurchaseOfPropertyPlantAndEquipment + PurchaseOfIntangibleAssets (investing cash flows)")


def _operating_wc(f: dict[str, Tagged]) -> Decimal | None:
    """(current assets - cash - securities) - (current liabilities - debt inside them). Optional pieces may be absent."""
    if any(f[k].value is None for k in ("assets_current", "cash", "liabilities_current")):
        return None
    v = lambda k: f[k].value or Decimal(0)  # optional parts: not reported means nothing to strip out
    assets = f["assets_current"].value - f["cash"].value - v("marketable_securities")
    current_debt = (v("long_term_debt_current") if f["long_term_debt_current"].value is not None
                    else sum(v(k) for k in CURRENT_LINES))  # the same choice _debt_parts makes
    liabilities = (f["liabilities_current"].value - current_debt - v("short_term_borrowings")
                   - v("commercial_paper") - v("lease_current"))
    return assets - liabilities


def _reported_wc_ties(f: dict[str, Tagged]) -> bool:
    """profit + non-cash adjustments - increase in working capital = cash from operations (within 0.1%).

    Proves the reported line's sign: a filer that tagged it the other way round fails this.
    """
    parts = [f[k].value for k in ("profit_loss", "noncash_adjustments", "change_in_nwc", "cash_from_operations")]
    if any(v is None for v in parts):
        return False
    profit, adjustments, increase, cash = parts
    return abs(profit + adjustments - increase - cash) <= abs(cash) / 1000


def _change_in_nwc(f: dict[str, Tagged], prev: dict[str, Tagged] | None, verify: bool = False) -> Tagged[Decimal]:
    """The reported change (US: as tagged; IFRS (`verify`): only if it ties to the cash flow statement), else the
    balance-sheet rebuild, which also moves with acquisitions, disposals and exchange rates."""
    reported = f["change_in_nwc"]
    if reported.value is not None and (not verify or _reported_wc_ties(f)):
        # positive when working capital grows, fcff's convention
        return reported if not verify else Tagged(
            reported.value, Provenance.SOURCED, source=f"{reported.source} (ties: profit + non-cash adjustments "
                                                        "- this = cash from operations)")
    note = "; the reported line doesn't tie to cash from operations" if reported.value is not None else ""
    now, before = _operating_wc(f), _operating_wc(prev) if prev else None
    if now is None or before is None:
        return _calc_missing("no usable reported change in working capital, and the balance sheet can't rebuild it")
    return Tagged(now - before, Provenance.CALCULATED,
                  source="change in (current assets - cash - securities) - (current liabilities - short-term debt)" + note)


def _tax_rate(f: dict[str, Tagged]) -> Tagged[Decimal]:
    tax, pretax = f["income_tax"].value, f["pretax_income"].value
    if tax is None or pretax is None:
        return _calc_missing("needs income tax and pretax income")
    if pretax <= 0:
        return _calc_missing("pretax income is not positive, so there is no meaningful tax rate")
    return Tagged(tax / pretax, Provenance.CALCULATED, source="income tax / pretax income")


def _fcff(f: dict[str, Tagged], tax_rate: Tagged, nwc: Tagged, currency: str) -> Tagged[Money]:
    inputs = {"ebit": f["ebit"], "tax_rate": tax_rate, "d_and_a": f["d_and_a"], "capex": f["capex"],
              "change_in_nwc": nwc}
    for name, t in inputs.items():
        if t.value is None:
            return _calc_missing(f"{name} missing: {t.missing_reason}")
    money = lambda k: Money(f[k].value, currency)
    return fcff(money("ebit"), tax_rate.value, money("d_and_a"), money("capex"), Money(nwc.value, currency))


def implied_diluted_shares(profit_to_owners: Decimal, diluted_eps: Decimal) -> Tagged[Decimal]:
    """IAS 33 turned around: diluted shares = profit attributable to owners of the parent / diluted EPS."""
    if diluted_eps == 0:
        return _calc_missing("diluted EPS is zero, so the share count can't be recovered from it")
    return Tagged(profit_to_owners / diluted_eps, Provenance.CALCULATED)


def _shares_from_eps(facts: list[dict], currency: str) -> dict[date, Tagged[Decimal]]:
    """Diluted shares per year from profit to owners / diluted EPS, both tagged in the reporting currency.
    A year whose EPS is tagged only in another currency gets a missing reason: never converted, never assumed."""
    def series(concept: str, unit: str) -> dict[date, Tagged[Decimal]]:
        return annual_series([f for f in facts if f["unit"] == unit], "x", {"x": (concept,)})
    profit = series("ProfitLossAttributableToOwnersOfParent", currency)
    eps = series("DilutedEarningsLossPerShare", f"{currency}/shares")
    other = {f["period_end"]: f["unit"] for f in facts
             if f["concept"] == "DilutedEarningsLossPerShare" and f["unit"] != f"{currency}/shares"}
    out = {}
    for end in profit.keys() | other.keys():
        if end in profit and end in eps:
            n = implied_diluted_shares(profit[end].value, eps[end].value)
            out[end] = n if n.value is None else replace(n, source=(
                f"profit to owners {profit[end].value:,.0f} / diluted EPS {eps[end].value} (IAS 33; EPS rounded to the cent, "
                f"about ±0.1%): {eps[end].source}"))
        elif end in other and end not in eps:
            out[end] = _calc_missing(f"no share count tagged, and diluted EPS is tagged in {other[end]}, not "
                                     f"{currency}/shares: not used (type the diluted shares instead)")
    return out


def history(facts: list[dict], years: int = 5, line_items: dict = LINE_ITEMS, currency: str = USD) -> list[YearFigures]:
    """The most recent `years` fiscal years, oldest first.

    US GAAP facts (the defaults) or ESEF facts (IFRS_LINE_ITEMS and the company's reporting currency).
    """
    report = "ESEF annual report" if line_items is IFRS_LINE_ITEMS else "10-K"
    series = {item: annual_series(facts, item, line_items) for item in line_items}
    ends = sorted({end for s in series.values() for end in s})
    per_year = {end: {item: series[item].get(end) or _absent(item, report) for item in line_items} for end in ends}
    if line_items is IFRS_LINE_ITEMS:  # most ESEF filers tag EPS but no share count: recover it (Guide 3.6)
        implied = _shares_from_eps(facts, currency)
        for end in ends:
            if per_year[end]["diluted_shares"].value is None and end in implied:
                per_year[end]["diluted_shares"] = implied[end]
    out = []
    for i, end in enumerate(ends):
        f = per_year[end]
        f["d_and_a"] = _d_and_a(f)
        f["capex"] = _capex(f)
        nwc = _change_in_nwc(f, per_year[ends[i - 1]] if i else None, verify=line_items is IFRS_LINE_ITEMS)
        tax = _tax_rate(f)
        warning = _tie_out_warning(f) or _interest_warning(f) or (_debt_warning(per_year[ends[i - 1]], f, ends[i - 1]) if i else None)
        out.append(YearFigures(end, f, nwc, tax, _fcff(f, tax, nwc, currency), currency, warning))
    return out[-years:]


# --- drivers: the past ratios a forecast starts from ---


@dataclass(frozen=True)
class Drivers:
    start_growth: Tagged[Decimal]
    ebit_margin: Tagged[Decimal]
    tax_rate: Tagged[Decimal]
    d_and_a_pct: Tagged[Decimal]
    capex_pct: Tagged[Decimal]
    nwc_pct_of_change: Tagged[Decimal]


def _fy_list(years: list[YearFigures]) -> str:
    return ", ".join(str(y.period_end) for y in years)


def _average(window: list[YearFigures], name: str, value) -> Tagged[Decimal]:
    """Mean of value(year) over the years where it exists; the source says which years."""
    used = [(y, v) for y in window if (v := value(y)) is not None]
    if not used:
        return _calc_missing(f"no year has {name}; enter it yourself")
    mean = sum(v for _, v in used) / len(used)
    return Tagged(mean, Provenance.CALCULATED, source=f"average over FY ending {_fy_list([y for y, _ in used])}")


def _share_of_revenue(item: str):
    def ratio(y: YearFigures) -> Decimal | None:
        num, rev = y[item].value, y["revenue"].value
        return num / rev if num is not None and rev else None
    return ratio


def historical_drivers(hist: list[YearFigures], window: int = 3) -> Drivers:
    w = hist[-window:]

    first, last = w[0]["revenue"].value, w[-1]["revenue"].value
    if len(w) < 2 or first is None or last is None:
        growth = _calc_missing(f"needs revenue in the first and last of FY ending {_fy_list(w)}; enter it yourself")
    else:
        g = cagr(Money(first, w[0].currency), Money(last, w[-1].currency), Decimal(len(w) - 1))
        growth = (Tagged(g.value, Provenance.CALCULATED, source=f"revenue CAGR over FY ending {_fy_list(w)}")
                  if g.value is not None else _calc_missing(f"{g.missing_reason}; enter it yourself"))

    # ΔNWC per extra dollar of revenue, pooled over the window: per-year ratios explode when revenue barely moves
    pairs = [(y, y.change_in_nwc.value, y["revenue"].value - p["revenue"].value)
             for p, y in zip(hist, hist[1:]) if y in w
             and None not in (y.change_in_nwc.value, y["revenue"].value, p["revenue"].value)]
    rev_change = sum(d for _, _, d in pairs)
    if not pairs:
        nwc = _calc_missing("no year has both a working-capital change and a revenue change; enter it yourself")
    elif rev_change <= 0:
        nwc = _calc_missing(f"revenue did not grow over FY ending {_fy_list([y for y, _, _ in pairs])}; enter it yourself")
    else:
        nwc = Tagged(sum(n for _, n, _ in pairs) / rev_change, Provenance.CALCULATED,
                     source=f"total ΔNWC / total revenue change over FY ending {_fy_list([y for y, _, _ in pairs])}")

    return Drivers(
        start_growth=growth,
        ebit_margin=_average(w, "EBIT and revenue", _share_of_revenue("ebit")),
        tax_rate=_average(w, "a tax rate", lambda y: y.tax_rate.value),
        d_and_a_pct=_average(w, "D&A and revenue", _share_of_revenue("d_and_a")),
        capex_pct=_average(w, "capex and revenue", _share_of_revenue("capex")),
        nwc_pct_of_change=nwc,
    )


def growth_warning(g: Decimal) -> str | None:
    if g > Decimal("0.15"):
        return f"starting growth of {g:.1%} is above 15%; growth that high rarely lasts five more years"
    return None


# --- debt ---

DEBT_ITEMS = ("short_term_borrowings", "commercial_paper")  # leases: see _lease_parts
CASH_ITEMS = ("cash", "marketable_securities")
# IFRS borrowings line by line, for filers that tag the detail instead of (or under) a total
NONCURRENT_LINES = ("bonds_noncurrent", "notes_noncurrent", "other_borrowings_noncurrent")
CURRENT_LINES = ("bonds_current", "other_borrowings_current")


MAX_INTEREST_RATE = Decimal("0.20")  # interest / debt above this is implausible
LONG_TERM = ("long_term_debt", "long_term_debt_noncurrent", "long_term_debt_current")


def _debt_warning(prev: dict[str, Tagged], now: dict[str, Tagged], prev_end: date) -> str | None:
    """Long-term debt reported last year but absent now: repaid or re-tagged, the data can't say. Never assume 0."""
    if any(prev[k].value is not None for k in LONG_TERM) and all(now[k].value is None for k in LONG_TERM):
        return (f"long-term debt was reported for {prev_end} but not for this year; it may have been repaid or "
                "moved to a tag FinanceLab doesn't read. Check the annual report and enter net debt yourself")
    return None


def _present(y, keys: tuple[str, ...]) -> list[str]:
    return [k for k in keys if y[k].value is not None]


def _leases_in_long_term(y) -> bool:
    """IFRS: True when LongtermBorrowings = its detail lines + the non-current lease liabilities."""
    total, lease, lines = y["long_term_debt_noncurrent"].value, y["lease_noncurrent"].value, _present(y, NONCURRENT_LINES)
    return total is not None and lease is not None and bool(lines) and total == sum(y[k].value for k in lines) + lease


def _tie_out_warning(f: dict[str, Tagged]) -> str | None:
    """IFRS tie-out: a LongtermBorrowings subtotal must equal its detail lines, with or without the leases."""
    total, lines = f["long_term_debt_noncurrent"].value, _present(f, NONCURRENT_LINES)
    if total is None or not lines or total == (s := sum(f[k].value for k in lines)) or _leases_in_long_term(f):
        return None
    return (f"long-term borrowings ({total:,.0f}) don't tie to their detail lines ({s:,.0f}), with or without "
            "lease liabilities; check the annual report and enter net debt yourself")


def _interest_warning(f: dict[str, Tagged]) -> str | None:
    """Interest far too high for the reported debt: some borrowings carry tags FinanceLab doesn't read."""
    interest, parts = f["interest_expense"].value, _debt_parts(f)
    debt = sum(f[k].value for k in parts)
    if interest is None or interest <= 0 or interest <= MAX_INTEREST_RATE * debt:
        return None
    seen = f"is {interest / debt:.1%} of the debt found ({debt:,.0f})" if debt > 0 else "was paid but no debt was found"
    return (f"interest expense of {interest:,.0f} {seen}, so some debt is probably missing from the stored figures "
            "(or was repaid during the year). Check the annual report and enter net debt yourself")


def _lease_parts(y, us_leases_inside: bool) -> list[str]:
    if us_leases_inside:
        return []
    if _leases_in_long_term(y):
        return _present(y, ("lease_current",))  # the non-current part is already in LongtermBorrowings
    if y["finance_lease"].value is not None:
        return ["finance_lease"]  # a total: US finance leases, or all IFRS 16 leases
    return _present(y, ("lease_noncurrent", "lease_current"))


def _debt_parts(y: YearFigures | dict[str, Tagged]) -> list[str]:
    if y["long_term_debt"].value is not None:
        long_term = ["long_term_debt"]  # already includes the current portion
    else:  # a total when tagged, else its IFRS detail lines
        long_term = ((_present(y, ("long_term_debt_noncurrent",)) or _present(y, NONCURRENT_LINES))
                     + (_present(y, ("long_term_debt_current",)) or _present(y, CURRENT_LINES)))
    # sources start with the concept name; lease-inclusive US debt tags already hold the finance leases
    leases_inside = any("CapitalLease" in (y[k].source or "") for k in long_term)
    return long_term + _present(y, DEBT_ITEMS) + _lease_parts(y, leases_inside)


def gross_debt(y: YearFigures) -> Tagged[Money]:
    if y.debt_warning:
        return _calc_missing(y.debt_warning)
    parts = _debt_parts(y)
    if not parts:
        return _calc_missing("no debt reported in the annual report; if the company has none, enter 0")
    return Tagged(Money(sum(y[k].value for k in parts), y.currency), Provenance.CALCULATED, source=" + ".join(parts))


def net_debt(y: YearFigures) -> Tagged[Money]:
    """Debt minus cash and securities. Only pieces the annual report gives are used; the source names them."""
    if y.debt_warning:
        return _calc_missing(y.debt_warning)
    debt, cash = _debt_parts(y), [k for k in CASH_ITEMS if y[k].value is not None]
    if not debt and not cash:
        return _calc_missing("neither debt nor cash reported; enter net debt yourself")
    amount = sum(y[k].value for k in debt) - sum(y[k].value for k in cash)
    source = " + ".join(debt) if debt else "no debt reported"
    return Tagged(Money(Decimal(amount), y.currency), Provenance.CALCULATED, source=source + "".join(f" - {k}" for k in cash))


def net_debt_lines(y: YearFigures) -> list[BridgeLine]:
    """net_debt as bridge lines: each debt piece subtracted, each cash piece added.

    Operating leases are left out on purpose: under US GAAP (ASC 842) their cost is already inside
    operating income, so FCFF has paid them; deducting the liability too would count them twice.
    Under IFRS 16 FCFF is before lease payments, so the lease liabilities are deducted here instead.
    """
    if y.debt_warning:
        return [claim("long_term_debt", _calc_missing(y.debt_warning))]
    sourced = lambda k: Tagged(Money(y[k].value, y.currency), Provenance.SOURCED, source=y[k].source)
    return ([claim(k, sourced(k)) for k in _debt_parts(y)]
            + [BridgeLine(k, sourced(k)) for k in CASH_ITEMS if y[k].value is not None])


def cost_of_debt(interest: Tagged, debt_start: Tagged[Money], debt_end: Tagged[Money]) -> Tagged[Decimal]:
    """Interest expense / average debt over the year."""
    if None in (interest.value, debt_start.value, debt_end.value):
        return _calc_missing("needs interest expense and debt at both year-ends; enter it yourself")
    average = (debt_start.value.amount + debt_end.value.amount) / 2
    if average <= 0:
        return _calc_missing("average debt is not positive; enter it yourself")
    rate = interest.value / average
    if not (0 < rate <= MAX_INTEREST_RATE):
        return _calc_missing(f"interest / average debt = {rate:.1%}, implausible; enter it yourself")
    return Tagged(rate, Provenance.CALCULATED, source="interest expense / average debt")


# --- forecast ---


def forecast(last_revenue: Money, drivers: Drivers, terminal_growth: Decimal, years: int = 5) -> Tagged[list[Money]]:
    """FCFF for each forecast year. Growth fades in a straight line from start_growth (year 1) to terminal_growth (year N)."""
    for name, t in vars(drivers).items():
        if t.value is None:
            return Tagged(None, Provenance.ESTIMATED, missing_reason=f"{name}: {t.missing_reason}")
    d = {name: t.value for name, t in vars(drivers).items()}
    usd = lambda x: Money(x, last_revenue.currency)
    out, revenue = [], last_revenue.amount
    for t in range(1, years + 1):
        g = terminal_growth if years == 1 else (
            d["start_growth"] + (terminal_growth - d["start_growth"]) * (t - 1) / (years - 1))
        new_revenue = revenue * (1 + g)
        year = fcff(usd(d["ebit_margin"] * new_revenue), d["tax_rate"], usd(d["d_and_a_pct"] * new_revenue),
                    usd(d["capex_pct"] * new_revenue), usd(d["nwc_pct_of_change"] * (new_revenue - revenue)))
        if year.value is None:
            return Tagged(None, Provenance.ESTIMATED, missing_reason=f"year {t}: {year.missing_reason}")
        out.append(year.value)
        revenue = new_revenue
    return Tagged(out, Provenance.ESTIMATED,
                  source=f"{years}-year forecast: growth fades from {d['start_growth']:.1%} to {terminal_growth:.1%}")


def revenue_cagr(hist: list[YearFigures], periods: int = 3) -> Tagged[Decimal]:
    """Revenue CAGR over the last `periods` fiscal years, FY-periods -> latest FY (needs periods + 1 years)."""
    if len(hist) < periods + 1:
        return _calc_missing(f"needs {periods + 1} fiscal years of revenue")
    first, last = hist[-periods - 1]["revenue"], hist[-1]["revenue"]
    if first.value is None or last.value is None:
        return _calc_missing(f"revenue missing for {hist[-periods - 1].period_end} or {hist[-1].period_end}")
    g = cagr(Money(first.value, hist[-1].currency), Money(last.value, hist[-1].currency), Decimal(periods))
    if g.value is None:
        return g
    return Tagged(g.value, Provenance.CALCULATED, source=f"revenue {hist[-periods - 1].period_end} -> {hist[-1].period_end}")


def ebit_margin(y: YearFigures) -> Tagged[Decimal]:
    """EBIT / revenue for one fiscal year."""
    ebit, revenue = y["ebit"].value, y["revenue"].value
    if ebit is None or revenue is None or revenue <= 0:
        return _calc_missing("needs EBIT and positive revenue for the year")
    return Tagged(ebit / revenue, Provenance.CALCULATED, source=f"fiscal year ending {y.period_end}")


def net_debt_to_ebitda(y: YearFigures) -> Tagged[Decimal]:
    """Net debt / EBITDA, with EBITDA = EBIT + D&A: roughly, years of operating cash profit to repay net debt."""
    ebit, da = y["ebit"].value, y["d_and_a"].value
    if ebit is None or da is None:
        return _calc_missing("needs EBIT and D&A for the year")
    r = leverage(net_debt(y), Tagged(Money(ebit + da, y.currency), Provenance.CALCULATED))
    return r if r.value is None else replace(r, source=f"fiscal year ending {y.period_end}")
