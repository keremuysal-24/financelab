# FinanceLab

Financial research terminal (macro, equity valuation, portfolio). See `CLAUDE.md` for rules and architecture.

## Setup

```bash
python3.14 -m venv .venv
.venv/bin/pip install -e ".[dev]"
cp .env.example .env   # then change the password
docker compose up -d   # PostgreSQL 16, localhost only
set -a && source .env && set +a   # load DATABASE_URL into this shell
.venv/bin/alembic upgrade head    # create/update tables
```

New table or column: edit `src/financelab/db/models.py`, then
`.venv/bin/alembic revision --autogenerate -m "what changed"`, review the file in
`src/financelab/db/migrations/versions/`, and run `alembic upgrade head`.

## Run

## Tests

```bash
(set -a && source .env && set +a && .venv/bin/pytest -q)   # with the DB: every test runs, each rolls back
```

```bash
.venv/bin/pytest -q   # without DATABASE_URL: tests marked needs_db skip
```

```bash
npm --prefix web run lint && npm --prefix web test && npm --prefix web run build
```

Test fixtures use small round numbers labelled illustrative, never real data. Each calculation has a
hand-checkable example that matches the FinanceLab Finance Guide.

The website is two processes: the Python API and the Next.js frontend (which proxies `/api` to it).

```bash
.venv/bin/uvicorn financelab.api.app:app --port 8010 --reload
```

```bash
npm --prefix web install   # first time only
npm --prefix web run dev -- --port 3001
```

Open http://localhost:3001. Set `FINANCELAB_API_URL` if the API runs elsewhere.

## Pages

