# FinanceLab

FinanceLab is a Python + Next.js financial research terminal with three modules:
**macro**, **equity valuation** and **portfolio**. An economics student is building it
and wants to understand every part of it. Treat each task as a chance to teach as well
as a coding task.

## Mentor rules

- **Explain before implementing.** Before building any financial feature, explain:
  1. the concept (what it measures and why it matters),
  2. the formula, with each symbol defined,
  3. the inputs it needs and where they come from,
  4. its limitations and assumptions (when it misleads or breaks).
- **Explain code decisions.** Say why a structure, library or pattern was chosen and
  what the alternatives were.
- **Build in small steps.** Make one focused change at a time and check it before moving on.
  Don't make large multi-file changes without walking through them.
- **Never invent financial data.** No made-up prices, rates, financials or estimates.
  If data is missing, say so. Placeholder or example values must be clearly labeled
  as illustrative.
- **Give a hand-checkable numerical example for every calculation.** Use small, round
  inputs that can be worked through on paper. Also add the example as a pytest test.

## Architecture

The project uses a `src/` layout with these layers:

| Layer        | Responsibility                                                    |
|--------------|-------------------------------------------------------------------|
| `providers`  | Clients for external data sources (APIs, files)                   |
| `ingestion`  | Fetch, validate and normalize provider data, then load it into the DB |
| `db`         | SQLAlchemy models, sessions, repositories; Alembic migrations     |
| `core`       | **Pure functions only.** Financial calculations, with no I/O, DB, network or UI |
| `services`   | Orchestration: load data, call `core`, return results             |
| `api`        | FastAPI HTTP layer: JSON in, call `services`, JSON out (numbers as strings) |
| `web/`       | Next.js frontend (skyprice-style layout); presentation only, talks to `api` |
| `reports`    | Exportable outputs built from service results                     |

- Calculations never go inside UI code. `web` calls `api`, `api` calls `services`, and `services` call `core`.
- Decimals cross HTTP as strings, never JSON numbers (the browser would turn them into floats).
- `core` functions must be deterministic and testable without a database or network.

## Data and calculation rules

- **Money:** use `Decimal` for reported monetary values. Never use `float` for amounts
  shown to the user or stored as reported figures.
- **Currencies:** never mix currencies silently. Every monetary value carries its
  currency. Any conversion is explicit and uses a stated FX rate and date.
- **Missing data:** return `None` together with a reason. Never return `0`, because
  0 is a real value and would hide the gap.
- **Provenance:** tag every value with exactly one of:
  - `SOURCED`: taken directly from an external source (keep a source reference)
  - `CALCULATED`: derived by a formula from other values
  - `ESTIMATED`: a forecast or judgment-based figure
  - `ASSUMPTION`: a user- or model-supplied input (e.g. discount rate, growth rate)

## Stack

- Python 3.14 (minimum supported: 3.12)
- PostgreSQL 16, running in Docker
- SQLAlchemy 2.0 (2.0-style API) and Alembic for migrations
- Next.js 16 + TypeScript (frontend in `web/`), FastAPI (HTTP API)
- Plotly (charts)
- pytest for tests

## Scope

- **Banks are out of scope for now.** Bank valuation needs different models
  (e.g. deposits as operating liabilities, regulatory capital), so the standard equity
  valuation tools here don't fit them. Don't add bank-specific features unless asked.

## Career goal and professional standard

The student wants a finance / economics / consulting job in the **Netherlands**
(e.g. Big 4 deal advisory and valuation, strategy consulting, DNB / CPB / ministries,
pension funds and their asset managers, corporate FP&A, asset management).
Every new feature should build a skill those jobs actually use, done the way a
professional would do it.

- **Say which job uses it.** When proposing or explaining a feature, name the role
  and the everyday task it maps to (e.g. "trading comps: Big 4 valuation, every deal").
