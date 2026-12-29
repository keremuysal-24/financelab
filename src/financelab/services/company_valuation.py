"""Value one stored company: load its facts, prices and rate, apply the user's inputs, call core. No formulas here.

Every input the user gives becomes an ASSUMPTION; anything still missing is listed in needs_input
instead of being guessed.
"""

from dataclasses import asdict, dataclass, fields, replace
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from financelab.core.beta import BetaResult, blume, regression_beta
from financelab.core.fx import convert
from financelab.core.returns import simple_return, years_before
from financelab.core.company import (
    IFRS_LINE_ITEMS, LINE_ITEMS, Drivers, YearFigures, cost_of_debt, forecast, gross_debt, growth_warning, historical_drivers, history,
    net_debt, net_debt_lines,
)
from financelab.core.valuation import (
    BridgeLine, DCFResult, EquityBridge, ValueRange, annual_from_continuous, capm_cost_of_equity, claim,
    cost_of_debt_from_spread, dcf, equity_bridge, implied, sensitivity, value_range, wacc,
)
from financelab.core.values import Money, Provenance, Tagged
from financelab.db.models import Company, FinancialFact, Price, Rate
from financelab.ingestion.ecb import EUR_RATE_SERIES, FX_NAMES, fx_daily_series
from financelab.ingestion.edgar import ingest_company, normalize_ticker
from financelab.ingestion.market import (
    ADJUSTED_SOURCE, ERP_SERIES, GBP_RATE_SERIES, MARKET_INDEXES, RATE_SERIES, REAL_SOURCE, ingest_market,
)
from financelab.services.parsing import number


# Reverse-DCF search ranges: wide enough for any plausible answer, narrow enough to stay meaningful.
GROWTH_SEARCH = (Decimal("-0.5"), Decimal("1"))  # starting revenue growth, -50% to +100%
WACC_CEILING = Decimal("0.5")
WACC_FLOOR_GAP = Decimal("0.0001")  # WACC must stay above terminal growth, or the terminal value has no finite value

# The one judgment figure FinanceLab supplies itself: long-run nominal growth a mature company can keep forever.
HOUSE_TERMINAL_GROWTH = Decimal("0.025")
BETA_YEARS = 5  # regression window; more weekly history is stored for the 5-year return


@dataclass(frozen=True)
class Overrides:
    """The user's inputs. Rates are fractions (0.05 = 5%); None means "use the default or ask"."""

    erp: Decimal | None = None  # default: latest stored Damodaran implied ERP
    terminal_growth: Decimal | None = None  # default: HOUSE_TERMINAL_GROWTH
    start_growth: Decimal | None = None
    ebit_margin: Decimal | None = None
    tax_rate: Decimal | None = None
    d_and_a_pct: Decimal | None = None
    capex_pct: Decimal | None = None
    nwc_pct_of_change: Decimal | None = None
    beta: Decimal | None = None
    cost_of_debt: Decimal | None = None
    credit_spread: Decimal | None = None  # alternative to cost_of_debt: r_d = r_f + spread
    country_risk_premium: Decimal | None = None  # default 0: a mature market
    risk_free: Decimal | None = None
    price: Decimal | None = None  # per share, in the company's reporting currency (as are the two below)
    minority_interest: Decimal | None = None
    net_debt: Decimal | None = None  # for filers whose debt and cash can't be read
    diluted_shares: Decimal | None = None  # for filers with no share count tagged
    adjusted_beta: bool = False
    mid_year: bool = False
    years: int = 5


