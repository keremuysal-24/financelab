# Company Snapshot Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One page where a visitor types a US ticker and reads performance, business, balance sheet, cost of capital and a DCF value vs price, with no required typing.

**Architecture:** New pure functions in `core`; a Damodaran ERP provider stored in the existing `rates` table; `value_company` gains a sourced ERP and a house terminal growth; a thin `company_snapshot` service and one API endpoint; one Next.js page.

**Tech Stack:** Python 3.14, SQLAlchemy 2.0, FastAPI, openpyxl (new), pytest; Next.js 16 + TypeScript.

**Spec:** `docs/superpowers/specs/2026-11-29-company-snapshot-design.md`

## Global Constraints

- `core` stays pure: no I/O, DB, network. Formulas only in `core`.
- Money is `Decimal` in `Money`; rates are fractions (0.025 = 2.5%). Decimals cross HTTP as strings via `_jsonable`.
- Missing data: `Tagged(None, …, missing_reason=…)`, never 0.
- Provenance: ERP = SOURCED with source `"A. Damodaran, NYU Stern, implied ERP on <date>: <url>"`; house g = ASSUMPTION with source `"FinanceLab house assumption"`.
- `HOUSE_TERMINAL_GROWTH = Decimal("0.025")`.
- ERP series name `"ERP_DAMODARAN"`; file `https://pages.stern.nyu.edu/~adamodar/pc/implprem/ERPbymonth.xlsx`; never commit the file.
- Weekly prices fetched for 6 years; beta uses only the last 5 years before `today`.
- Business/Balance sheet figures are the unmodified 10-K history, never overrides.
- The working tree has unrelated uncommitted web changes: every commit `git add`s only the task's files.
- Each financial calculation gets a hand-checkable pytest example (CLAUDE.md).

## Review Focus

1. Stale ERP (latest row months old) → the source line shows its date so the visitor sees it; test asserts the date is in `erp.source` (Task 3).
2. Ticker with < 5 years of prices (recent IPO) → 5y CAGR is `None` with "price history starts <date>" reason, 1y still shown (Task 1).
3. Negative or zero EBITDA → net debt / EBITDA is `None` with reason, not a negative multiple (Task 1).
4. Visitor override of g ≥ WACC → value is `None` with the existing reason; range reports only valid cells (Task 1, Task 4).
5. Damodaran sheet layout changes (header missing) → ingestion reports `erp: missing (…)`, other market parts still load (Task 2).

---

### Task 1: Core measures

**Files:**
- Modify: `src/financelab/core/returns.py`, `src/financelab/core/company.py`, `src/financelab/core/valuation.py`
- Test: `tests/core/test_returns.py`, `tests/core/test_company.py`, `tests/core/test_valuation.py`

**Interfaces:**
- Produces:
  - `returns.years_before(d: date, years: int) -> date` (Feb 29 → Feb 28)
  - `returns.PeriodReturn(start_date: date, end_date: date, simple: Decimal, cagr: Decimal)` frozen dataclass
  - `returns.period_return(series: dict[date, Decimal], end: date, years: int) -> Tagged[PeriodReturn]`: end = latest close on/before `end`; start = latest close on/before `years_before(end, years)`; CAGR exponent n = (end_date − start_date).days / 365.25; currency-free (weekly closes are USD-checked at ingestion), so compute with `Money(x, "USD")` and call `simple_return`/`cagr`.
  - `company.revenue_cagr(hist: list[YearFigures], periods: int = 3) -> Tagged[Decimal]` (n = periods exactly)
  - `company.ebit_margin(y: YearFigures) -> Tagged[Decimal]`
  - `company.net_debt_to_ebitda(y: YearFigures) -> Tagged[Decimal]` (EBITDA = ebit + d_and_a; uses `net_debt(y)`)
  - `valuation.ValueRange(low: Money, high: Money, missing: int)` and `valuation.value_range(grid: list[list[Tagged[Money]]]) -> Tagged[ValueRange]` over rows 1–3 × cols 1–3

