# FinanceLab overnight backlog

Written 2026-12-11 after checking the code against the CLAUDE.md roadmap. Most roadmap steps
already work end to end (core → service → API → web). This list is what is still missing or
half-wired, plus the next professional features.

## How to run this file (rules for the agent)

1. Work top to bottom. Take the first task whose box is `[ ]` and that is not marked BLOCKED.
2. Before the code, write the explanation CLAUDE.md asks for (concept, formula with symbols,
   inputs and sources, limits, hand-checkable example, which job uses it). Put it in the Claude Doc
   "The FinanceLab Finance Guide" (id 7f52126d-a318-4bdc-b955-224928e5b86a) in the matching
   Part. If the Docs connector is not available, append it to `docs/explanations-pending.md`.
3. Build in the layers: `core` (pure) → `services` → `api` (Decimals as strings) → `web`.
   Every calculation gets a pytest test using the hand-checkable example.
4. **Done means all of these pass:**
   - `.venv/bin/pytest -q` has no failures (DB tests may skip)
   - `npm --prefix web run lint` passes
   - `npm --prefix web run build` passes (only for tasks that touch `web/`)
   - `npm --prefix web test` passes (only if `web/lib` changed)
5. When done: tick the box, add one line to the Log at the bottom (date, task, commit hash, what
   you checked), and commit on `main` with a conventional message (`feat(portfolio): ...`).
   Never push; the user pushes.