@dataclass(frozen=True)
class CompanyValuation:
    ticker: str
    name: str
    currency: str  # the company's reporting currency: every amount below is in it
    as_of: date
    history: list[YearFigures]
    drivers: Drivers
    growth_warning: str | None
    date_warning: str | None  # set when the latest fiscal year ended over a year ago
    elapsed_years: Decimal  # valuation date minus the latest fiscal year-end, / 365: the DCF's timing offset
    erp: Tagged[Decimal]
    terminal_growth: Tagged[Decimal]
    beta: Tagged[BetaResult]
    beta_used: Tagged[Decimal]
    risk_free: Tagged[Decimal]
    country_risk_premium: Tagged[Decimal]
    price: Tagged[Money]
    cost_of_equity: Tagged[Decimal]
    cost_of_debt: Tagged[Decimal]
    wacc: Tagged[Decimal]
    gross_debt: Tagged[Money]
    net_debt: Tagged[Money]
    minority_interest: Tagged[Money]
    associates: Tagged[Money]
    operating_lease: Tagged[Money]  # memo only: not deducted, FCFF already pays it (ASC 842)
    diluted_shares: Tagged[Decimal]
    forecast: Tagged[list[Money]]
    dcf: Tagged[DCFResult]
    bridge: Tagged[EquityBridge]
    sensitivity: list[list[Tagged[Money]]] | None
    value_range: Tagged[ValueRange] | None  # None when there is no sensitivity grid
    upside: Tagged[Decimal]  # value per share / price - 1
    implied_growth: Tagged[Decimal]  # starting revenue growth the price assumes, other drivers fixed
    implied_wacc: Tagged[Decimal]  # discount rate at which the forecast is worth the price (the buyer's IRR)
    needs_input: list[str]


def _yours(value) -> Tagged:
    return Tagged(value, Provenance.ASSUMPTION, source="your input")


def _ask(reason: str) -> Tagged:
    return Tagged(None, Provenance.ASSUMPTION, missing_reason=reason)


def _facts(session: Session, company_id: str) -> list[dict]:
    rows = session.scalars(select(FinancialFact).where(FinancialFact.company_id == company_id)).all()
    return [{c.name: getattr(r, c.name) for c in FinancialFact.__table__.columns} for r in rows]


def find_company(session: Session, ticker: str) -> Company | None:
    """By ticker as typed (WKL.AS) or in the SEC's style (BRK.B -> BRK-B)."""
    return session.scalar(select(Company).where(Company.ticker.in_({ticker.strip().upper(), normalize_ticker(ticker)})))


def company_history(session: Session, company: Company) -> list[YearFigures]:
    """Fiscal years read with the company's own tag table (US GAAP or IFRS) and reporting currency."""
    tags = IFRS_LINE_ITEMS if company.id_scheme == "LEI" else LINE_ITEMS
    return history(_facts(session, company.company_id), line_items=tags, currency=company.currency)


def _report(company: Company) -> str:
    return "10-K" if company.id_scheme == "CIK" else "annual report"


def _adjusted(session: Session, symbol: str, since: date | None = None) -> dict[date, Decimal]:
    q = select(Price.price_date, Price.close).where(Price.symbol == symbol, Price.source == ADJUSTED_SOURCE)
    if since is not None:
        q = q.where(Price.price_date >= since)
    return dict(session.execute(q).all())


def _listing_currency(session: Session, ticker: str) -> str | None:
    """The currency of the stored weekly prices, which picks the index the beta is measured against."""
    return session.scalar(select(Price.currency).where(Price.symbol == ticker, Price.source == ADJUSTED_SOURCE).limit(1))


def _fx_per_eur(session: Session, ccy: str) -> dict[date, Decimal]:
    return dict(session.execute(select(Rate.rate_date, Rate.value).where(Rate.series == fx_daily_series(ccy))).all())


def _real_closes(session: Session, symbol: str, currency: str) -> dict[date, Decimal]:
    """Traded closes (not dividend-adjusted) in `currency`, for ranges a reader recognises.

    Closes in another currency are converted at the same day's ECB rate; a day without that rate is dropped.
    """
    q = select(Price.price_date, Price.close, Price.currency).where(Price.symbol == symbol, Price.source == REAL_SOURCE)
    out, rates = {}, {}
    for day, close, ccy in session.execute(q).all():
        if ccy == currency:
            out[day] = close
            continue
        needed = {ccy, currency} - {"EUR"}
        if not needed <= FX_NAMES.keys():
            continue
        for c in needed - rates.keys():
            rates[c] = _fx_per_eur(session, c)
        if all(day in rates[c] for c in needed):
            out[day] = convert(close, ccy, currency, {c: rates[c][day] for c in needed})
    return out


