# Quickstart

Open the web UI after the stack is healthy. Docker Compose serves the UI on `http://localhost:8080` by default (`WEB_PORT`). Local Windows development typically uses `http://127.0.0.1:5174` via `scripts\start.ps1`.

## 1. Dependencies

1. **Docker Engine** (or Docker Desktop) for PostgreSQL and Redis, or the release Compose stack.
2. **Optional BGE-M3 embedding service** on a reachable OpenAI-compatible `/v1/embeddings` endpoint. It is **not** required for first launch. Keyword search works without it.

Do not store model weights in this repository. Point InsightHub at an operator-managed embedding server using `GENERIC_EMBEDDING_BASE_URL` and related settings in `.env`. See [MODELS.en.md](MODELS.en.md).

## 2. Cloud API keys (optional)

Chat analysis, Ask, and study notes need a configured Chat Provider, deployment, and workflow route in **Settings → AI models**. Credentials belong in the encrypted Vault, not in Git.

ZAI example endpoint (no key in this document):

```text
ZAI_BASE_URL=https://open.bigmodel.cn/api/paas/v4
```

Stored database routes remain authoritative until you change them in Settings. Cloud failures do not fail over to a local model.

## 3. Start InsightHub

**Release Compose** (from the repository root):

```powershell
copy .env.docker.example .env
docker compose -f compose.release.yaml up -d --build
```

**Windows local development:**

```powershell
# Create .venv, install backend/requirements-release.lock, npm ci in frontend
# Copy .env.local.example to .env and set POSTGRES_PASSWORD / DATABASE_URL
.\scripts\start.ps1
```

Python must be 3.11. Override the interpreter with `INSIGHTHUB_PYTHON` if you do not use `.venv`.

## 4. Health checks

```powershell
python -c "import httpx; print(httpx.get('http://127.0.0.1:8090/health').text); print(httpx.get('http://127.0.0.1:8090/ready').text)"
```

Use the API port from your install guide if it differs.

## 5. Limits

- Collection and local storage work without model keys.
- Public X/Twitter statuses use FxEmbed v2; other public URLs use Crawl4AI 0.9.5 in the worker (`python -m playwright install chromium` for local installs).
- Bounded linked collection is not a guarantee that X → GitHub → analysis succeeds end to end.
- MiniMax covers are optional and may incur provider charges.