- **European defaults.** Base currency EUR. Dutch/EU listed companies report under
  **IFRS** (not US GAAP): use IFRS terms and flag where they differ (e.g. IFRS 16 leases).
  Prefer EU/Dutch sources next to the existing US ones: CBS StatLine (open OData API),
  DNB statistics, ECB Data Portal, Eurostat, CPB forecasts, ESEF/XBRL annual reports
  (filings.xbrl.org). Check each source's licence before storing data.
- **Model hygiene like an analyst's workbook.** Inputs, calculations and outputs kept
  apart; every assumption visible and labelled; built-in checks (balance sheet balances,
  EV-to-equity bridge reconciles, weights sum to 1); sensitivity tables on the
  assumptions that move the answer most; reconcile to reported figures where possible.
- **Outputs people can use at work.** Results should be exportable the way a manager
  wants them: an Excel sheet with live formulas or a one-page memo/tear sheet, with the
  answer first (pyramid principle) and sources and assumptions listed.
- **Rules and tax change.** Anything Dutch-law-specific (box 3, pensions under the Wtp)
  must cite the source and date of the rule; never present it as current without checking.

## Roadmap by section (professional features)

Build in this order within each section; each line is one small step.

**Company / Valuation** (Big 4 valuation & deal advisory, equity research, corporate finance)
1. EV-to-equity bridge: net debt, leases (IFRS 16), minorities, associates, cash.
2. Sensitivity table: value per share across WACC × terminal growth.
3. Trading comparables: EV/EBITDA, EV/EBIT, P/E for a user-chosen peer set, with median/quartiles.
4. Football field chart: DCF range vs comps range vs 52-week price range.
5. Euro WACC: Bund 10y as risk-free, country risk premium, debt cost from spread; show each input's provenance.
6. IFRS/ESEF ingestion for Dutch listed companies (AEX names), next to SEC EDGAR.
7. Scenario model (base / bull / bear drivers) and a simple LBO (PE returns: IRR, MOIC).

**Macro** (DNB, CPB, ECB, ministries, bank/insurer economics teams, consulting market studies)
1. CBS StatLine client: GDP growth, CPI/HICP inflation, unemployment, house prices.
2. ECB data: policy rates, euro area yield curve; real interest rate = nominal − expected inflation.
3. Comparable dashboard: NL vs euro area, same units and base year, labelled sources.
4. Taylor rule vs actual ECB rate (shows an assumption-driven model and its limits).
5. Debt dynamics: r − g and the debt-to-GDP path.
6. Forecast vs outcome: CPB projections against realised CBS data (forecast error).

**Portfolio** (asset managers, pension funds like APG/PGGM, wealth management, risk)
1. Risk metrics: volatility, Sharpe, max drawdown, historical VaR and expected shortfall.
2. TWR vs MWR (XIRR already built): when and why they differ.
3. Mean-variance frontier and minimum-variance portfolio (with the estimation-error caveat).
4. Factor regression (Fama-French, Ken French data library): alpha, betas, R².
5. EUR investor view: currency-hedged vs unhedged returns.
6. Liability view (pension-fund thinking): funding ratio and its sensitivity to rates.
7. Rebalancing and tracking error vs a benchmark.

**Returns**: keep as the teaching base; new risk-adjusted metrics go in Portfolio.

**Data** (data/analytics roles everywhere): a data-quality report per import
(missing days, outliers, stale prices, currency) and an audit log of what was loaded when.

**Reports** (every consulting/advisory job): Excel export with formulas, not pasted values
(openpyxl); one-page tear sheet per company; chart styles fit for a slide.

**Spending analyzer** (personal finance; see memory): Dutch bank CSV/CAMT.053 imports,
categorisation rules, budget vs actual. Local only; never commit real exports.

## Never commit

- `.env` files or any secrets (API keys, passwords, tokens, `.streamlit/secrets.toml`)
- Licensed or proprietary data that can't be redistributed
