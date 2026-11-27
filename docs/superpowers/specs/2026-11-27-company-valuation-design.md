# Company valuation from real data: design

Date: 2026-11-27 · Status: awaiting approval (builder check done)

## Intent

Today the Valuation page runs a correct FCFF DCF (see `core/valuation.py`), but the user types every
input: forecast cash flows, WACC, growth, net debt, shares. The goal is that a user types a **US-listed
ticker** and FinanceLab produces a valuation from real data, while showing where every number came
from, so the student both **values real companies** and **learns where each DCF input comes from**.

A DCF cannot be fully automatic: history is fact, the forecast is judgment. So the feature splits
every number into:

- **Fetched** (`SOURCED`, with a link to the filing or data source): past financials, shares, debt,
  cash, price, risk-free rate.
- **Derived** (`CALCULATED`): historical FCFF, margins, tax rate, beta, WACC, the DCF itself.
- **Defaults the user can change** (`ASSUMPTION`): forecast drivers, each with its reasoning shown
  and an override.
- **Forecast** (`ESTIMATED`): the projected revenues and FCFFs built from those drivers.

## Goals

- Ticker in, valuation out, for US filers that report in US GAAP and USD.
- Every figure on screen carries its provenance tag and, if sourced, a source reference.
- Every default is visible, explained, and overridable; changing one re-runs the valuation.
- A WACC × terminal-growth sensitivity table, so the user sees how much the answer depends on them.
- Each step of the method is a pure, tested `core` function with a hand-checkable example.

## Non-goals (for now)

- Non-US companies, 20-F / IFRS filers, non-USD reporters.
- Banks (CLAUDE.md scope rule). Refused with an explanation, using the SEC SIC code.
- Quarterly / TTM figures. Annual 10-K figures only.
- Relative valuation (multiples), reverse DCF, Monte Carlo. Natural follow-ups, not this project.
- Scheduled background refreshes. Data is fetched when the user asks.

## Anti-goals (would be a failure even if it "works")

- Any invented number. Missing data shows as missing with a reason; never 0, never a silent guess.
- A default the user can't see or change.
- Committing Yahoo data to git (personal-use terms) or committing the SEC contact string.

## Approaches considered

| | Approach | Trade-off |
|---|---|---|
| A | Fetch EDGAR on every request, store nothing | Fewest files; but slow, results drift when SEC data is revised, no stored provenance |
| **B** | **Ingest into Postgres, value from the DB** | Matches the `providers → ingestion → db → services → core` layers; reproducible, offline, queryable; costs a migration and an ingest step |
| C | Cache raw EDGAR JSON files on disk | Simple and reproducible, but bypasses the DB layer and can't be queried |

