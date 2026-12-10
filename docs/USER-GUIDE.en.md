# 📖 InsightHub user guide

For a first-time operator of InsightHub v1.1.0. The product UI is Simplified Chinese; screenshots below use that UI. Commands match `compose.release.yaml`.

See also: [🐳 install](INSTALL.en.md) · [⚙️ models](MODELS.en.md) · [❓ troubleshooting](TROUBLESHOOTING.en.md) · [🏗️ architecture](ARCHITECTURE.en.md) · [简体中文](USER-GUIDE.zh-CN.md)

---

## 🐳 1. Install and start

### Requirements

- Docker Engine and Compose v2.
- 4 GB RAM recommended; more for large PDFs or images.
- Host port `8080` by default (`WEB_PORT`). PostgreSQL and Redis bind high ports on `127.0.0.1` only.

### Configure

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.docker.example .env }
```

Set a long random `POSTGRES_PASSWORD` (hex is safest in Compose URLs). Optionally set `INSIGHTHUB_CREDENTIALS_MASTER_KEY`; if empty, the app creates one under persistent data. Back up `app_data` or encrypted provider secrets become unreadable.

### Start

```powershell
docker compose -f compose.release.yaml up -d --build
docker compose -f compose.release.yaml ps
```

The backend entrypoint runs `scripts/bootstrap_release_db.py` (provider rows if needed, Alembic to `head`) then the API. **Do not** run `alembic upgrade head` against an operator database. The worker waits for API readiness. Startup auto-covers are off.

Open `http://localhost:8080`. `/health` is liveness; `/ready` includes database, Redis, and schema.

### Stop, restart, logs

```powershell
docker compose -f compose.release.yaml logs --tail 200 backend worker
docker compose -f compose.release.yaml restart
docker compose -f compose.release.yaml down
```

`down` keeps `postgres_data`, `redis_data`, and `app_data`.

> [!CAUTION]
> `--volumes` deletes local data and is not recoverable. Do not use it on an operator stack.

### Startup issues

| Symptom | What to do |
|---|---|
| Port `8080` busy | Change `WEB_PORT` in `.env` |
| Backend unhealthy | `logs backend`; Postgres health; password URL encoding |
| `/ready` schema false | Wait for bootstrap; do not migrate an operator DB by hand |
| First start is slow | Cold image and dependency downloads are expected |

Windows without Docker: [INSTALL-LOCAL.en.md](INSTALL-LOCAL.en.md).

---

## ⚙️ 2. First-time model setup

1. Open **Settings → AI models**.
2. Add Chat provider credentials through the encrypted Vault (never commit them).
3. Create deployments and bind workflows:
   - `ANALYSIS` — source analysis
   - `ASK_PLANNER` / `ASK_ANSWER` — Ask
   - `BRIEF` — study notes
4. Optional embeddings: OpenAI-compatible service in `.env`, **1024**-dimension vectors. Keyword search works without this.
5. Optional image provider (release registers MiniMax `image-01`); review cost before enabling covers.
6. Treat Compose `ps` and `/ready` as health source of truth.

> [!TIP]
> Collection, extraction, library browsing, and keyword search work with no model. Analysis, Ask, and notes need Chat routes. Embeddings and covers are optional. **Configured ≠ verified online.**

![Settings](assets/screenshots/settings.webp)

---

## 📖 3. Daily use

Order is a guide, not a pipeline. Dependencies are listed per section.

### 📥 Step 1 — Collect

**Entry:** Collection. Choose **URL**, **Text**, or **File**, submit, then watch **Recently collected**. Uploads include PDF, DOCX, text/Markdown, and common images.

![Collection](assets/screenshots/collection.webp)

Public X/Twitter statuses use **FxEmbed v2**. Other public pages (including GitHub) use **Crawl4AI 0.9.5** with SSRF filtering. Login walls, paywalls, and anti-bot controls can fail. A URL is not the body.

After a successful URL extract, a **bounded** linked-collection job may record relations and snapshots and optionally run unified analysis. There is no dedicated page. Edges ≠ extract ≠ analysis.

### Step 2 — Extraction status

Use recent items or library cards. Retry or fall back to text/file on failure. Later steps use the stored snapshot.

### 📚 Step 3 — Library

**Entry:** Knowledge library. Cards show title, origin, time, status, and optional cover. Filter, sort, open details.

![Library](assets/screenshots/library.webp)

### 🧠 Step 4 — Details and on-demand analysis

**Needs:** successful extraction to read the body; `ANALYSIS` to run AI analysis.

Details: raw source, extraction, chunks, optional summary / resources / takeaways / Claim / Evidence, re-analyze, copy Markdown, export PDF. **Partial completion** separates retained content from failed provenance checks.

> [!WARNING]
> Citation checks are not fact-checking and do not guarantee correctness.

![Source details](assets/screenshots/knowledge-detail.webp)

### 🔍 Step 5 — Search

**Needs:** extracted sources. Chat is **not** required. Vector mode needs embeddings and an index.

![Search](assets/screenshots/search.webp)

### 💬 Step 6 — Ask

**Needs:** retrievable sources plus Ask routes. Answers cite the **retrieved** set.

> [!IMPORTANT]
> Coverage notices mean that set is smaller than the selected scope or the whole library. Unretrieved sources are not “already known.”

![Ask](assets/screenshots/ask.webp)

### 📝 Step 7 — Study notes

**Needs:** eligible **completed analyses** and `BRIEF`. Preview candidates, generate, read history, regenerate, copy, export Markdown / PDF / DOCX. Wait for queued jobs to finish.

![Notes](assets/screenshots/notes.webp)

---

## 🛠️ 4. Operations

| Issue | Notes |
|---|---|
| Model unavailable | Credentials, deployments, routes, vendor quota, worker logs |
| Extraction failed | FxEmbed vs Crawl4AI vs file extractors; status codes such as `CRAWL4AI_UNAVAILABLE` |
| Web fetch failed | Site policy, SSRF deny, network; use text or file |
| Partial analysis | Read provenance details; do not treat failed items as conclusions |
| Vector index incomplete | Reachable 1024-d embeddings; rebuild; re-index after model changes |
| Worker down | `ps` and worker logs; extract/analysis/notes queue will fail |
| Thin Ask coverage | Narrow scope; confirm the source is in the library; wait for index |
| Backup | PostgreSQL + `app_data` (Vault key material) together; Redis if you need the queue |
| Restore | Rehearse on an isolated stack; check `/ready` and secret decrypt |
| Upgrade | [INSTALL.en.md](INSTALL.en.md); backup first |

Cloud providers receive workflow inputs under their terms. Never paste keys into screenshots or issues.