- [ ] **Step 1: Write failing tests**

```python
# tests/core/test_returns.py
def test_years_before_leap_day():
    assert years_before(date(2024, 2, 29), 1) == date(2023, 2, 28)

def test_period_return_hand_example():
    # 100 -> 200 over exactly 1461 days = 4 years: simple 100%, CAGR 2**(1/4)-1 = 18.92%
    s = {date(2021, 1, 1): D("100"), date(2025, 1, 1): D("200"), date(2025, 1, 3): D("999")}
    r = period_return(s, date(2025, 1, 2), 4).value
    assert (r.start_date, r.end_date, r.simple) == (date(2021, 1, 1), date(2025, 1, 1), D("1"))
    assert abs(r.cagr - D("0.189207")) < D("0.000001")

def test_period_return_short_history():
    r = period_return({date(2024, 6, 7): D("10"), date(2025, 1, 3): D("12")}, date(2025, 1, 3), 5)
    assert r.value is None and "2024-06-07" in r.missing_reason
```

```python
# tests/core/test_company.py  (build YearFigures the way existing tests there do)
# revenue 100 -> 133.1 over 3 years: CAGR 10%
assert abs(revenue_cagr(hist_with_revenues([100, 110, 121, D("133.1")])).value - D("0.1")) < D("1e-12")  # fractional power isn't exact
assert revenue_cagr(hist_with_revenues([110, 121, D("133.1")])).value is None  # needs 4 fiscal years
# ebit 20 on revenue 100: 20%
assert ebit_margin(year(revenue=100, ebit=20)).value == D("0.2")
# net debt 150 (debt 200 - cash 50), EBITDA 60 (ebit 40 + D&A 20): 2.5x
assert net_debt_to_ebitda(year(ebit=40, d_and_a=20, long_term_debt=200, cash=50)).value == D("2.5")
assert net_debt_to_ebitda(year(ebit=-30, d_and_a=10, long_term_debt=200, cash=50)).value is None
```

```python
# tests/core/test_valuation.py
def test_value_range_inner_3x3():
    m = lambda x: Tagged(Money(D(x), "USD"), Provenance.CALCULATED)
    gap = Tagged(None, Provenance.CALCULATED, missing_reason="growth >= WACC")
    grid = [[m("999")] * 5] + [[m("999"), m("10"), m("12"), gap, m("999")]] + [[m("999"), m("8"), m("11"), m("14"), m("999")]] * 2 + [[m("1")] * 5]
    r = value_range(grid).value
    assert (r.low.amount, r.high.amount, r.missing) == (D("8"), D("14"), 1)
```

- [ ] **Step 2: Run them and see them fail** — `.venv/bin/pytest tests/core -q` → ImportError / NameError for the new names.
- [ ] **Step 3: Implement the signatures above.** Reasons when missing: `"price history starts <first date>; need <years> years"`, `"needs 4 fiscal years of revenue"`, `"EBITDA is not positive, so the multiple is meaningless"`, `"no valid values in the inner sensitivity grid"`.
- [ ] **Step 4: Run** `.venv/bin/pytest tests/core -q` → all pass.
- [ ] **Step 5: Commit** the five files: `feat(core): period returns, revenue CAGR, leverage, value range`.

### Task 2: Damodaran ERP provider and ingestion; 6-year price fetch

**Files:**
- Create: `src/financelab/providers/damodaran.py`
- Modify: `src/financelab/ingestion/market.py`, `pyproject.toml` (add `"openpyxl",  # reads Damodaran's ERP spreadsheet`)
- Test: `tests/ingestion/test_market_ingestion.py`

