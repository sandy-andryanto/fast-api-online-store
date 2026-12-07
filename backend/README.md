# Online Store Backend (FastAPI + SQLAlchemy + MySQL)

Managed with [uv](https://docs.astral.sh/uv/).

## Setup

```bash
cp .env.example .env          # then fill in DB_* and JWT_SECRET_KEY (openssl rand -hex 32)
uv sync                       # creates .venv and uv.lock (commit uv.lock)
```

## Run

```bash
uv run fastapi dev main.py            # development, auto-reload  -> http://127.0.0.1:8000/docs
uv run uvicorn main:app --reload      # alternative
uv run fastapi run main.py            # production style
uv sync --no-dev                      # production install (skips faker/ruff/pytest)
```

Tables are created on startup. With `APP_ENV=development` demo data is seeded
(all seeded users have the password `Qwerty123!`).

## Tooling

```bash
uv run ruff check .
uv run ruff format .
```

## Notes

- `pymysql` is the DB driver; no system MySQL client libraries are needed any more
  (the old `mysqlclient` requirement is gone).
- In `APP_ENV=development` the register / forgot-password endpoints also return the
  confirmation / reset token (there is no mail service yet). In any other environment
  they do not - wire up e-mail sending before going to production.
- See `FIXES.md` for the list of bugs fixed during the migration.