**Chosen: B** (user's decision, 2026-11-27).

## Data sources (decided)

| Data | Source | Notes |
|---|---|---|
| Financial statements, shares, debt, cash | SEC EDGAR XBRL API: `data.sec.gov/api/xbrl/companyfacts/CIK##########.json` | Free, official. Ticker → CIK via `www.sec.gov/files/company_tickers.json`. SIC code via `data.sec.gov/submissions/CIK##########.json`. Every request needs a `User-Agent` naming the user + email: read from `SEC_USER_AGENT` in `.env` (never committed; user fills it in). Max 10 requests/second. |
| Share price, price history | Yahoo Finance via the `yfinance` library | **User's decision**: personal use, no redistribution. Unofficial; can break. Isolated in one provider file. Stored in the existing `prices` table with source `yahoo-finance (unofficial, personal use)`. A manually typed price remains possible as a fallback. |
| Risk-free rate | US Treasury daily par yield curve (10-year), official CSV from treasury.gov | Free, no API key. |

## Data model

New table **`financial_facts`**: one row per reported XBRL fact, stored raw (selection happens later,
so the raw record is never lost).

Columns: `cik`, `ticker`, `taxonomy` (`us-gaap` / `dei`), `concept` (e.g. `OperatingIncomeLoss`),
`unit` (`USD`, `shares`, `USD/shares`), `period_start` (null for balance-sheet instants), `period_end`,
`fiscal_year`, `fiscal_period`, `form`, `accession` (filing id), `filed`, `value` (`Numeric`, read as
`Decimal`), `provenance` (`SOURCED`), `source` (filing URL built from the accession), `loaded_at`.
Unique on (`cik`, `taxonomy`, `concept`, `unit`, `period_start`, `period_end`, `accession`), so
re-running ingest is idempotent, like `prices`.

Only the concepts the valuation needs are stored, not the full companyfacts file.

New table **`rates`**: `series` (e.g. `UST10Y`), `rate_date`, `value` (fraction), `provenance`,
`source`, `loaded_at`. Unique on (`series`, `rate_date`, `source`).

Company metadata (name, SIC, fiscal year end) comes from the submissions file. Store it in a
small `companies` table or alongside the facts; that's the builder's call.

## Picking figures from the facts (service layer, rules in `core`)

- Annual only: `form` 10-K (or 10-K/A), duration about one year (≈ 350–380 days).
- When a period was restated, use the value from the **latest-filed** filing, and show which one.
- Each line item has an **ordered list of fallback concepts**, because companies tag differently. The
  concept actually used is shown next to the number. Starting lists (the builder may extend them):
  - Revenue: `Revenues`, `RevenueFromContractWithCustomerExcludingAssessedTax`, `SalesRevenueNet`
  - EBIT: `OperatingIncomeLoss` (shown as "operating income, used as EBIT")
  - Tax rate: `IncomeTaxExpenseBenefit` ÷ `IncomeLossFromContinuingOperationsBeforeIncomeTaxes...`
  - D&A: `DepreciationDepletionAndAmortization`, `DepreciationAndAmortization`, `DepreciationAmortizationAndAccretionNet`
  - CapEx: `PaymentsToAcquirePropertyPlantAndEquipment`
  - Change in NWC: `IncreaseDecreaseInOperatingCapital`; fallback: year-on-year change in
    (`AssetsCurrent` − cash − marketable securities) − (`LiabilitiesCurrent` − current debt).
    Sign: check against a real filing in step 2 that the value ends up positive when working
    capital grows, which is `fcff`'s convention. Don't assume it either way.
  - Debt: `LongTermDebt` or (`LongTermDebtNoncurrent` + `LongTermDebtCurrent`), plus `ShortTermBorrowings`,
    `CommercialPaper`, `FinanceLeaseLiability`
  - Operating leases are **not** added to net debt or to D in WACC. Under US GAAP (ASC 842),
    operating lease cost is already inside operating income, so FCFF is already after lease payments.
    Adding the liability would count leases twice. (The IFRS 16 note in `dcf` applies to IFRS filers,
    who are out of scope.) Finance leases are debt-like, so they are included.
  - Cash: `CashAndCashEquivalentsAtCarryingValue` (+ `MarketableSecuritiesCurrent`)
  - Minority interest: `MinorityInterest`
  - Diluted shares: `WeightedAverageNumberOfDilutedSharesOutstanding` (latest year); shares
    outstanding `dei:EntityCommonStockSharesOutstanding` shown alongside
  - Interest expense: `InterestExpense`
- No concept found → that figure is missing with the reason "no XBRL fact for X in any 10-K".
- A missing figure makes only that year's FCFF missing. Historical averages use the years that
  exist and say which years they used. If no year has the figure, that driver has no default and
  the user must enter it; the API then returns "needs input: <driver>" instead of a valuation.
- Unit is not USD → refuse the company (no silent FX).

## Calculations (all pure `core` functions, each with a hand-checkable pytest)

1. **Historical FCFF per year**: reuses `core.valuation.fcff`.
2. **Historical drivers**: revenue growth (reuse `cagr`), EBIT margin, effective tax rate,
   D&A % revenue, CapEx % revenue, ΔNWC % of revenue change.
3. **Beta by regression**: β = cov(R_stock, R_market) / var(R_market), using weekly returns over
   5 years, market = S&P 500 (`^GSPC`). Also shows the number of observations and R².
   Raw beta is the default; adjusted (Blume: 0.67·β + 0.33) is a toggle.
   Returns use split- and dividend-adjusted closes, stored in `prices` under their own source
   label (`yahoo-finance adjusted (unofficial, personal use)`), so they never mix with the real
   closes used for market cap. Re-fetching replaces that source's rows for the symbol, because
   adjusted history is revised after every dividend or split.
4. **Cost of debt**: interest expense ÷ average total debt. Missing or implausible → user input.
5. **WACC**: reuse `capm_cost_of_equity` and `wacc`, with market-value equity = price × shares.
   **Equity risk premium and terminal growth have no default** (user's decision, 2026-11-27): the
   user types both, tagged `ASSUMPTION`. Next to the boxes the page shows reference points, not
   pre-filled values: a link to Damodaran's published implied ERP and the fetched 10-year Treasury
   yield (a common ceiling for long-run growth). Until both are entered, the API returns
   "needs input" with the history and the other drivers, so the user sees everything else first.
6. **Forecast** (ESTIMATED): N years (default 5). Revenue grows at a starting rate (default: the
   3-year historical revenue CAGR, with a warning when it is above 15%) that fades linearly to
   terminal growth by year N. EBIT margin, tax rate, D&A %, CapEx %, ΔNWC % are held at
   their historical averages (default 3 years) unless overridden. FCFF_t from `fcff`.
7. **DCF**: reuse `core.valuation.dcf`, valued **as of today**. Forecast year t ends t years
   after the last fiscal year-end, so it is discounted at t − (years elapsed since that year-end).
   That needs one new optional `dcf` argument, with its own test. Mid-year discounting is off by
   default (a toggle, as on the manual page). Limitation: net debt and shares are from the last
   balance sheet, not today.
8. **Sensitivity grid**: `dcf` re-run over WACC ± 1 and 2 points × terminal growth ± 0.5 and 1 point.

## Layers and files (indicative; builder may adjust names)

- `providers/sec_edgar.py`, `providers/yahoo.py`, `providers/treasury.py`: HTTP only, no validation.
- `ingestion/edgar.py`, `ingestion/yahoo_prices.py`, `ingestion/treasury.py`: validate, normalize,
  load; each also runnable as `python -m financelab.ingestion.<name> TICKER`.
- `db/models.py` + one Alembic migration for `financial_facts` and `rates`.
- `core/company.py` (figure selection rules, drivers, forecast), `core/beta.py`, plus additions to
  `core/valuation.py` for the sensitivity grid.
- `services/company_valuation.py`: load from the DB, call core, return everything tagged.
- `api/app.py`: `POST /api/companies/{ticker}/fetch` (runs ingestion) and
  `POST /api/companies/{ticker}/valuation` (body = overrides). Numbers as strings.
- `web/app/valuation/company/...`: ticker box, "Fetch data" button, history table, assumptions panel
  with overrides, result, sensitivity table. The existing manual DCF page stays.
- New dependency: `yfinance`. Add `SEC_USER_AGENT=` (empty) to `.env.example`.

## Build order (each step ends working and checked)

1. EDGAR provider + `financial_facts` table + ingest CLI. Check: ingest one company, inspect rows.
2. Figure selection + historical FCFF and drivers. Check: compare against the company's 10-K by hand.
3. Yahoo prices + Treasury rate + beta regression.
4. Forecast + WACC + DCF + sensitivity in the service.
5. API endpoints + web page.

## Testing

- Every `core` function gets a small, round, hand-checkable example as a pytest.
- Provider/ingestion tests use **illustrative** fixtures shaped like the real responses and labelled as
  such. No saved Yahoo responses are ever committed. No network in tests.

## Known limitations (shown on the page's explainer)

- XBRL tagging varies between companies; the fallback lists won't cover every filer.
- Operating income ≠ EBIT exactly (one-offs, other income); stock-based compensation is not deducted.
- Historical averages are a poor forecast for cyclical, fast-growing, loss-making or recently
  acquisitive companies; the DCF is only as good as the drivers.
- Beta from 5 years of weekly data is noisy (watch the R²).
- Multiple share classes (e.g. GOOGL/GOOG) can make price × shares wrong.
- Yahoo can break without notice; prices then need manual entry.

## Left to the builder

File and function names, the exact fallback concept lists, where company metadata lives,
the page layout details.
