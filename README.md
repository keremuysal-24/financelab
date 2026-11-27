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

```bash
.venv/bin/pytest   # DB tests skip unless DATABASE_URL is loaded
```

The website is two processes: the Python API and the Next.js frontend (which proxies `/api` to it).

```bash
.venv/bin/uvicorn financelab.api.app:app --port 8010 --reload
```

```bash
npm --prefix web install   # first time only
npm --prefix web run dev -- --port 3001
```

Open http://localhost:3001. Set `FINANCELAB_API_URL` if the API runs elsewhere.

## Import prices from a CSV

Columns: `symbol,date,close,currency` (date as `YYYY-MM-DD`, close with at most 6 decimals).
Only import data you are allowed to use; don't commit licensed price files.

```bash
.venv/bin/python -m financelab.ingestion.prices path/to/prices.csv
```

All-or-nothing: if any row is invalid, nothing is loaded and each bad line is listed.
Re-importing the same file skips rows already present.
