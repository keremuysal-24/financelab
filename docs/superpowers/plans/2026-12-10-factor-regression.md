# Factor Regression Implementation Plan

**Goal:** Fama-French 3-factor regression for a USD or EUR ticker on the Portfolio page.
**Spec:** `docs/superpowers/specs/2026-12-10-factor-regression-design.md` (execute inline, test first)

## Constraints
`Decimal` only; no new dependency; missing = `None` + reason; French data never committed; fixtures illustrative.

## Review focus
- A gap month in prices: no return spanning two months.
- French file's annual table and −99.99 codes: not read as monthly data.
- EUR ticker without FX for a month: that month is dropped, never left unconverted.
- Download failure with data already stored: still computes, and says so.
- Currency other than USD/EUR: refused.

## Tasks
- [ ] **1. Core** `core/factors.py`, `tests/core/test_factors.py`
  - `monthly_returns(closes: dict[date, Decimal], usd_per_unit: dict[date, Decimal] | None) -> dict[date, Decimal]` (keys are month starts)
  - `regress(y: list[Decimal], factors: list[list[Decimal]]) -> Tagged[Regression]`; `Regression(coefficients, t_stats, r_squared, observations)`, alpha first
  - Tests: spec's x=(−1,−1,1,1) example; +10% EUR with 1.00→1.10 = 21%; gap month; collinear factors.
- [ ] **2. Data** `providers/french.py`, `providers/yahoo.py:monthly_adjusted`, `ingestion/factors.py`, `tests/ingestion/test_factors_ingestion.py`
  - `parse_french_csv(text) -> list[tuple[date, dict[str, Decimal]]]`, `parse_fx_csv(text) -> dict[date, Decimal]`
  - `load_factors(session, region, fetch)`, `load_fx(session, fetch, today)`, `load_monthly(session, symbol, fetch)`
- [ ] **3. Service + API** `services/factors.py`, `POST /api/portfolio/factors {symbol}`, `tests/services/test_factors_service.py`
  - `factor_regression(session, symbol, today, ...fetchers) -> FactorResult`; last 60 months, at least 36.
- [ ] **4. Web** `FactorRegression` panel in `web/app/portfolio/page.tsx`; check in browser with AAPL and ASML.AS.