**Interfaces:**
- Produces: `damodaran.ERP_URL: str`; `damodaran.erp_xlsx() -> bytes`; `market.parse_erp_by_month(xlsx: bytes) -> list[tuple[date, Decimal]]`; `market.ERP_SERIES = "ERP_DAMODARAN"`; `MarketResult.erp: str`; `ingest_market(..., erp_xlsx: Callable = damodaran.erp_xlsx, ...)`.

- [ ] **Step 1: Inspect the real file — ask the user first** (download of `ERPbymonth.xlsx` from pages.stern.nyu.edu, size shown). Save it under the scratchpad in its own empty folder, open it with `openpyxl` in `python -I`, and record the sheet name, the date column header and the header of the headline variant (trailing 12-month, adjusted payout; 4.41% on 2026-11-01). Put those as constants `ERP_SHEET`, `DATE_HEADER`, `ERP_HEADER` in `market.py`. Confirm whether values are fractions or percents.
- [ ] **Step 2: Failing tests.** Build a tiny workbook in-memory with openpyxl using those headers and two rows (2026-10-01 → 0.0420, 2026-11-01 → 0.0441):
  - `test_parse_erp_by_month` → `[(date(2026,10,1), D("0.042")), (date(2026,11,1), D("0.0441"))]`
  - `test_erp_missing_header_reported` → `ingest_market(..., erp_xlsx=lambda: workbook_without_header).erp.startswith("missing")` and `.rate == "ok"`
  - `test_erp_rows_stored` → a `Rate` row with series `"ERP_DAMODARAN"`, provenance `"SOURCED"`, source `damodaran.ERP_URL`; second ingest inserts no duplicate.
  - `test_weekly_fetched_six_years` → the fake `weekly` records `years == 6`.
  - Update `fakes()` to supply `erp_xlsx`.
- [ ] **Step 3: Run** `.venv/bin/pytest tests/ingestion -q` → new tests fail.
- [ ] **Step 4: Implement.** Provider mirrors `treasury.daily_csv` (urllib, `User-Agent: financelab`, timeout 30). Parser reads values through `str()` into `Decimal` (never float arithmetic), converts percents if Step 1 found them. `_load_erp` mirrors `_load_rate` with `on_conflict_do_nothing`. `_load_adjusted` calls `weekly(symbol, years=6)`. `main` prints `equity risk premium: …` and includes it in the exit check. Update the module docstring (6 years, ERP).
- [ ] **Step 5: Run** `.venv/bin/pip install -e '.[dev]'` then `.venv/bin/pytest tests/ingestion -q` → pass.
- [ ] **Step 6: Commit** the four files: `feat(ingestion): Damodaran implied ERP; six years of weekly prices`.

### Task 3: Sourced ERP, house g and 5-year beta window in `value_company`

**Files:**
- Modify: `src/financelab/services/company_valuation.py`
- Test: `tests/services/test_company_valuation_service.py`

**Interfaces:**
- Consumes: `ERP_SERIES` (Task 2), `years_before` (Task 1).
- Produces: `HOUSE_TERMINAL_GROWTH`; `_erp(session, today, override) -> Tagged[Decimal]` (latest `ERP_DAMODARAN` row on/before `today`, source per Global Constraints; missing reason `"no stored Damodaran ERP; enter the equity risk premium"`). Beta uses `_adjusted` filtered to dates ≥ `years_before(today, 5)` for both stock and index.

