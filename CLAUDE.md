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

## Never commit

- `.env` files or any secrets (API keys, passwords, tokens, `.streamlit/secrets.toml`)
- Licensed or proprietary data that can't be redistributed