| Page | What is on it | Needs the DB |
|---|---|---|
| `/` | Home: links to every section | no |
| `/returns` | Simple and annualised returns, XIRR, TWR vs MWR, real returns | no |
| `/company` | Overview, DCF with sensitivity and Excel export, scenarios, trading comps, football field, SOTP, credit and covenant headroom, LBO | yes (LBO and manual DCF: no) |
| `/company/tear-sheet?ticker=KO` | One-page tear sheet, prints to one A4 page (`&shares=` for ESEF reports with no share count) | yes |
| `/macro/memo` | One-page macro memo: three key messages, the figures with sources, the assumptions | yes |
| `/macro` | Dutch CPI, real ECB policy rate, real 10y yields NL vs euro area (market breakeven or survey), euro yield curve, NL vs euro area, Taylor rule, debt dynamics, house prices, CPB forecast errors | yes |
| `/portfolio` | Risk metrics and Excel export, rolling risk, frontier, factor regression, tracking error, rebalancing, attribution, currency hedge, bonds, pension funding and stress tests | mostly (rebalance, attribution, stress, funding on typed inputs: no) |
| `/spending` | Dutch bank export analysis: categories, savings rate, budget vs actual (local only) | no |
| `/data` | Data quality per price series, import log, inventory of stored series | yes |
| `/notes` | Study notes (the student's own) | no |

## API endpoints

The API turns Decimals into strings ("0.035" plus a display like "3.50%"), so no number is turned into a float
on the way. "Needs DB" endpoints answer 503 when `DATABASE_URL` isn't set and 404 when the data isn't loaded yet.

| Method | Endpoint | Needs DB | What it returns |
|---|---|---|---|
| POST | `/api/returns` | no | Simple, annualised and per-period returns of a value series |
| POST | `/api/returns/xirr` | no | Money-weighted return (XIRR) of dated cash flows |
| POST | `/api/returns/twr-vs-mwr` | no | Time-weighted vs money-weighted return of the same account, and why they differ |
| POST | `/api/returns/real` | no | Nominal return deflated by inflation (Fisher) |
| POST | `/api/valuation/dcf` | no | DCF on typed inputs (no stored company needed) |
| POST | `/api/valuation/lbo` | no | A simple LBO on typed assumptions: year-by-year debt paydown, MOIC, IRR, value-creation bridge, IRR grid. |
| POST | `/api/valuation/lbo.xlsx` | no | The same LBO as an Excel model with live formulas: inputs, debt schedule, bridge, checks, IRR grid. |
| GET | `/api/peer-sets` | yes | Preset peer groups for AEX companies, with which members are stored and how to load the others. |
| POST | `/api/companies/{ticker}/fetch` | yes | Load a company's filings and prices from SEC EDGAR / market data into the DB |
| POST | `/api/companies/{ticker}/valuation` | yes | DCF on stored financials: FCFF, WACC, EV-to-equity bridge, sensitivity table |
| POST | `/api/companies/{ticker}/valuation.xlsx` | yes | The same valuation as /valuation, as an Excel model with live formulas. |
| POST | `/api/companies/{ticker}/scenarios.xlsx` | yes | Bear / base / bull as an Excel sheet with live formulas. |
| POST | `/api/companies/{ticker}/scenarios` | yes | Bear / base / bull: the DCF with starting growth and EBIT margin shifted down and up by the typed points. |
| POST | `/api/companies/{ticker}/snapshot` | yes | Tear-sheet figures: returns, margins, net debt, valuation inputs, sources |
| POST | `/api/companies/{ticker}/credit` | yes | Leverage and interest cover per year, and the headroom on typed covenant limits. |
| POST | `/api/companies/{ticker}/credit.xlsx` | yes | The same credit view as an Excel model with live formulas. |
| POST | `/api/companies/{ticker}/comps` | yes | Trading comparables for a peer set: EV/EBITDA, EV/EBIT, P/E with median and quartiles |
| POST | `/api/companies/{ticker}/comps.xlsx` | yes | The same comps as an Excel sheet: figures as inputs, multiples, MEDIAN/QUARTILE and implied value as formulas. |
| POST | `/api/companies/{ticker}/football-field` | yes | DCF range vs comps range vs 52-week price range |
| GET | `/api/macro/inflation` | yes | Dutch CPI inflation, recomputed from the index and checked against CBS's own rate |
| GET | `/api/macro/house-prices` | yes | Dutch existing-home prices (CBS 85773NED): last 13 months, nominal vs real growth, worst falls on record. |
| GET | `/api/macro/inflation/period` | yes | Dutch CPI inflation between two months (YYYY-MM), in total and per year. |
| GET | `/api/macro/real-policy-rate` | yes | The ECB deposit rate, SPF expected inflation and the real rate between them, as known on `today`. |
| GET | `/api/macro/real-long-rates` | yes | Dutch and euro area 10y yields, nominal and real (deflated by SPF longer-term expectations), with history. |
| GET | `/api/macro/yield-curve` | yes | The euro AAA spot curve (annually compounded) on the latest day on or before `today`, and a year earlier. |
| GET | `/api/macro/term-spread` | yes | The euro AAA 10y - 2y spread at each month's end; negative = inverted curve. |
| GET | `/api/macro/nl-vs-euro-area` | yes | Inflation, unemployment and GDP growth for NL and the euro area (Eurostat), with the gap in pp. |
| GET | `/api/macro/taylor-rule` | yes | Taylor rule on the latest euro area inflation vs the ECB deposit rate; r* and the output gap typed in percent. |
| GET | `/api/macro/debt-dynamics` | yes | Debt ratio history split into snowball, primary balance and stock-flow, and a 10-year projection. |
| GET | `/api/macro/cpb-forecasts` | yes | CPB September forecasts vs outcomes (first published and latest), with ME, MAE and RMSE per horizon. |
| GET | `/api/macro/cpb-forecasts.xlsx` | yes | The CPB forecast track record as an Excel workbook: errors, ME, MAE, RMSE and Theil's U as formulas. |
| GET | `/api/data/quality` | yes | Gaps, stale runs, outliers, feed age, currencies and last load time for every stored price series (or one symbol). |
| GET | `/api/data/imports` | yes | The latest 50 import runs, newest first. |
| GET | `/api/data/inventory` | yes | Every stored rate and macro series: observations, first and last date, last load time, sources. |
| GET | `/api/portfolio/risk` | yes | Risk metrics from stored weekly closes. risk_free and confidence are typed in percent; blank uses the stored 10y yield. |
| GET | `/api/portfolio/risk.xlsx` | yes | The same risk figures as /risk, as an Excel workbook whose figures are formulas over the weekly closes. |
| POST | `/api/portfolio/report.xlsx` | yes | Monthly report: Summary, Risk, Prices, Attribution and Stress sheets, every figure a live formula. |
| GET | `/api/macro/memo` | yes | One-page macro memo: three key messages, every figure with its period and source, and the assumptions. |
| GET | `/api/portfolio/tracking` | yes | Tracking error, active return, information ratio and beta against a benchmark (default: the index for its currency). |
| GET | `/api/portfolio/bond` | yes | Price, yield, duration and convexity of an annual-coupon bond: at a typed yield, or on the stored ECB AAA curve. |
| GET | `/api/portfolio/funding-curve-risk` | yes | Key-rate durations of the liabilities and the funding ratio under curve twists. |
| GET | `/api/portfolio/funding.xlsx` | yes | The funding ratio as an Excel sheet: one row per payment year, rate shocks re-priced with live formulas. |
| GET | `/api/portfolio/funding-curve` | yes | The same funding ratio with euro liabilities discounted on the stored ECB AAA curve instead of one flat rate. |
| GET | `/api/portfolio/funding` | no | Funding ratio of a level stream of pension payments, and its sensitivity to parallel rate shocks. rate in percent. |
| POST | `/api/portfolio/stress` | no | The fund and its funding ratio under typed shocks: combined, then each shock alone. Every shock is an assumption. |
| POST | `/api/portfolio/attribution` | no | Brinson allocation, selection and interaction per sector for one period, with a check that they sum to the active return. |
| POST | `/api/portfolio/rebalance` | no | Drift from target weights, whether any holding is outside its band, and the trades back to target. |
| GET | `/api/portfolio/min-variance` | yes | Minimum-variance weights for comma-separated tickers, from stored weekly closes. |
| GET | `/api/portfolio/frontier` | yes | Efficient frontier (short sales allowed) for comma-separated tickers, from stored weekly closes. |
| GET | `/api/portfolio/rolling` | yes | Rolling 36-month volatility of two tickers and their rolling correlation, from stored weekly closes. |
| POST | `/api/portfolio/hedging` | yes | A US-dollar share seen by a euro investor: dollar return, euro return unhedged, and with a rolling one-month hedge. |
| POST | `/api/portfolio/factors` | yes | Fama-French 3-factor regression on monthly returns. |
| POST | `/api/spending/analyze` | no | Monthly income, spending per category, savings rate, recurring payments and budget vs actual. Not stored. |
| POST | `/api/companies/{ticker}/football-field.xlsx` | yes | The football field's ranges as an Excel table with a native bar chart. |
| POST | `/api/companies/{ticker}/sotp` | yes | Sum-of-the-parts: segment EBITDA x multiple, through the equity bridge |

## Loading data

Each loader records its run in the import log (`/data`). Check a source's licence before storing its data.

| Command | Loads |
|---|---|
| `python -m financelab.ingestion.edgar TICKER` | US company filings from SEC EDGAR |
| `python -m financelab.ingestion.esef TICKER LEI` | EU company annual reports (ESEF) from filings.xbrl.org |
| `python -m financelab.ingestion.market TICKER` | Latest close and weekly prices for one company |
| `python -m financelab.ingestion.prices file.csv` | Prices from a CSV (see below) |
| `python -m financelab.ingestion.cbs` | Dutch CPI and house prices (CBS StatLine) |
| `python -m financelab.ingestion.ecb` | ECB deposit rate, euro AAA curve, 10y yields NL and euro area, SPF expectations |
| `python -m financelab.ingestion.bundesbank` | Inflation-linked Bund real yield and the Bund curve, for breakeven inflation (Deutsche Bundesbank) |
| `python -m financelab.ingestion.eurostat` | NL vs euro area indicators (incl. core HICP) and government debt data |
| `python -m financelab.ingestion.cpb` | CPB September forecasts and outcomes |

Run each with `.venv/bin/python` after loading `.env`. `camt` is a parser used by `/spending`, not a loader. The factor regression and the currency hedge load
Fama-French factors (Ken French data library), EUR/USD and monthly prices themselves when they run.

## Import prices from a CSV

Columns: `symbol,date,close,currency` (date as `YYYY-MM-DD`, close with at most 6 decimals).
Only import data you are allowed to use; don't commit licensed price files.

```bash
.venv/bin/python -m financelab.ingestion.prices path/to/prices.csv
```

All-or-nothing: if any row is invalid, nothing is loaded and each bad line is listed.
Re-importing the same file skips rows already present.