def _price(session: Session, ticker: str, today: date, override: Decimal | None, currency: str) -> Tagged[Money]:
    if override is not None:
        return _yours(Money(override, currency))
    row = session.execute(select(Price).where(Price.symbol == ticker, Price.source == REAL_SOURCE,
                                              Price.price_date <= today).order_by(Price.price_date.desc())).scalar()
    if row is None:
        return _ask("no stored closing price; enter the share price")
    if row.currency != currency:  # e.g. RELX: GBP accounts, EUR price. Converted only at the same day's ECB rate
        return _converted_price(session, row, currency)
    return Tagged(Money(row.close, row.currency), Provenance.SOURCED, source=f"{row.source}, close on {row.price_date}")


def _converted_price(session: Session, row: Price, currency: str) -> Tagged[Money]:
    """The close in the reporting currency: close / S_from * S_to, S = the ECB reference rate per euro on the close's day."""
    rates, used = {}, []
    for ccy in {row.currency, currency} - {"EUR"}:
        if ccy not in FX_NAMES:
            return _ask(f"the stored price is in {row.currency} but the accounts are in {currency}, and FinanceLab "
                        f"stores no ECB rate for {ccy}; enter the share price in {currency}")
        rate = session.execute(select(Rate).where(Rate.series == fx_daily_series(ccy),
                                                  Rate.rate_date == row.price_date)).scalar()
        if rate is None:
            return _ask(f"the stored price is in {row.currency} but the accounts are in {currency}, and there is no ECB "
                        f"EUR/{ccy} reference rate for {row.price_date} (run python -m financelab.ingestion.ecb); "
                        f"enter the share price in {currency}")
        rates[ccy] = rate.value
        used.append(f"{rate.value.normalize():f} {ccy} per EUR ({rate.source})")
    return Tagged(Money(convert(row.close, row.currency, currency, rates), currency), Provenance.CALCULATED,
                  source=f"{row.close.normalize():f} {row.currency} close on {row.price_date} ({row.source}) converted at "
                         f"{'; '.join(used)}, rate of the same day")


def _latest_rate(session: Session, series: str, today: date) -> Rate | None:
    return session.execute(select(Rate).where(Rate.series == series, Rate.rate_date <= today)
                           .order_by(Rate.rate_date.desc())).scalar()


def _risk_free(session: Session, today: date, override: Decimal | None, currency: str) -> Tagged[Decimal]:
    """A government yield in the cash flows' own currency: discounting USD flows at a EUR rate mixes inflations."""
    if override is not None:
        return _yours(override)
    if currency == "EUR":
        row = _latest_rate(session, EUR_RATE_SERIES, today)
        if row is None:
            return _ask("no stored ECB euro 10-year yield (run python -m financelab.ingestion.ecb); "
                        "enter the risk-free rate")
        return Tagged(annual_from_continuous(row.value).value, Provenance.CALCULATED,
                      source=f"{row.value:.4%} continuously compounded on {row.rate_date}, as annual: e^r - 1. "
                             f"{row.source}")
    if currency == "GBP":
        row = _latest_rate(session, GBP_RATE_SERIES, today)
        if row is None:
            return _ask("no stored 10-year gilt yield (fetch the company again); enter the risk-free rate")
        return Tagged(row.value, Provenance.SOURCED, source=f"10-year gilt par yield on {row.rate_date}: {row.source}")
    if currency != "USD":
        return _ask(f"no stored risk-free rate for {currency}; enter one")
    row = _latest_rate(session, RATE_SERIES, today)
    if row is None:
        return _ask("no stored 10-year Treasury yield; enter the risk-free rate")
    return Tagged(row.value, Provenance.SOURCED, source=f"10-year Treasury par yield on {row.rate_date}: {row.source}")


def _erp(session: Session, today: date, override: Decimal | None, currency: str = "USD") -> Tagged[Decimal]:
    if override is not None:
        return _yours(override)
    row = session.execute(select(Rate).where(Rate.series == ERP_SERIES, Rate.rate_date <= today)
                          .order_by(Rate.rate_date.desc())).scalar()
    if row is None:
        return _ask("no stored Damodaran ERP; enter the equity risk premium")
    if currency != "USD":  # applying a US-market figure elsewhere is a judgement, so it's labelled one
        return Tagged(row.value, Provenance.ASSUMPTION,
                      source=f"A. Damodaran's US implied ERP on {row.rate_date}, used as the mature-market premium "
                             f"for a {currency} company (his method; add a country risk premium below Aaa): {row.source}")
    return Tagged(row.value, Provenance.SOURCED,
                  source=f"A. Damodaran, NYU Stern, implied ERP on {row.rate_date}: {row.source}")


