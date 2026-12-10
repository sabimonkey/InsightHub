# Development

## Prerequisites

- CPython 3.11.16 x64 (the release dependency lock was validated with this runtime).
- Node.js 22 and npm.
- PostgreSQL 17 with pgvector and Redis 7 from development Compose, release Compose, or another isolated instance.

## Environment

Copy `.env.local.example` to `.env` if needed. Set a strong `POSTGRES_PASSWORD` and matching `DATABASE_URL`. Keep `.env` untracked.

Install pinned dependencies from the repository root:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\backend\requirements-release.lock
.\.venv\Scripts\python.exe -m playwright install chromium
Push-Location frontend
npm ci
Pop-Location
```

`scripts\start.ps1` starts the local stack; `scripts\stop.ps1` stops project-managed processes. Default UI: `http://127.0.0.1:5174`. Override Python with `INSIGHTHUB_PYTHON` if you do not use `.venv`.

## Tests

Backend pytest **requires** `TEST_DATABASE_URL` pointing at an isolated database whose name ends with `_test`. It will not use the operator `DATABASE_URL` from `.env`.

```powershell
docker compose -p insighthub_pytest -f compose.test.yaml up -d --wait
$env:TEST_DATABASE_URL = "postgresql+psycopg://insighthub_test:pytest-only-not-a-secret@127.0.0.1:25432/insighthub_test"
$env:TEST_REDIS_URL = "redis://127.0.0.1:26379/0"
$env:INSIGHTHUB_REQUIRE_TEST_DATABASE = "1"
Set-Location backend
python -m pytest -q
```

Do not attach user Docker volumes to `compose.test.yaml`. Tests never fall back to `.env` `DATABASE_URL` or operator Redis on port 6380.

## Optional embeddings

BGE-M3 is optional. Set `BGE_M3_PYTHON` and `BGE_M3_SERVER_SCRIPT` only if you run a local embedding process. Keyword search works without it.
