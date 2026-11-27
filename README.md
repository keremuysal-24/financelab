# FinanceLab

Financial research terminal (macro, equity valuation, portfolio). See `CLAUDE.md` for rules and architecture.

## Setup

```bash
python3.14 -m venv .venv
.venv/bin/pip install -e ".[dev]"
cp .env.example .env   # then change the password
docker compose up -d   # PostgreSQL 16
```

## Run

```bash
.venv/bin/pytest
.venv/bin/streamlit run src/financelab/ui/app.py
```