def _beta_used(beta: Tagged[BetaResult], ov: Overrides, index: str) -> Tagged[Decimal]:
    if ov.beta is not None:
        return _yours(ov.beta)
    if beta.value is None:
        return _ask(f"{beta.missing_reason}; enter beta")
    if ov.adjusted_beta:
        return Tagged(blume(beta.value.beta), Provenance.CALCULATED, source=f"Blume-adjusted: 0.67 x raw beta vs {index} + 0.33")
    return Tagged(beta.value.beta, Provenance.CALCULATED, source=f"raw regression beta vs {index}, weekly returns")


def _reported(year: YearFigures, item: str) -> Tagged[Money]:
    return Tagged(Money(year[item].value, year.currency), Provenance.SOURCED, source=year[item].source)


def _assumed_none(what: str, year: YearFigures, report: str) -> Tagged[Money]:
    return Tagged(Money(Decimal(0), year.currency), Provenance.ASSUMPTION,
                  source=f"no {what} reported in the latest {report}; assumed none (override if wrong)")


def value_company(session: Session, ticker: str, ov: Overrides, today: date) -> CompanyValuation:
    company = find_company(session, ticker)
    if company is None:
        raise LookupError(f"no data for {ticker.strip().upper()}; fetch it first")
    ticker, cur, report = company.ticker, company.currency, _report(company)
    hist = company_history(session, company)
    if not hist:
        raise LookupError(f"no annual {report} figures stored for {ticker}; fetch it again")
    last = hist[-1]

    base = historical_drivers(hist)
    drivers = Drivers(**{f.name: _yours(getattr(ov, f.name)) if getattr(ov, f.name) is not None
                         else getattr(base, f.name) for f in fields(Drivers)})
    warning = growth_warning(drivers.start_growth.value) if drivers.start_growth.value is not None else None

    erp = _erp(session, today, ov.erp, cur)
    growth = _yours(ov.terminal_growth) if ov.terminal_growth is not None else Tagged(
        HOUSE_TERMINAL_GROWTH, Provenance.ASSUMPTION, source="FinanceLab house assumption")
    price = _price(session, ticker, today, ov.price, cur)
    since = years_before(today, BETA_YEARS)
    index = MARKET_INDEXES.get(_listing_currency(session, ticker) or cur, "")  # where the shares trade: S&P 500, AEX
    beta = regression_beta(_adjusted(session, ticker, since), _adjusted(session, index, since))
    beta_used = _beta_used(beta, ov, index)
    rf = _risk_free(session, today, ov.risk_free, cur)  # a rate in the cash flows' own currency
    crp = _yours(ov.country_risk_premium) if ov.country_risk_premium is not None else Tagged(
        Decimal(0), Provenance.ASSUMPTION, source="none: a mature market (enter one for a riskier country)")
    shares = _yours(ov.diluted_shares) if ov.diluted_shares is not None else last["diluted_shares"]

    if ov.minority_interest is not None:
        minority = _yours(Money(ov.minority_interest, cur))
    elif last["minority_interest"].value is not None:
        minority = _reported(last, "minority_interest")
    else:
        minority = _assumed_none("minority interest", last, report)
    associates = _reported(last, "associates") if last["associates"].value is not None else _assumed_none(
        "equity-method investments", last, report)
    operating_lease = _reported(last, "operating_lease") if last["operating_lease"].value is not None else (
        last["operating_lease"])

    nd = _yours(Money(ov.net_debt, cur)) if ov.net_debt is not None else net_debt(last)
    debt = gross_debt(last)
    if last.debt_warning and ov.net_debt is not None:
        debt = Tagged(Money(max(ov.net_debt, Decimal(0)), cur), Provenance.ASSUMPTION,
                      source="your net debt, standing in for gross debt the stored figures don't give")
    elif debt.value is None and not last.debt_warning:
        debt = _assumed_none("debt", last, report)

    if ov.cost_of_debt is not None:
        rd = _yours(ov.cost_of_debt)
    elif ov.credit_spread is not None:
        rd = _ask("needs the risk-free rate to add the credit spread to") if rf.value is None else replace(
            cost_of_debt_from_spread(rf.value, ov.credit_spread),
            source=f"risk-free + your credit spread of {ov.credit_spread:.2%}")
    elif debt.value is None:
        rd = _ask(debt.missing_reason)
    elif debt.value.amount == 0:
        rd = Tagged(Decimal(0), Provenance.ASSUMPTION, source="no debt, so cost of debt has no weight in WACC")
    else:
        rd = cost_of_debt(last["interest_expense"], gross_debt(hist[-2]) if len(hist) > 1 else debt, debt)

    needed = [("erp", erp), ("terminal_growth", growth), ("price", price)] + list(vars(drivers).items()) + [
        ("beta", beta_used), ("risk_free", rf), ("cost_of_debt", rd), ("net_debt", nd),
        ("diluted_shares", shares), ("revenue", last["revenue"])]
    needs_input = [name for name, t in needed if t.value is None]

    if None in (rf.value, beta_used.value, erp.value):
        coe = _ask("needs the risk-free rate, beta and equity risk premium")
    else:
        coe = capm_cost_of_equity(rf.value, beta_used.value, erp.value, crp.value)
    if None in (coe.value, rd.value, debt.value, price.value, shares.value, drivers.tax_rate.value):
        w = _ask("needs cost of equity, debt, cost of debt, price, shares and tax rate")
    else:
        equity_value = Money(price.value.amount * shares.value, price.value.currency)  # market value of equity
        w = wacc(equity_value, debt.value, coe.value, rd.value, drivers.tax_rate.value)

    if growth.value is None or last["revenue"].value is None:
        fc = Tagged(None, Provenance.ESTIMATED, missing_reason="needs terminal growth and last year's revenue")
    else:
        fc = forecast(Money(last["revenue"].value, cur), drivers, growth.value, ov.years)

    elapsed = Decimal((today - last.period_end).days) / 365
    date_warning = None if elapsed < 1 else (
        f"the latest {report}'s fiscal year ended {last.period_end}, over a year ago: forecast year 1 is already over "
        f"and debt, cash and shares are from that year-end. Fetch again once the next {report} is filed.")
    grid = None
    bridge = Tagged(None, Provenance.CALCULATED, missing_reason="no DCF value to bridge from")
    no_value = Tagged(None, Provenance.CALCULATED, missing_reason="needs a DCF value and a share price")
    upside = implied_growth = implied_wacc = no_value
    if needs_input:
        result = Tagged(None, Provenance.CALCULATED, missing_reason=f"needs input: {', '.join(needs_input)}")
    elif elapsed >= 2:
        result = Tagged(None, Provenance.CALCULATED,
                        missing_reason=f"the latest {report}'s fiscal year ended over two years ago; fetch the data again")
    elif w.value is None or fc.value is None:
        result = Tagged(None, Provenance.CALCULATED, missing_reason=w.missing_reason or fc.missing_reason)
    else:
        args = (fc.value, w.value, growth.value, nd.value, minority.value, shares.value, ov.mid_year, elapsed,
                associates.value)
        result = dcf(*args)
        if result.value is not None:
            grid = sensitivity(*args)
            debt_lines = [claim("net_debt", nd)] if ov.net_debt is not None else net_debt_lines(last)
            lines = debt_lines + [claim("minority_interest", minority), BridgeLine("associates", associates)]
            bridge = equity_bridge(result.value.enterprise_value, lines, shares.value, result.value.equity_value)
            upside = simple_return(price.value, result.value.value_per_share)
            rest = args[2:]  # everything after the forecast and WACC

            def at_growth(gr: Decimal) -> Tagged[DCFResult]:
                f = forecast(Money(last["revenue"].value, cur), replace(drivers, start_growth=_yours(gr)),
                             growth.value, ov.years)
                return dcf(f.value, w.value, *rest) if f.value is not None else f

            implied_growth = implied(at_growth, price.value, *GROWTH_SEARCH)
            implied_wacc = implied(lambda r: dcf(fc.value, r, *rest), price.value,
                                   growth.value + WACC_FLOOR_GAP, WACC_CEILING)

    return CompanyValuation(
        ticker=ticker, name=company.name, currency=cur, as_of=today, history=hist, drivers=drivers, growth_warning=warning, date_warning=date_warning,
        elapsed_years=elapsed,
        erp=erp, terminal_growth=growth, beta=beta, beta_used=beta_used, risk_free=rf, country_risk_premium=crp, price=price,
        cost_of_equity=coe, cost_of_debt=rd, wacc=w, gross_debt=debt, net_debt=nd, minority_interest=minority,
        associates=associates, operating_lease=operating_lease, diluted_shares=shares, forecast=fc, dcf=result,
        bridge=bridge, sensitivity=grid, value_range=None if grid is None else value_range(grid), upside=upside,
        implied_growth=implied_growth, implied_wacc=implied_wacc, needs_input=needs_input,
    )


