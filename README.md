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
.venv/bin/streamlit run src/financelab/ui/app.py
```
