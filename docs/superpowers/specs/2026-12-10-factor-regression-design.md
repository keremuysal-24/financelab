# Factor regression (Portfolio roadmap step 4)

## Why
Show how much of a stock's return comes from known risks (market, size, value) and how much is
left over (alpha). Asset managers and pension funds (APG, PGGM) use this to judge whether a manager
shows skill or just takes more risk. The student should be able to explain every number.

## Goals
- Enter a ticker on the Portfolio page, get alpha, three betas, their t-stats, R² and months used.
- Works for USD stocks (US factors) and EUR stocks (European factors).
- Every calculation has a hand-checkable test.

## Non-goals
Five-factor or momentum models, Excel export, charts, rolling betas, regressing a whole portfolio,
other currencies than USD and EUR.

## Anti-goals
Silent currency mixing; showing alpha without its t-stat; filling a missing month with 0.

## Approaches
- **A. US and Europe (chosen):** works for AAPL and ASML; needs EUR→USD conversion.
- **B. US only first:** less code and less to go wrong, but no Dutch stocks.

## Model
`R − Rf = α + β·MKT + s·SMB + h·HML + ε`, ordinary least squares on monthly data.

- `b = (X'X)⁻¹X'y`, where X has a column of ones plus the three factors.
- `s² = SSR / (n − k)`, with k = 4 estimated numbers; `se_j = √(s²·[(X'X)⁻¹]_jj)`; `t_j = b_j / se_j`.
- `R² = 1 − SSR / SST`.
- EUR stock: `R_usd = (1 + R_eur) × X_end / X_start − 1`, X = US dollars per euro.
  Example: +10% in EUR while the euro goes 1.00 → 1.10 dollars is 1.1 × 1.1 − 1 = +21% in USD.

Hand-checkable regression (one factor, illustrative): x = (−1, −1, 1, 1), y = (0, −2, 2, 4)
gives α = 1, β = 2, R² = 0.8, t(α) = √2 ≈ 1.414, t(β) = √8 ≈ 2.828.

## Data
| Input | Source | Stored as |
|---|---|---|
| Monthly factors and Rf, US and Europe | Ken French data library CSV zips | `rates` table, `SOURCED`, percent ÷ 100 |
| Monthly adjusted closes | Yahoo (unofficial, personal use) | `prices` table, its own source label |
| USD per EUR, last rate of each month | ECB, `EXR/D.USD.EUR.SP00.A` | `rates` table, `SOURCED` |

- US: `ftp/F-F_Research_Data_Factors_CSV.zip`. Europe: `ftp/Europe_3_Factors_CSV.zip`
  (path not yet confirmed; check on first download). Both under
  `https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/`.
- European factors are in USD and use the US T-bill as Rf.
- Copyright Fama and French, no redistribution terms found: local database only, never commit.
  Test fixtures are made-up numbers, labelled illustrative.
- The files' missing-value codes (−99.99, −999) become missing, not numbers.
  The annual table at the bottom of each file is skipped.

## How it fits the layers
- `providers/french.py`: download and unzip.
- `ingestion/factors.py`: parse, validate, load factors, monthly prices and FX.
- `core/factors.py`: currency conversion and the regression. Pure, `Decimal`, no new library.
- `services/factors.py`: pick the region from the price currency (USD → US, EUR → Europe),
  line up months, call core.
- `api`: `POST /api/portfolio/factors` (it fetches, so not GET).
- `web`: one panel on the Portfolio page, with the data's end month and sources shown.
- Finance Guide doc: a short section explaining the concept.

## Behaviour
- Window: last 5 years of months that have a price, factors and (for EUR) FX. Fewer than 36: missing, with a reason.
- A currency other than USD or EUR: refused with a reason.
- A download fails: use what is already stored and say so; nothing stored: missing, with a reason.

## Limits to show on the page
Alpha from five years is very noisy (|t| below about 2 could be luck); betas drift; a US-listed
foreign company gets US factors, which fit it poorly.
