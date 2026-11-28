# Company Valuation from Real Data: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A user types a US-listed ticker. FinanceLab fetches SEC filings, Yahoo prices and the Treasury yield, then shows history, overridable drivers, WACC, a DCF value per share and a sensitivity grid, with every number tagged.

**Architecture:** Providers fetch raw data over HTTP. Ingestion validates it and loads it into Postgres (`financial_facts`, `companies`, `rates`, plus the existing `prices`). Pure `core` functions pick figures, compute drivers, beta, the forecast and the DCF. `services/company_valuation.py` orchestrates the steps, FastAPI exposes fetch and valuation endpoints, and a Next.js page presents the result.

**Tech Stack:** Python 3.12+, SQLAlchemy 2.0, Alembic, FastAPI, pytest, stdlib `urllib` for SEC and Treasury, `yfinance` for Yahoo, Next.js 16 + TypeScript.

**Spec:** `docs/superpowers/specs/2026-11-27-company-valuation-design.md` (read it first; this plan argues from it).

## Global Constraints

- Money is `Decimal`; floats from `yfinance` become Decimal via `Decimal(str(round(x, 6)))`, never `Decimal(float)`.
- Every value is a `Tagged` (`core/values.py`) with exactly one `Provenance`; `SOURCED` needs `source`.
- Missing → `Tagged(None, …, missing_reason=…)`, never 0.
- `core` has no I/O. Decimals cross HTTP as strings.
- US GAAP + USD only; non-USD units → refuse with a reason. Banks (SIC 6000–6199) → refuse with a reason.
- `SEC_USER_AGENT` is read from the environment; if unset, fail with `RuntimeError("SEC_USER_AGENT is not set (see .env.example)")` before any request. Add `SEC_USER_AGENT=` (empty) to `.env.example`. Never commit a filled value.
- Yahoo source labels, verbatim: `yahoo-finance (unofficial, personal use)` for real closes, `yahoo-finance adjusted (unofficial, personal use)` for adjusted closes.
- No Yahoo responses committed. All test fixtures are illustrative, with the module docstring `"""All figures here are illustrative, not real company data."""`.
- No network in tests: providers are passed in as plain callables so tests can substitute fakes.
- Operating leases are not debt. Finance leases (`FinanceLeaseLiability`) are.
- ERP and terminal growth have no default; until both are given, the service returns `needs_input`.

## Review Focus

1. **Fiscal-year keying:** companyfacts' `fy` is the fiscal year *of the filing*, so one 10-K carries FY2022–FY2024 comparatives all tagged `fy=2024`. Key years by `period_end`, never `fy` (test in Task 3).
2. **Ticker spelling:** `brk.b`, ` aapl `. Upper-case, strip, `.`→`-` (SEC uses `BRK-B`), then a clear "ticker not found in SEC list" if absent (test in Task 2).
3. **Loss-making company:** negative EBIT or negative forecast FCFF → `dcf` returns missing "enterprise value is not positive"; the service must pass that reason through, not crash (test in Task 8).
4. **Yahoo down or empty:** fetch still stores EDGAR data and reports `prices: missing (<reason>)`; valuation then lists `price` in `needs_input` and accepts a manual price (tests in Tasks 5 and 8).
5. **Re-fetching:** running fetch twice adds no duplicate facts, real closes or rates, and adjusted closes are replaced, not appended (tests in Tasks 2 and 5).

---

### Task 1: Tables for facts, companies and rates

**Files:**
- Modify: `src/financelab/db/models.py`
- Create: `src/financelab/db/migrations/versions/<rev>_add_financial_facts_companies_rates.py` (via `alembic revision --autogenerate`, then review it)
- Test: `tests/db/test_models.py`