- [ ] **Step 1: Failing tests.**
  - Replace `test_needs_erp_and_growth` with `test_needs_erp_only`: no ERP rows → `needs_input == ["erp"]`, `terminal_growth.value == D("0.025")`, provenance ASSUMPTION, source `"FinanceLab house assumption"`.
  - `test_sourced_erp_used`: insert ERP rows 2026-10-01 (0.042) and 2026-11-01 (0.0441), `today=2026-11-15`, no erp override → `erp.value == D("0.0441")`, SOURCED, `"2026-11-01" in erp.source`; a row dated after `today` is ignored.
  - `test_beta_uses_last_five_years`: adjusted rows older than 5 years with wild returns do not change beta vs the same fixture without them.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/services/test_company_valuation_service.py -q` → fail.
- [ ] **Step 3: Implement** the three changes; overrides still win.
- [ ] **Step 4: Run** the whole suite `.venv/bin/pytest -q` → pass (fix API tests that asserted the old `needs_input`).
- [ ] **Step 5: Commit**: `feat(services): sourced ERP, house terminal growth, five-year beta window`.

### Task 4: Snapshot service and API endpoint

**Files:**
- Create: `src/financelab/services/company_snapshot.py`
- Modify: `src/financelab/api/app.py`
- Test: `tests/services/test_company_snapshot_service.py`, `tests/api/test_company_api.py`

**Interfaces:**
- Consumes: Task 1 functions, `value_company`, `_adjusted`.
- Produces: `CompanySnapshot` frozen dataclass: `valuation: CompanyValuation`, `return_1y: Tagged[PeriodReturn]`, `cagr_5y: Tagged[PeriodReturn]`, `revenue_growth_3y`, `ebit_margin`, `net_debt_to_ebitda: Tagged[Decimal]`, `reported_net_debt: Tagged[Money]` (from `net_debt(history[-1])`, never the override), `value_range: Tagged[ValueRange] | None`, `upside: Tagged[Decimal]` (= `simple_return(price, value_per_share)`; missing when either is). `company_snapshot(session, ticker, ov: Overrides, today) -> CompanySnapshot`. Endpoint `POST /api/companies/{ticker}/snapshot` with `OverridesIn`, same error mapping as `company_valuation`.

- [ ] **Step 1: Failing tests.** Reuse the valuation service fixture: snapshot `revenue_growth_3y`/`ebit_margin` equal the hand values from the fixture's revenues; with `Overrides(net_debt=…, ebit_margin=…)` the Business/Balance values are unchanged; `upside` = value/price − 1 (hand example: value 12, price 10 → 20%). API test: response 200, `upside.display` ends with `%`, `net_debt_to_ebitda.display` ends with `x`, every number a string.
- [ ] **Step 2: Run** → fail.
- [ ] **Step 3: Implement.** In `app.py` add `"revenue_growth_3y", "upside", "simple", "cagr"` to `RATE_KEYS` and a `MULTIPLE_KEYS = {"net_debt_to_ebitda"}` shown as `f"{x:.2f}x"` in `_display`.
- [ ] **Step 4: Run** `.venv/bin/pytest -q` → pass.
- [ ] **Step 5: Commit**: `feat(api): company snapshot endpoint`.

### Task 5: Web page

**Files:**
- Create: `web/app/company/page.tsx`
- Modify: `web/lib/sections.ts` (add `{ slug: "company", name: "Company", about: "Pick a ticker: returns, business, debt and value in one page", status: "Live", built: true }` first)

**Interfaces:**
- Consumes: `POST /api/companies/{ticker}/fetch`, then `POST /api/companies/{ticker}/snapshot` with `{}` or `{terminal_growth, erp}` from the inline fields. Reuse the `Tag` type and S/C/E/A badge style from `web/app/valuation/company/page.tsx`.

- [ ] **Step 1: Build** the six sections from the spec in order; each figure shows `display`, its tag and `source`/`missing_reason`. The value section prints "ERP x% (Source: A. Damodaran, NYU Stern, <date>)" and "g 2.50% (FinanceLab assumption)" beside the value, with two inputs and a Re-run button. Show start/end dates of the 1y and 5y returns. Link to `/returns` and `/valuation/company` explainers. No calculations in TSX.
- [ ] **Step 2: Verify** `cd web && npm run build && npm test` → pass; start the dev servers from `.claude/launch.json`, load `/company`, enter a ticker already fetched (no invented data), check every section renders, no console errors, and a g override changes the value. Screenshot.
- [ ] **Step 3: Commit** the two files: `feat(web): company snapshot page`.