def fetch_company(session: Session, ticker: str, today: date) -> dict:
    """Refresh filings (raises ValueError/RuntimeError on refusal), then market data (never raises).

    A stored ESEF company keeps its stored filings and gets fresh market data only: filings.xbrl.org can take
    over 30 s a request, longer than the page waits. Its filings are loaded and refreshed from the command line:
    python -m financelab.ingestion.esef TICKER LEI (which downloads only filings not yet stored).
    """
    stored = find_company(session, ticker)
    if stored is not None and stored.id_scheme == "LEI":
        count = session.scalar(select(func.count()).where(FinancialFact.company_id == stored.company_id))
        filings = dict(source="stored ESEF annual reports (refresh: python -m financelab.ingestion.esef "
                              f"{stored.ticker} {stored.company_id})", company_id=stored.company_id,
                       name=stored.name, facts_inserted=0, facts_skipped=count)
        return {"filings": filings, "market": asdict(
            ingest_market(session, stored.ticker, currency=stored.currency, today=today))}
    else:
        r = ingest_company(session, ticker)
        filings = dict(source="SEC 10-K filings", company_id=r.cik, name=r.name,
                       facts_inserted=r.facts_inserted, facts_skipped=r.facts_skipped)
    company = find_company(session, r.ticker)
    market = ingest_market(session, company.ticker, currency=company.currency, today=today)
    return {"filings": filings, "market": asdict(market)}