**Interfaces:**
- Produces: ORM classes `Company`, `FinancialFact`, `Rate`, shaped like `Price`.
  - `Company`: `cik: str` (10-digit, zero-padded, PK), `ticker: str(16)` unique, `name: str(200)`, `sic: str(4) | None`, `fiscal_year_end: str(4) | None` (MMDD), `source: str`, `loaded_at`.
  - `FinancialFact`: `id`, `cik` (FK → companies.cik), `taxonomy: str(16)`, `concept: str(200)`, `unit: str(16)`, `period_start: date | None`, `period_end: date`, `fiscal_year: int | None`, `fiscal_period: str(4) | None`, `form: str(16)`, `accession: str(32)`, `filed: date`, `value: Numeric(28, 6)`, `provenance` (check as in `Price`), `source: str(300)`, `loaded_at`. Unique constraint `uq_facts_identity` on (`cik`, `taxonomy`, `concept`, `unit`, `period_start`, `period_end`, `accession`) with `postgresql_nulls_not_distinct=True`.
  - `Rate`: `id`, `series: str(16)`, `rate_date: date`, `value: Numeric(12, 8)` (fraction), `provenance`, `source`, `loaded_at`. Unique `uq_rates_series_date_source`.

- [ ] **Step 1: Write failing tests** in `tests/db/test_models.py` (marked `@needs_db`, using the `session` fixture): `test_fact_round_trips_decimal` (insert a fact of `Decimal("123.456789")`, read back an equal `Decimal`); `test_duplicate_fact_rejected` (same identity twice → `IntegrityError`); `test_rate_duplicate_rejected`.
- [ ] **Step 2: Run** `pytest tests/db -v`. Expected: FAIL (ImportError).
- [ ] **Step 3: Add the models**, then `alembic revision --autogenerate -m "add financial_facts companies rates"` and check that the migration creates the three tables and the constraints.
- [ ] **Step 4: Run** `alembic upgrade head && pytest tests/db -v`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(db): add companies, financial_facts and rates tables`.

### Task 2: EDGAR provider and ingestion

**Files:**
- Create: `src/financelab/providers/sec_edgar.py`, `src/financelab/ingestion/edgar.py`
- Modify: `.env.example`
- Test: `tests/ingestion/test_edgar_ingestion.py`

**Interfaces:**
- Produces (provider, HTTP only): `fetch_json(url: str) -> dict` (stdlib `urllib.request`, `User-Agent` from `SEC_USER_AGENT`, raises `RuntimeError` if it's unset); constants `TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"`, `SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"`, `FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"`. Comment: `# shortcut: no throttle, one company = 3 requests (SEC limit 10/s); add one before batch ingests`.
- Produces (ingestion):
  - `normalize_ticker(text: str) -> str`
  - `find_cik(tickers_json: dict, ticker: str) -> str | None` (10-digit zero-padded)
  - `WANTED_CONCEPTS: dict[str, tuple[str, ...]]`, keyed by taxonomy (`"us-gaap"`, `"dei"`), listing every concept named in the spec's "Picking figures" section plus `AssetsCurrent`, `LiabilitiesCurrent`, `MarketableSecuritiesCurrent`
  - `fact_rows(facts_json: dict, cik: str) -> list[dict]` keeps only `WANTED_CONCEPTS` and forms `10-K`/`10-K/A`. Each row's `source` is `https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession without dashes}/`
  - `ingest_company(session, ticker: str, fetch: Callable[[str], dict] = fetch_json) -> IngestResult`, where `IngestResult(ticker, cik, name, facts_inserted, facts_skipped)`. It upserts `Company` and inserts facts with `on_conflict_do_nothing(constraint="uq_facts_identity")` (the same pattern as `load_prices`). It raises `ValueError` for an unknown ticker, a bank SIC, no `us-gaap` facts (the IFRS/20-F case), or money facts in a unit other than USD (check with `core.company.is_usd` from Task 3; until Task 3 lands, check `unit == "USD"` inline).
  - CLI: `python -m financelab.ingestion.edgar TICKER`.

- [ ] **Step 1: Write failing tests** with an illustrative fake `fetch` (a dict lookup by URL):
  - `test_normalize_ticker`: `" brk.b "` → `"BRK-B"`.
  - `test_find_cik_pads`: `{"0": {"cik_str": 320193, "ticker": "EXA", "title": "Example"}}` gives `"0000320193"`; an unknown ticker gives `None`.
  - `test_fact_rows_keeps_annual_wanted_only`: a `10-Q` fact and an unwanted concept are dropped.
  - `test_unknown_ticker_message`: raises `ValueError` matching `"not found in SEC list"`.
  - `test_bank_refused`: SIC `"6021"` raises a `ValueError` matching `"bank"`.
  - `@needs_db test_ingest_twice_is_idempotent`: the second run reports `facts_inserted == 0`.