6. **No questions.** If a task needs a decision, take the most conservative option that follows
   CLAUDE.md, write the decision in the Log, and carry on. If a task truly cannot be done
   (needs data you don't have, a licence check, a real bank export, a login), mark it
   `BLOCKED: <reason>` in this file and move to the next task. Do not stall on it.
7. **Hard limits, overnight included:**
   - Never invent financial data. Test fixtures use small round numbers, labelled illustrative.
   - Don't download and store data from a source whose licence you haven't checked; mark BLOCKED.
   - No new Python or npm dependency without a one-line reason in the Log; prefer what's installed.
   - Never commit `.env`, secrets, real bank exports or licensed data.
   - If the test suite goes red and you can't fix it in 3 attempts, `git restore` the task's
     changes, mark it BLOCKED with the error, and move on. Never leave `main` red.
   - Banks remain out of scope (bank valuation), personal spending is in scope.

## Phase 0: Green baseline

- [x] **0.1 Commit the pending blog removal.** The working tree already deletes `web/app/blog`
  and `web/content/blog` (the user decided on 2026-12-11). Check that `npm --prefix web run build`
  passes and nothing still links to `/blog`, then commit as `refactor(web): remove the blog section`.
- [x] **0.2 Fix the 7 bond-service test failures without a database.**
  `tests/services/test_bond_service.py` raises `DATABASE_URL is not set` instead of skipping.
  Either mark the DB-dependent tests with `needs_db` from `tests/conftest.py`, or (better, if the
  calculation doesn't need the DB) make the service accept its curve as input so the test runs
  without one. Check: `.venv/bin/pytest -q` shows 0 failed.

## Phase 1: Built in `core`, not yet available in the app

Each of these has a tested core function but stops before the API or the page.

- [x] **1.1 TWR vs MWR (Portfolio roadmap 2).** `core/returns.twr` exists and `xirr` is wired.
  Add a service + `POST /api/returns/twr-vs-mwr` taking dated cash flows and valuations,
  returning both rates and the gap. On the Returns page, show both side by side with a one-line
  reading ("MWR below TWR: money went in before a weak period"). Job: performance reporting at
  APG/PGGM, GIPS-style reporting in asset management.
- [x] **1.2 Debt-stabilising primary balance.** `core/macro.debt_stabilising_balance` is in the
  service but not the API. Add it to `/api/macro/debt-dynamics` output and show it under the
  debt-path chart. Job: CPB / Ministry of Finance fiscal sustainability notes.
- [x] **1.3 Term spread chart.** `core/macro.term_spread` is used by a service but has no
  endpoint. Add `/api/macro/term-spread` (10y − 2y, euro area curve already ingested) and a
  macro chart with the inversion periods shaded. Job: ECB/DNB monitoring, asset-allocation
  research.
- [x] **1.4 Pension funding twists.** `core/pension.funding_twists` exists in the service.
  Check whether the Pension Funding panel shows it; if not, expose it in `/api/portfolio/funding-curve-risk`
  and add a small table (steepener / flattener → funding ratio change). Job: pension fund ALM.
- [x] **1.5 LBO sensitivity.** `core/lbo.lbo_sensitivity` exists. Check that `/api/valuation/lbo`
  returns it and `Lbo.tsx` shows the IRR grid (entry multiple × exit multiple); add whatever is
  missing, and a sheet in `reports/lbo_workbook.py` with formulas. Job: PE / Big 4 deal advisory.
- [x] **1.6 52-week range and beta in the Overview.** Both are computed in services
  (`fifty_two_week_range`, raw vs Blume beta). Make sure the company Overview shows them with
  provenance tags and R² next to the beta. Job: equity research tear sheets.

## Phase 2: Data and audit (data/analytics roles)

- [x] **2.1 Import audit log.** New `ImportRun` table (source, dataset, started_at, finished_at,
  rows_added, rows_skipped, status, error) + Alembic migration. Every ingestion entry point
  records one row. Test with the existing DB fixtures (`needs_db`).
- [x] **2.2 Audit log on the Data page.** `GET /api/data/imports` (latest 50) and a table on
  `web/app/data/page.tsx`. Check: build passes, table renders with an empty state.
- [x] **2.3 Freshness flags.** Per dataset, show "last observation date" and flag as stale if
  older than its usual spacing × 2 (reuse `core/quality.frequency`). Show on the Data page.
- [x] **2.4 Currency check in the quality report.** Flag any symbol whose stored prices have
  more than one currency. Pure function in `core/quality.py` + test.

## Phase 3: Spending analyzer (personal finance; local only)

Core (`core/spending.py`) and CAMT.053 parsing (`ingestion/camt.py`) exist. No service, API or page.
Real exports never get committed; tests use small synthetic files labelled illustrative.

- [x] **3.1 Spending service.** Parse an uploaded CAMT.053 file in memory (no DB storage of
  transactions), categorise with the existing rules, return `monthly_summary` and `recurring`.
- [x] **3.2 API.** `POST /api/spending/analyze` (multipart upload, size limit, reject non-XML),
  amounts as strings, currency on every amount. Test with a synthetic CAMT file.
- [x] **3.3 Spending page.** New `web/app/spending/page.tsx` + top-bar link: upload, monthly
  table by category, recurring payments list, "budget vs actual" with budgets typed in the page
  (kept in `localStorage`, not sent anywhere). Text says it's rules, not financial advice.
- [x] **3.4 Category rules file.** Move the rules to an editable JSON in the repo with
  generic merchant patterns only (e.g. supermarket chains), no personal data.
- [ ] BLOCKED: needs a sample CSV export from the user **3.5 Dutch bank CSV imports (ING, Rabobank, ABN AMRO).** BLOCKED until the user provides
  a sample export (headers only is enough). Don't guess the column layouts.

## Phase 4: Company / Valuation, next level

- [x] **4.1 IFRS 16 consistency in comps.** For each peer, show whether EBITDA is pre- or
  post-IFRS 16 and give an EV/EBITDA with lease liabilities and lease costs treated consistently
  (both in or both out). Flag peers reporting under US GAAP (ASC 842 treats operating leases
  differently). Job: Big 4 valuation, every trading-comps exercise.
- [x] **4.2 Implied WACC / reverse DCF.** Solve for the WACC (or terminal growth) that makes
  DCF value = current price (bisection in `core`, no new dependency). Show it next to the DCF.
  Job: equity research ("what is the market pricing in?").
- [x] **4.3 Scenario Excel export.** `reports/scenarios_workbook.py` with base/bull/bear driver
  inputs on one sheet and live formulas computing value per share. Endpoint
  `/api/companies/{ticker}/scenarios.xlsx` and a download button.
- [x] **4.4 Football field to Excel/PNG.** Add the football field ranges to the valuation
  workbook as a sheet, and a "download PNG" on the chart (Plotly's built-in `toImage`).
- [x] **4.5 Peer-set presets for AEX names.** A small JSON of peer groups the user can pick from
  (tickers only, no data). Fetch uses the existing ESEF/EDGAR paths.
- [x] **4.6 Sum-of-the-parts (SOTP).** Segment EV via a multiple per segment, minus net debt
  bridge reused from `core/valuation.equity_bridge`. Inputs typed in (segment EBITDA is not in
  standard XBRL tags), each labelled ASSUMPTION. Job: Big 4 and corporate finance on conglomerates.

## Phase 5: Portfolio, next level

- [x] **5.1 Rolling risk.** Rolling 36-month volatility and rolling correlation between two
  assets, pure functions + chart on the Portfolio page. Job: risk teams at asset managers.
- [x] **5.2 Brinson-Fama attribution.** Allocation, selection and interaction effects per
  sector for one period, with a check that they sum to the active return. Job: performance
  analysts at asset managers, every monthly report.
- [x] **5.3 Efficient frontier chart.** `core/risk` has covariance and minimum-variance weights.
  Add frontier points for a target-return grid (long-only via the closed form where possible;
  if short positions appear, show them and say so) and plot it with the min-variance point.
  Keep the estimation-error caveat on the page.
- [x] **5.4 Stress scenarios.** Apply user-entered shocks (equity −x%, rates +y bp, EUR/USD z%)
  to a portfolio and to the pension funding ratio; every shock tagged ASSUMPTION. Job: pension
  fund risk, DNB-style stress thinking.
- [x] **5.5 Risk report export.** `reports/risk_workbook.py`: returns, vol, Sharpe, drawdown,
  VaR/ES with formulas where Excel can compute them. Download button on the Risk panel.

## Phase 6: Macro, next level

- [x] **6.1 Taylor rule variants.** Let the user choose inflation measure (headline vs core
  HICP) and r* (ASSUMPTION), show the band of rule rates vs the actual ECB deposit rate.
- [x] **6.2 Real rate chart for NL.** Nominal 10y Dutch yield minus expected inflation (state
  which proxy and label it), next to the euro area one already built.
- [x] **6.3 CPB forecast error table export.** Excel sheet with forecast, outcome, error,
  mean error, RMSE and Theil's U (already in core) as formulas.

## Phase 7: Reports and polish

- [x] **7.1 Print stylesheet for the tear sheet.** `@media print` so the tear sheet prints as one
  A4 page (browser print to PDF; no PDF library).
- [x] **7.2 Slide-ready chart style.** One shared Plotly layout (font, colours, source footnote)
  used by every chart, so a screenshot drops into a deck. Replace per-chart styling.
- [x] **7.3 README refresh.** List every page and endpoint in one table, how to run tests,
  what needs the database.
- [x] **7.4 Empty and error states.** Walk every page with the API stopped; every panel must
  show a readable message, not a blank or a crash. Fix those that don't.

## Needs the user (don't attempt overnight)

- Dutch bank CSV layouts (3.5): needs a sample export.
- Notes content in `web/content/notes/`: the student's own study notes; write none.
- Licence checks for any new data source before storing its data.
- `git push origin main`.

## Log

<!-- one line per finished or blocked task: date · task · commit · checks run · decisions -->
- 2026-12-11 · 0.1 · 299d548 · web lint, build, node tests · committed the user's blog deletion as-is
- 2026-12-11 · 0.2 · e67c0c7 · pytest 0 failed · root cause was get_session needing DATABASE_URL for every endpoint (also failed 4 pension/risk API tests); unbound session + 503 handler instead of skipping tests
- 2026-12-11 · 1.1 · (this commit) · pytest, web lint+build · explanation already in Guide §2.5; last row's flow ignored (account valued as if closed); also fixed -0.00% display of a zero rate in api._percent
- 2026-12-11 · 1.2 · none · checked · already built: stabilising_balance is in /api/macro/debt-dynamics and shown on the Macro page
- 2026-12-11 · 1.4 · none · checked · already built: twists shown in BondPricing and PensionFunding
- 2026-12-11 · 1.5 · none · checked · already built: IRR grid in Lbo.tsx and a Sensitivity sheet in lbo_workbook
- 2026-12-11 · 1.6 · (this commit) · pytest with local DB (519 passed), web lint+build · beta and R² were already shown; added the 52-week range to the snapshot and Overview; shared _real_closes with the football field. From here on pytest runs with .env loaded (tests roll back)
- 2026-12-11 · 1.3 · (this commit) · pytest with DB, web lint+build, chart checked in the browser (36 months, 7 inverted) · used the curve already stored (2024-01 to 2026-12); the 10y-2y slope uses the euro AAA curve, not the Bund, as in Guide §7.4
- 2026-12-11 · 2.1 · (this commit) · pytest with DB (524 passed) · new table import_runs, migration 2c0e9b0cdf06 applied to the local DB (additive only). _attempt moved to ingestion/audit.attempt (records ok and failed runs); EDGAR, ESEF, CBS, CPB and the price CSV call record_import after a successful load. shortcut: a failure that rolls back the whole transaction leaves no record (the raising loaders); rows = rows received, added only where the loader counts inserts
- 2026-12-11 · 2.2 · (this commit) · pytest with DB, web lint+build · /api/data/imports + table with empty state; fixed finished_at (Postgres now() is the transaction start, so it could precede started_at)
- 2026-12-11 · 2.3 · (this commit) · pytest with DB (529 passed), web lint+build, Data page checked in the browser · prices already had a 'behind' flag; added core/quality.overdue for rate and macro series: due = period end + 2 x median spacing + 7 days. Period-dated (spacing >= 28 days) series count from the period's end, after the first version falsely flagged October data on 11 Dec. ECB_DFR and finished SPF target years are not judged
- 2026-12-11 · 2.4 · none · checked · already built: price_quality_report lists currencies per series and counts mixed currencies as an issue; shown on the Data page
- 2026-12-11 · 3.1 · (this commit) · pytest · services/spending.analyze_statement parses in memory, nothing stored; 5 MB limit; budget vs actual added to core/spending (remaining = budget - actual) because the page must not calculate; Guide Part 10 §10.1 already explains the analyzer
- 2026-12-11 · 3.4 · (same commit as 3.1) · test that rules load · services/data/spending_rules.json: 42 generic Dutch merchant patterns, none shorter than 3 letters; 'essent' tightened to 'essent retail' so it can't match 'essential'. The CLI still takes a CSV of rules
- 2026-12-11 · 3.2 · (this commit) · pytest · POST /api/spending/analyze takes JSON {statement: XML text, budgets}: no file-upload dependency, size limit via Field(max_length) and the service's 5 MB check, non-XML rejected with 422
- 2026-12-11 · 3.3 · (this commit) · pytest, web lint+build, browser test with a synthetic 3-month statement (savings rate 52%, groceries 150 vs budget 100 -> -50, 3 recurring) · plain 'page' layout with top-bar and home links (no cover photo yet); budgets in localStorage and sent only to the local API; added Housing rules 'huur' and 'hypotheek'
- 2026-12-11 · 3.5 · none · BLOCKED · needs a sample export (headers only) per bank; CAMT.053 covers all Dutch banks meanwhile. Also logged: commit 910315a went in with one failing test (pipe hid the exit code), fixed in 18f7a8b; runs now use pipefail
- 2026-12-11 · 4.1 · (this commit) · pytest with DB (543), web lint+build, Guide §6.3b written first · fourth multiple EV/EBITDA on the IFRS 16 basis: US GAAP rows add OperatingLeaseLiability to EV and OperatingLeaseCost (new EDGAR concept; stored US companies need one re-fetch) to EBITDA; IFRS rows unchanged; target claims get the leases too for the implied value. Each row carries its lease basis. Not added to the comps Excel export (3 multiples there)
- 2026-12-11 · 4.2 · none · checked · already built: implied revenue growth and implied WACC (core/valuation.implied, bisection) are shown on the DCF tab; Guide §5.6
- 2026-12-11 · 4.3 · (this commit) · pytest (547) incl. a tiny formula evaluator that computes the sheet; real MSFT and KO workbooks tie to the app to 4 decimals · one 'Scenarios' sheet: shared inputs + growth/margin per case in blue, forecast and DCF per case as formulas, Check row per case; POST (not GET) because it takes the same DCF form body as /scenarios; 409 when the base DCF needs input (e.g. PEP capex)
- 2026-12-11 · 4.4 · (this commit) · pytest, web lint+build, real KO workbook from the local API, PNG technique checked in the browser (bar keeps the page colour) · own football-field.xlsx (table + native stacked-bar chart, bar length as formula) instead of a sheet in the DCF workbook, whose request carries no peer set; the chart is hand-drawn SVG, not Plotly, so PNG = SVG -> canvas at 2x on white, no new dependency
- 2026-12-11 · 4.5 · (this commit) · pytest, web lint+build, browser: picking 'Information services' fills the peers and shows the ESEF load command for REN.AS · 8 sets by business model (banks/insurers left out), Dutch members carry their LEI from the filings.xbrl.org entity search (identifiers, not data) because ESEF loads by LEI from the CLI; US members fetch via EDGAR as before; GET /api/peer-sets marks which are stored
- 2026-12-11 · 4.6 · (this commit) · pytest (557), web lint+build, browser on KO with illustrative segments (bridge hand-added to 122,963) · Guide §6.6 first; core.sotp reuses equity_bridge (its DCF reconcile check now optional, None for SOTP); negative segment EBITDA allowed for central costs, multiple must be > 0; segments typed in millions, ASSUMPTION; up to 4 rows on the DCF tab, shown even when the DCF needs input; _jsonable now treats tuples like lists
- 2026-12-11 · 5.1 · (this commit) · pytest, web lint+build, browser KO/PEP (latest corr 0.598) and KO/WKL.AS in EUR via the API · Guide §8.4b first; month-end closes taken from the stored weekly adjusted closes (no new fetch); windows need 36 consecutive months; the current month is left out; close loading + EUR/USD conversion lifted out of minimum_variance into a shared helper
- 2026-12-11 · 5.2 · (this commit) · pytest, web lint+build, browser reproduces the Guide example (0.40 + 0.00 + 0.40 = 0.80%) · Guide §8.9b first; Brinson-Hood-Beebower formulas (Fachler variant explained, same totals); typed sector rows like Rebalance; weights must sum to 100% within 0.01 point; reconcile check shown; one period only (no multi-period linking)
- 2026-12-11 · 5.3 · (this commit) · pytest, web lint+build, browser KO/PEP/MSFT (min variance 9.79% at 14.42%, top points short PEP) · Guide §8.5b first; Merton closed form with short sales (a long-only frontier needs a QP solver, i.e. a new dependency, so not built); 12 points from the min-variance return to the highest asset mean; short points drawn hollow and named; window/returns block shared with minimum_variance
- 2026-12-11 · 5.4 · (this commit) · pytest, web lint+build, browser reproduces the Guide example (100% -> 81.94%) · Guide §8.8b first (no DNB rule quoted: Wtp transition, check current rules); fund = equities with an unhedged USD share + bonds by duration, liabilities = the existing pension PV repriced on the shifted flat rate; combined shock plus each shock alone; shock fields prefilled -30% / -100 bp / +10% as editable starting assumptions
- 2026-12-11 · 5.5 · (this commit) · pytest; a real KO workbook from the local API, each formula recomputed in Python from its Prices sheet (all 7 match; no LibreOffice here to recalculate the file itself) · Prices sheet (closes in blue, return/peak/drawdown formulas) + Risk sheet (rf and confidence as inputs, every figure a formula with FinanceLab's value and a Check); k uses ROUND before CEILING so 260 x 5% stays 13 in float; risk window logic shared with risk_metrics; input checks shared by /risk and /risk.xlsx
- 2026-12-11 · 6.1 · (this commit) · pytest (571), web lint+build, browser (core Nov 2026 2.40% -> band 2.60%-3.60% vs deposit rate 2.50%) · Guide §7.6 variants first; core HICP = Eurostat prc_hicp_minr TOT_X_NRG_FOOD (same dataset and CC BY 4.0 licence as headline; loaded into the local DB, EA21 + NL from 2015); r* range gives a shaded band (blank high end = no band); 'actual - rule' still measured against the low r*
- 2026-12-11 · 6.2 · (this commit) · pytest (572), web lint+build, browser (Nov 2026: NL 3.39% nominal -> 1.35% real, euro area 3.96% -> 1.90%) · Guide §7.6c first; nominal = ECB IRS long-term convergence yield (NL and U2, same definition, monthly since 2015; ECB reuse terms already recorded in providers/ecb.py); proxy = SPF longer-term euro area HICP expectation, latest round before each month, labelled on the page; history starts at the first stored SPF round (2024-01); ECB _period now reads YYYY-MM
- 2026-12-11 · 6.3 · (this commit) · pytest (573), web lint+build, real workbook from the local API recomputed in Python (6 sheets, all figures match), browser link returns the xlsx · concept already in Guide §7.8, no new text; one sheet per variable x horizon; forecast/outcome/naive in blue, missing values blank (not 0); errors, MAE, RMSE via SUMSQ/COUNT and Theil's U as formulas, no array formulas; plain download link shown only after the data loaded
- 2026-12-11 · 7.1 · none · checked · already built in 02f484f (@page A4, @media print hides buttons and top bar, break-inside: avoid); measured with the print rules applied at 210 mm width: KO and MSFT tear sheets are 205 mm tall, inside A4's 297 mm
- 2026-12-11 · 7.2 · (this commit) · web lint+build, npm test, browser (macro page: 9 charts render, no errors) · adapted: the web app has no Plotly (every chart is hand-drawn SVG), so the shared style is web/lib/chart.ts (AXIS and LABEL text styles, colours stay currentColor so charts follow light/dark and print black on white), applied to all 31 repeated style sets in 4 files; dense 10 px labels left as they are; the source footnote stays as the tool-meta line under each chart rather than inside the SVG
- 2026-12-11 · 7.3 · (this commit) · every loader's usage checked against its code; endpoint table generated from app.py with ast (51 endpoints, 12 docstring-less ones described by hand) · README: pages table, endpoint table with 'needs DB', tests with and without the DB, loaders table; factors has no CLI (services load it on demand), noted instead of listed
- 2026-12-11 · 7.4 · (this commit) · web lint+build, npm test (3), browser with every /api call answering a bare 500 (what a stopped API looks like behind the Next proxy; the running API was left alone): macro 10 panels and portfolio 12 panels all show a message, no crash or console error; returns, spending, manual DCF, data and tear sheet checked in code (every fetch has a catch that sets the message) · fixed: 9 Excel/fetch handlers said 'The API answered 500', now web/lib/api.ts apiFailure says the API failed or isn't running; /data's import log and inventory stay hidden on failure while the quality panel shows the message
- 2026-12-11 · extra 1 · 85489d8 · pytest, browser · market breakeven inflation from the Bundesbank inflation-linked Bund 2033 vs the Bund zero curve (licence checked: Bundesbank terms allow reuse with source); ECB has no free inflation-swap data, so the swap idea became a linker breakeven; real-yield panel defaults to market, survey still selectable
- 2026-12-11 · extra 2 · 5e9cfdb · pytest (581), lint+build, browser tear sheet WKL.AS · IAS 33 share count = profit to owners / diluted EPS, only from EPS in the reporting currency (WKL's FY2025 EPS is tagged in AED: refused, reason shown); comps and tear sheet take a typed share count (ASSUMPTION); IFRS 16 leases already in debt; RELX left out (GBP accounts, EUR price: FX conversion is its own feature)
- 2026-12-11 · extra 3 · 3ba8bfe · pytest (582), lint+build, browser print height 287 mm · /macro/memo: three messages written by the API from the Macro figures, two-column figure table, assumptions (Taylor r* 0.5%, gap 0 labelled illustrative) and deduplicated sources; missing figures stated, never filled
- 2026-12-11 · extra 4 · (this commit) · pytest, lint+build, browser (button posts last attribution and stress inputs, 200 + xlsx) · POST /api/portfolio/report.xlsx: Summary first, Risk, Prices, Attribution, Stress, all formulas with FinanceLab Check cells; formulas evaluated in the test against hand figures and core; no currency refusal between risk and stress since every summary figure is a ratio and each sheet states its currency; attribution/stress inputs come from the forms via sessionStorage (no stored holdings yet)
- 2026-12-11 · extra 5 · (this commit) · pytest (590) incl. hand cases 10 EUR -> 8.50 GBP at 0.85 and 11 USD -> 8.50 GBP; real RELX: 39.02 EUR x 0.83505 = 32.583651 GBP on 2026-12-11, comps EV/EBIT 19.8x, P/E 29.1x · Guide §6.3c first; a close in another currency is converted at the same day's ECB reference rate (CALCULATED, rate and date in the source), never an older one; ECB loader now stores EURGBP_DAILY next to EURUSD_DAILY; market loader stores a close in its own currency when both currencies have an ECB rate (USD, GBP, EUR), still refuses others (CHF, SEK); the 52-week range converts day by day. Beta for GBP reporters still missing (no index set for GBP; the AEX in EUR would need the stock in EUR, a separate step)
- 2026-12-12 · extra 6 · (this commit) · pytest (593); real RELX: beta 0.64 vs ^AEX, R² 0.17, 260 weeks · the beta index now follows the listing currency (currency of the stored weekly prices), not the reporting currency; the loader picks it from the stock's own weekly series and refuses a listing without one (e.g. London's GBp pence); beta source names the index. Guide WACC paragraph updated (also removed the outdated 'dollar listing refused' line). Still open: no GBP risk-free rate stored (DCF asks for one); a GBP company's loader still fetches the US Treasury rate, harmless but unused
- 2026-12-12 · extra 7 · (this commit) · pytest (598); real RELX: gilt 5.092% on 2026-12-09, beta 0.641, ERP 4.62% -> cost of equity 8.05% (checked by hand) · licence checked first: BoE Database under OGL v3.0, storage allowed (bankofengland.co.uk/legal, /statistics/yield-curves); selected FX series excluded, not used. Series IUDMNPY = 10y nominal par yield, VRP model (title read from the BoE page). Stored as published like the Treasury par yield (semi-annual, ~6 bp below annual; Guide states it). The market loader fetches it for GBP companies instead of the Treasury rate. RELX DCF now needs only D&A % (not tagged in its ESEF)