# Field labels for error messages; the percent ones are typed like the DCF form ("5" = 5%).
PERCENT_FIELDS = {
    "erp": "ERP", "terminal_growth": "Terminal growth", "start_growth": "Starting growth",
    "ebit_margin": "EBIT margin", "tax_rate": "Tax rate", "d_and_a_pct": "D&A % of revenue",
    "capex_pct": "CapEx % of revenue", "nwc_pct_of_change": "NWC % of revenue change",
    "cost_of_debt": "Cost of debt", "risk_free": "Risk-free rate",
    "credit_spread": "Credit spread", "country_risk_premium": "Country risk premium",
}
PLAIN_FIELDS = {"beta": "Beta", "price": "Share price"}
MILLION_FIELDS = {"minority_interest": "Minority interest", "net_debt": "Net debt", "diluted_shares": "Diluted shares"}  # typed in millions of the reporting currency, as the page displays them


def overrides_from_text(text: dict[str, str | None], adjusted_beta: bool = False, mid_year: bool = False,
                        years: int = 5) -> Overrides:
    """Blank or missing text means "no input". Raises ValueError naming the field if a value isn't a number."""
    parsed = {}
    for name, label in (PERCENT_FIELDS | PLAIN_FIELDS | MILLION_FIELDS).items():
        raw = (text.get(name) or "").strip()
        if raw:
            value = number(label, raw)
            parsed[name] = value / 100 if name in PERCENT_FIELDS else value * 1_000_000 if name in MILLION_FIELDS else value
    if "cost_of_debt" in parsed and "credit_spread" in parsed:
        raise ValueError("Cost of debt: enter either a cost of debt or a credit spread, not both")
    if not 1 <= years <= 20:
        raise ValueError("Forecast years: must be between 1 and 20")
    return Overrides(**parsed, adjusted_beta=adjusted_beta, mid_year=mid_year, years=years)