- [ ] **Step 2: Run** `pytest tests/ingestion/test_edgar_ingestion.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the provider, ingestion and CLI; add `SEC_USER_AGENT=` to `.env.example` with the comment `# Your name and email, required by the SEC, e.g. "Jane Doe jane@example.com"`.
- [ ] **Step 4: Run** the tests. Expected: PASS. Then a manual check with the user's own `SEC_USER_AGENT`: `python -m financelab.ingestion.edgar AAPL` prints a non-zero insert count, and a SQL count of `financial_facts` matches it.
- [ ] **Step 5: Commit** `feat(ingestion): load SEC EDGAR annual facts`.

### Task 3: Picking annual figures from the facts (core)

**Files:**
- Create: `src/financelab/core/company.py`
- Test: `tests/core/test_company.py`

**Interfaces:**
- Consumes: plain fact dicts with the `FinancialFact` column names (the service converts ORM rows to them).
- Produces:
  - `LINE_ITEMS: dict[str, tuple[str, ...]]`: ordered fallback concepts per line item. Keys are exactly `revenue, ebit, pretax_income, income_tax, d_and_a, capex, change_in_nwc, long_term_debt, long_term_debt_noncurrent, long_term_debt_current, short_term_borrowings, commercial_paper, finance_lease, cash, marketable_securities, minority_interest, diluted_shares, interest_expense, assets_current, liabilities_current`.
  - `annual_series(facts: list[dict], item: str) -> dict[date, Tagged[Decimal]]`, keyed by `period_end`. It keeps durations of 350–380 days (instants for balance-sheet items: `period_start is None`). For each period it takes the latest `filed`. For each period it uses the first concept in the fallback list that has a value *for that period* (real data: Apple tagged `SalesRevenueNet` to 2017, `Revenues` 2016–2018, then `RevenueFromContractWithCustomerExcludingAssessedTax`, so picking one concept for all years would lose recent years). Each value is `SOURCED`, and its `source` is `"{concept} in {form} filed {filed}: {url}"`.
  - `is_usd(facts) -> bool`: every money fact's unit is `USD`.

- [ ] **Step 1: Write failing tests:**
  - `test_restated_value_uses_latest_filing`: FY ending 2024-12-31 has revenue 100 filed 2025-02-01 and 105 filed 2026-02-01 → `105`.
  - `test_keys_by_period_end_not_fy`: one 10-K (`fy=2024`) carries periods ending 2023-12-31 (90) and 2024-12-31 (100) → two keys, values 90 and 100.
  - `test_quarter_ignored`: a 91-day period is dropped.
  - `test_fallback_is_per_period`: `Revenues` exists only for FY2018 and `RevenueFromContractWithCustomerExcludingAssessedTax` for FY2018 and FY2024 → FY2018 uses `Revenues`, FY2024 uses the other.
  - `test_fallback_concept_and_source_named`: there is no `Revenues`, only `RevenueFromContractWithCustomerExcludingAssessedTax` → the value is used and its source starts with that concept name.
  - `test_missing_item_empty`: no concept found → `{}`.
