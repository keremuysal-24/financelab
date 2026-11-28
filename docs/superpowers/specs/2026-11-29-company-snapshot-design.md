# Company snapshot: one-page quick screen — design

Date: 2026-11-29 · Status: draft for approval

## Intent

A visitor types a US ticker and gets one short page that reads top to bottom like a story:
how the stock has done, what the business looks like, how much debt it carries, what its
capital costs, and what a DCF says it is worth next to today's price. It is a **quick screen**,
not a study tool: lead with the numbers and a one-line reading of each; explanations sit behind
links to the existing Returns and Valuation explainers.

It ties together sections that today are separate tools (`/returns`, `/valuation/company`).

## Goals

- One input (ticker), one page, no required typing before a value per share appears.
- Every figure shows its provenance tag (S/C/E/A) and source, as the company valuation page does.
- The two inputs that blocked an instant DCF are filled without inventing data:
  - **ERP** comes from Damodaran's published monthly implied ERP (SOURCED, dated).
  - **Terminal growth** is a single FinanceLab house assumption, **g = 2.5%** (ASSUMPTION),
    shown as "FinanceLab assumption" and editable by the visitor.

## Non-goals

- Macro and Portfolio sections (still placeholders; separate projects).
- Peer comparison, multiples, screening many tickers at once.
- Banks, IFRS filers and non-USD companies (already refused by `fetch_company`; stays that way).
- Storing Damodaran's spreadsheet in the repo.

## Anti-goals (would be a failure even if it runs)

- A value per share shown without the ERP date/source and the g assumption beside it.
- Any default that silently replaces missing data (missing stays `None` + reason).
- Calculations in the Next.js page.

## Sections of the page (in order)

1. **Header** — name, ticker, as-of date, latest close (SOURCED), and the 10-K fiscal year used.
2. **Performance** — 1-year total return and 5-year CAGR from adjusted weekly closes (dividends
   included); regression beta vs the S&P 500 with R². Uses existing `core.returns.simple_return`,
   `core.returns.cagr`, `core.beta.regression_beta`. If the price history is shorter than the
   window, that measure is `None` with a reason.
3. **Business** — latest-year revenue, 3-year revenue growth, EBIT margin, FCFF for the last
   years (from `history` / `historical_drivers`, already computed by `value_company`).
4. **Balance sheet** — net debt and net debt / EBITDA, where EBITDA = EBIT + D&A of the
   latest fiscal year. New pure function in `core.company`; `None` with reason if EBITDA ≤ 0
   or a part is missing.
5. **Cost of capital** — risk-free (10y Treasury, SOURCED), ERP (Damodaran, SOURCED),
   beta used, cost of equity, WACC.
6. **Value** — DCF value per share vs price (upside/downside %), terminal share of EV,
   and the low–high range from the existing sensitivity grid. The ERP and g used are printed
   right beside it, with an inline field to change g (and ERP) and re-run.

## How it is built (decided)

- **ERP provider** (`providers/damodaran.py`): download
  `https://pages.stern.nyu.edu/~adamodar/pc/implprem/ERPbymonth.xlsx`, read with **openpyxl**
  (new dependency; chosen over scraping his home page text, which breaks on layout changes).
  Use the headline variant he quotes himself: trailing 12-month, with adjusted payout (listed first on his home page;
  4.41% on 1 Nov 2026). The xlsx column holding it must be confirmed when the parser is written.
- **Ingestion**: store each month as a row in the existing `rates` table, series
  `ERP_DAMODARAN`, provenance SOURCED, `source` = the file URL. No migration needed. Runs as part
  of `ingest_market`, so a company fetch also refreshes the ERP.
- **Service**: `value_company` gets an `_erp(session, today, override)` helper mirroring
  `_risk_free` (latest row on or before `today`; user override wins). Terminal growth falls
  back to a constant `HOUSE_TERMINAL_GROWTH = Decimal("0.025")` in the services layer, tagged
  ASSUMPTION with source "FinanceLab house assumption". The existing `/valuation/company` page
  benefits too (fields become pre-filled instead of required).
- **New service** `services/company_snapshot.py`: calls `value_company`, adds the returns
  and net-debt/EBITDA measures, returns one dataclass. No formulas in the service.
- **API**: `POST /api/companies/{ticker}/snapshot` taking the same optional overrides body;
  numbers as strings via the existing `_jsonable`.
- **Web**: `web/app/company/page.tsx` (ticker box) showing the snapshot; it calls the existing
  fetch endpoint first, then the snapshot endpoint. Added to `SECTIONS` as "Company".
- **Attribution**: the ERP line shows "Source: A. Damodaran, NYU Stern, implied ERP on <date>".
  His site states no licence and asks only for acknowledgement; we store values, not the file.

## Calls made after review (marked as Claude's call; correct any)

- **Price history length.** `providers/yahoo.weekly_adjusted` fetches `period="5y"`, so no close
  exists on/before the date 5 years back. Fetch **6 years**, and limit `regression_beta` to the
  **last 5 years** of weekly closes, so beta (and the existing valuation page) keeps today's window.
  Return start dates snap to the weekly close on or before the target date, shown on the page.
- **Business and Balance sheet show the unmodified 10-K figures**, never the visitor's overrides
  (overrides only change section 6). The snapshot reads these from `history`, not from
  `value_company`'s merged `drivers`.
- **"3-year revenue growth"** = true 3-period CAGR, FY−3 → FY0 (needs 4 fiscal years; else `None`
  with reason). **EBIT margin** = latest fiscal year. Labels say exactly this.
- **Value range** = min–max of the valid cells in the **inner 3×3** of the sensitivity grid
  (WACC ±1pp, g ±0.5pp). Missing cells (g ≥ WACC) are left out and their count shown. The full
  5×5 grid stays on `/valuation/company`.

## Approaches considered

- **A. Measures only, no DCF verdict.** Most honest, but the screen stops before the answer
  people want. Rejected for a quick screen.
- **B. ERP from a published source (chosen).** SOURCED, dated ERP; only g is an assumption.
- **C. House assumptions for both ERP and g.** Simplest, but ERP would be a judgment figure
  where a published one exists.

Terminal growth: considered tying g to the 10y Treasury yield (~4.9% forever, aggressive and
jumpy); chosen a single steady house assumption instead.

## Build order (small steps, each tested)

1. Core: net debt / EBITDA + hand-checkable pytest example.
2. Provider + ingestion for the ERP (test the parser on a tiny hand-made xlsx, not his file).
3. `_erp` and house g in `value_company`; update existing tests.
4. Snapshot service and API endpoint + tests (1y/5y returns with a hand-checkable example).
5. Web page and SECTIONS entry.

## Left to the builder

- Exact layout and wording of the one-line readings, as long as they don't give advice.
- How the page shows progress while the SEC fetch runs.
- Whether 1-year / 5-year return dates snap to the nearest weekly close on or before the date
  (expected) and how that date is shown.
