# Family Tasks API

FastAPI backend for the Family Tasks PWA.

## Run locally

```sh
python -m venv .venv
.venv/Scripts/python -m pip install -e '.[dev]'
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m uvicorn app.main:app --reload --port 8000
```

Set `DATABASE_URL=sqlite:///./family_tasks.db` for local SQLite development. The test suite creates an isolated SQLite database.

## Checks and seed data

```sh
pytest
ruff check app
python seed.py
```

The seed creates one demo family with four users and twelve tasks. Alembic migrations live in `alembic/versions`.