- [ ] **Step 2: Run** `pytest tests/core/test_company.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `feat(core): select annual figures from XBRL facts`.

### Task 4: Historical FCFF and drivers (core)

**Files:**
- Modify: `src/financelab/core/company.py`
- Test: `tests/core/test_company.py`

**Interfaces:**
- Consumes: `annual_series`; `core.valuation.fcff`; `core.returns.cagr`.
- Produces:
  - `YearFigures` (frozen dataclass): `period_end: date`, plus one `Tagged` per line item, plus `fcff: Tagged[Money]` and `tax_rate: Tagged[Decimal]`.
  - `history(facts: list[dict], years: int = 5) -> list[YearFigures]`: the most recent `years` fiscal years, oldest first. `change_in_nwc` falls back to the year-on-year change in (`assets_current − cash − marketable_securities`) − (`liabilities_current − long_term_debt_current − short_term_borrowings − commercial_paper`). A missing input makes only that year's `fcff` missing, with the reason naming the line item.
  - `Drivers` (frozen dataclass of `Tagged[Decimal]`): `start_growth, ebit_margin, tax_rate, d_and_a_pct, capex_pct, nwc_pct_of_change`. Each is `CALCULATED`, and its `source` (or reason) says which years it averaged.
  - `historical_drivers(hist: list[YearFigures], window: int = 3) -> Drivers`. `start_growth` is the CAGR over the last `window` years of revenue. A driver with no usable year is missing with the reason `"no year has <item>; enter it yourself"`.
  - `growth_warning(g: Decimal) -> str | None`: returns the text when `g > Decimal("0.15")`.
  - `gross_debt(year: YearFigures) -> Tagged[Money]`: `long_term_debt` (or noncurrent + current), plus short-term borrowings, commercial paper and finance leases.
  - `net_debt(year: YearFigures) -> Tagged[Money]`: `gross_debt` minus cash and marketable securities. Absent optional pieces count as absent, not 0, and the source lists which were present. Missing only if neither long-term debt variant nor cash exists.
  - `cost_of_debt(interest: Tagged, debt_start: Tagged[Money], debt_end: Tagged[Money]) -> Tagged[Decimal]`: interest ÷ average debt. Missing with a reason if the result is ≤ 0 or > 0.20 (`"implausible; enter it yourself"`).

- [ ] **Step 1: Write failing tests** (hand-checkable):
  - `test_fcff_year`: EBIT 20, tax 25 % (income_tax 5 ÷ pretax 20), D&A 5, capex 6, ΔNWC 1 → FCFF = 20 × 0.75 + 5 − 6 − 1 = **13**.
  - `test_nwc_fallback_from_balance_sheet`: opening (current assets 50, cash 10, current liabilities 30, current debt 5) and closing (60, 12, 33, 5). Operating working capital goes from (40 − 25) = 15 to (48 − 28) = 20, so ΔNWC = **5**.
  - `test_drivers_average`: revenue 100, 110, 121 → `start_growth` **0.10**; EBIT 20, 22, 24.2 → margin **0.20**.
  - `test_missing_capex_one_year`: capex missing in year 2 makes only that year's `fcff` missing; `capex_pct` averages the other years, and its source names them.
  - `test_driver_missing_everywhere`: no capex in any year gives a missing driver with a reason containing `"enter it yourself"`.
  - `test_growth_warning`: 0.16 → text; 0.15 → `None`.
  - `test_net_debt`: long-term debt 100 + finance lease 10 − cash 30 = **80 USD**.
  - `test_cost_of_debt`: interest 5, debt 90 → 110 gives **0.05**; interest 50 gives missing.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: PASS. Manual check against Task 2's real company: print `history()` for the latest year and compare revenue and operating income to the 10-K on sec.gov. Note any mismatch for the user.
- [ ] **Step 5: Commit** `feat(core): historical FCFF and forecast drivers`.

### Task 5: Yahoo prices and Treasury rate

**Files:**
- Create: `src/financelab/providers/yahoo.py`, `src/financelab/providers/treasury.py`, `src/financelab/ingestion/market.py`
- Modify: `pyproject.toml` (add `yfinance`)
- Test: `tests/ingestion/test_market_ingestion.py`

**Interfaces:**
- Produces (providers):
  - `yahoo.latest_close(symbol) -> tuple[date, float, str]` (date, close, currency), from `Ticker(symbol).history(period="5d", auto_adjust=False)` and `fast_info.currency`.
  - `yahoo.weekly_adjusted(symbol, years=5) -> list[tuple[date, float]]`, from `history(period="5y", interval="1wk", auto_adjust=True)`.
  - `treasury.daily_csv(year: int) -> str`: the CSV text of the daily par yield curve for that year from home.treasury.gov. Confirm the exact URL on the site when implementing.
- Produces (ingestion):
  - `parse_treasury_10y(csv_text: str) -> list[tuple[date, Decimal]]`: the `10 Yr` column, as percent ÷ 100, with dates in `MM/DD/YYYY`.
  - `ingest_market(session, ticker, *, close=yahoo.latest_close, weekly=yahoo.weekly_adjusted, treasury_csv=treasury.daily_csv, today: date) -> MarketResult`. It:
    - inserts the latest real close of `ticker` under the real-close label (`on_conflict_do_nothing`);
    - for `ticker` and `^GSPC`, deletes then inserts that symbol's rows under the adjusted label;
    - inserts `UST10Y` rates.
  - Each part is caught separately. `MarketResult` has `price`, `adjusted`, `rate` fields, each `"ok"` or `"missing (<reason>)"`. A non-USD close counts as missing (`"currency is XXX, not USD"`).

- [ ] **Step 1: Write failing tests** with fake callables:
  - `test_parse_treasury_10y`: an illustrative CSV with header `Date,1 Mo,…,10 Yr,…` and row `11/26/2026,…,4.10,…` gives `[(date(2026,11,26), Decimal("0.041"))]`.
  - `test_float_to_decimal`: close `101.23456789` is stored as `Decimal("101.234568")`.
  - `test_yahoo_failure_reported`: `close` raises → `price == "missing (…)"` and the other parts are still `"ok"`.
  - `@needs_db test_adjusted_replaced_not_appended`: two runs with different adjusted series leave exactly the second series.
  - `@needs_db test_real_close_and_rate_idempotent`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement**, and add `python -m financelab.ingestion.market TICKER`.
- [ ] **Step 4: Run.** Expected: PASS. Manual check: `python -m financelab.ingestion.market AAPL` prints three `ok`s.
- [ ] **Step 5: Commit** `feat(ingestion): Yahoo prices and Treasury 10y rate`.

### Task 6: Beta regression (core)

**Files:**
- Create: `src/financelab/core/beta.py`
- Test: `tests/core/test_beta.py`

**Interfaces:**
- Produces:
  - `simple_returns(closes: list[Decimal]) -> list[Decimal]`.
  - `BetaResult(beta: Decimal, r_squared: Decimal, observations: int)`.
  - `regression_beta(stock: dict[date, Decimal], market: dict[date, Decimal], min_obs: int = 52) -> Tagged[BetaResult]`. It aligns the two series on common dates, then computes β = cov / var(market) and R² = cov² / (var_s · var_m). Missing if there are fewer than `min_obs` common return pairs or var(market) = 0.
  - `blume(beta: Decimal) -> Decimal`: 0.67·β + 0.33.

- [ ] **Step 1: Write failing tests:**
  - `test_simple_returns`: 100, 110, 99 → **0.10, −0.10**.
  - `test_beta_hand_example`: market returns 1 %, −1 %, 1 %, −1 % and stock returns 3 %, −1 %, 1 %, −3 % (built as close series, `min_obs=4`) → β **2**, R² **0.8**.
  - `test_too_few_observations`: missing, and the reason mentions `52`.
  - `test_blume`: 2 → **1.67**.
- [ ] **Step 2–4:** run (FAIL), implement, run (PASS).
- [ ] **Step 5: Commit** `feat(core): regression beta`.

### Task 7: Forecast, dated DCF and sensitivity (core)

**Files:**
- Modify: `src/financelab/core/company.py`, `src/financelab/core/valuation.py`
- Test: `tests/core/test_company.py`, `tests/core/test_valuation.py`

**Interfaces:**
- Produces:
  - `forecast(last_revenue: Money, drivers: Drivers, terminal_growth: Decimal, years: int = 5) -> Tagged[list[Money]]`. Growth in year t is `g0 + (gT − g0)·(t−1)/(years−1)`; with `years == 1` it is `gT`. Then revenue, EBIT, NOPAT, D&A, capex and ΔNWC give FCFF via `fcff`. The result is `ESTIMATED`. It is missing if any driver is missing.
  - `dcf(..., elapsed_years: Decimal = Decimal(0))`: a new keyword. Each forecast year and the terminal value are discounted at `t − offset − elapsed_years`. Missing if `elapsed_years < 0` or `elapsed_years >= 1`. Existing tests must still pass unchanged.
  - `sensitivity(forecast_fcff, discount_rate, terminal_growth, net_debt, minority_interest, diluted_shares, mid_year=False, elapsed_years=Decimal(0)) -> list[list[Tagged[Money]]]`: value per share over WACC deltas `(-0.02, -0.01, 0, 0.01, 0.02)` (rows) × growth deltas `(-0.01, -0.005, 0, 0.005, 0.01)` (columns). A cell where `dcf` is missing keeps its reason.

- [ ] **Step 1: Write failing tests:**
  - `test_forecast_two_years`: inputs are last revenue 100, start growth 10 %, terminal growth 2 %, margin 20 %, tax 25 %, D&A 5 %, capex 5 %, NWC 10 % of revenue change, `years=2`.
    - Year 1: revenue 110, so FCFF = 16.5 + 5.5 − 5.5 − 1.0 = **15.5**.
    - Year 2: revenue 112.2, so FCFF = 16.83 + 5.61 − 5.61 − 0.22 = **16.61**.
  - `test_dcf_elapsed_half_year`: FCFF [121], WACC 21 %, g 1 %, elapsed 0.5. Since 1.21^0.5 = 1.1: PV FCFF = **110**, TV = 121 × 1.01 / 0.20 = **611.05**, PV TV = **555.5**, EV = **665.5**.
  - `test_dcf_elapsed_out_of_range`: 1 → missing.
  - `test_sensitivity_centre_matches_dcf`: the centre cell equals the `dcf` value per share.
  - `test_sensitivity_impossible_cell`: WACC 3 %, g 2 %. The cell (−0.02, +0.01) is missing with the "growth must be below the discount rate" reason.
- [ ] **Step 2–4:** run (FAIL), implement, run all of `tests/core` (PASS).
- [ ] **Step 5: Commit** `feat(core): driver forecast, dated DCF, sensitivity grid`.

### Task 8: Company valuation service

**Files:**
- Create: `src/financelab/services/company_valuation.py`
- Test: `tests/services/test_company_valuation_service.py`

**Interfaces:**
- Consumes: all of the above; the DB via the session.
- Produces:
  - `Overrides` (frozen dataclass, all `Decimal | None` unless stated):
    - required to value: `erp`, `terminal_growth`;
    - optional overrides: `start_growth`, `ebit_margin`, `tax_rate`, `d_and_a_pct`, `capex_pct`, `nwc_pct_of_change`, `beta`, `cost_of_debt`, `price`;
    - `adjusted_beta: bool = False`, `mid_year: bool = False`, `years: int = 5`.

    Every given override becomes `ASSUMPTION`.
  - `CompanyValuation` (frozen dataclass):
    - identity and history: `ticker`, `name`, `as_of: date`, `history: list[YearFigures]`;
    - inputs: `drivers: Drivers` (with overrides applied), `growth_warning: str | None`, `beta: Tagged[BetaResult]`, `beta_used: Tagged[Decimal]`, `risk_free: Tagged[Decimal]`, `price: Tagged[Money]`, `cost_of_equity`, `cost_of_debt`, `wacc: Tagged[Decimal]`, `net_debt: Tagged[Money]`, `minority_interest: Tagged[Money]`, `diluted_shares: Tagged[Decimal]`;
    - outputs: `forecast: Tagged[list[Money]]`, `dcf: Tagged[DCFResult]`, `sensitivity: list[list[Tagged[Money]]] | None`, `needs_input: list[str]`.
  - `value_company(session, ticker: str, overrides: Overrides, today: date) -> CompanyValuation`. It raises `LookupError("no data for <T>; fetch it first")` if no `Company` row exists. `needs_input` lists, in this order, whichever of `erp`, `terminal_growth`, `price` and missing drivers are absent. When `needs_input` is non-empty, `dcf` is missing with the reason `"needs input: a, b"` and `sensitivity` is `None`. For the WACC weights, equity is the market value (price × latest diluted shares) and debt is `gross_debt` of the latest year. `elapsed_years` = (today − last period_end).days / 365; if that is 1 or more, `dcf` is missing with the reason `"latest 10-K is over a year old"`.
  - `fetch_company(session, ticker, today) -> dict` calls `ingest_company` then `ingest_market` and returns both summaries.

- [ ] **Step 1: Write failing tests** (`@needs_db`, inserting illustrative facts, prices and rates directly):
  - `test_needs_erp_and_growth`: with no overrides, `needs_input == ["erp", "terminal_growth"]`, `dcf` is missing, and `history` is filled.
  - `test_full_valuation_tags`: given erp and growth, `dcf.value` is present, `wacc.provenance == CALCULATED`, `drivers.ebit_margin.provenance == CALCULATED`, and the overridden `erp` is `ASSUMPTION`.
  - `test_no_price_asks_for_price`: with no real-close row, `"price" in needs_input`; with `Overrides(price=…)`, it values.
  - `test_loss_maker_reason_passed_through`: negative EBIT → `dcf.missing_reason` contains `"not positive"`.
  - `test_unknown_company`: raises `LookupError`.
- [ ] **Step 2–4:** run (FAIL), implement, run (PASS).
- [ ] **Step 5: Commit** `feat(services): company valuation orchestration`.

### Task 9: API endpoints

**Files:**
- Modify: `src/financelab/api/app.py`
- Test: `tests/api/test_api.py`

**Interfaces:**
- Consumes: `fetch_company`, `value_company`, `Overrides`.
- Produces:
  - `POST /api/companies/{ticker}/fetch` returns the fetch summary. It maps a `ValueError` to 422 with the message, and a missing `SEC_USER_AGENT` to 500 with the message.
  - `POST /api/companies/{ticker}/valuation` takes an `OverridesIn` body. Every rate is a percent string (`"5"` means 5 %), like the existing DCF form; `beta`, `price` and the bools are as typed. It returns `CompanyValuationOut`. Every `Tagged` serializes through the existing `TaggedOut` / `AmountOut` pattern, extended with `source: str | None`. A `LookupError` maps to 404.
  - Unparseable text maps to 422 with the field name, reusing `services.valuation._number`'s message style (move `_number` to `services/parsing.py` only if a second caller needs it; it does now, so move it and update the import).

- [ ] **Step 1: Write failing tests:** fetch on an unknown ticker → 422 with `"not found in SEC list"`; valuation on an unfetched ticker → 404; valuation with `erp="abc"` → 422 naming `ERP`. With the service patched to return a fixed `CompanyValuation`, every number in the JSON is a string.
- [ ] **Step 2–4:** run (FAIL), implement, run all of `pytest` (PASS).
- [ ] **Step 5: Commit** `feat(api): company fetch and valuation endpoints`.

### Task 10: Web page

**Files:**
- Create: `web/app/valuation/company/page.tsx`, `web/app/valuation/company/Explainer.tsx`
- Modify: `web/app/valuation/page.tsx` (add a link "Value a listed company →")

**Interfaces:**
- Consumes: the two endpoints from Task 9.

Layout, top to bottom, using the existing `sheet` / `panel` / `field` classes:
1. A ticker box with a **Fetch data** button. Show the fetch summary lines, including any `missing (…)`.
2. A history table: one column per year and one row per line item. Each cell shows the provenance tag, and its `source` appears on hover.
3. The assumptions panel:
   - ERP and terminal growth boxes, empty and required. Beside them as text: "Reference: Damodaran's implied ERP (link to pages.stern.nyu.edu/~adamodar)" and "10-year Treasury: <fetched value>".
   - Each driver shows its default and reasoning, with an override box.
   - Toggles for adjusted beta and mid-year.
4. The result: value per share against price, EV, equity, terminal share of EV, plus the WACC breakdown and beta with its R² and observation count.
5. The 5 × 5 sensitivity table.
6. If `needs_input` is non-empty, list what is needed instead of a result.

Explainer: the spec's "Known limitations" list, in plain words.

- [ ] **Step 1: Implement** the page. All calculation stays in the API, and values are displayed from strings.
- [ ] **Step 2: Verify in the preview** (`preview_start` from `.claude/launch.json`):
  - fetch AAPL; the page asks for ERP and growth;
  - enter illustrative values; a value per share and a 5 × 5 grid appear;
  - an unknown ticker shows the 422 message;
  - no console errors.
- [ ] **Step 3: Commit** `feat(web): company valuation page`.
