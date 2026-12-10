# Architecture (English)

InsightHub is a self-hosted FastAPI + React application backed by PostgreSQL (pgvector), Redis/RQ, and a local `app_data` filesystem. Optional chat, embedding, and image providers are configured at runtime; they are not bundled.

## System overview

Five Compose services (Nginx frontend, FastAPI, RQ Worker, PostgreSQL 17+pgvector, Redis) and three named volumes (`postgres_data`, `redis_data`, `app_data`). The browser reaches Nginx `:80` through host `WEB_PORT` (default 8080). FastAPI listens on container port `8090`. PostgreSQL, Redis, and the Worker are Compose services, not FastAPI modules. The API enqueues Redis/RQ jobs; the Worker consumes them. Chat, embedding, and image providers are optional runtime configuration.

<p align="center">
  <a href="assets/diagrams/zh/architecture-overview.webp">
    <img src="assets/diagrams/zh/architecture-overview.webp" alt="InsightHub v1.1.0 architecture overview (Simplified Chinese labels)" width="720">
  </a>
</p>

The figure is a visual concept overview with Simplified Chinese labels (native 1122×1402), not a deployment contract. `WEB_PORT` is the host port to Nginx; PostgreSQL, Redis, and the Worker are separate Compose services; SSRF applies to request validation and actual egress; ordinary search does not depend on Chat; AI `AnalysisRun` is optional. Precise relationships follow the source, Compose file, and the diagrams below.

Module diagram: [architecture.svg](assets/diagrams/en/architecture.svg). Logical sources: [`diagrams/*.mmd`](diagrams/README.en.md). Special-purpose SVGs can be regenerated with `python scripts/render_diagrams.py` (that command does not replace this overview WebP).

## Source to evidence

![Ingest to evidence](assets/diagrams/en/ingest-to-evidence.svg)

`ExtractionService` persists `Source`, `ExtractedDocument`, and `ContentChunk` records. `AnalysisRun` jobs validate model output into `Claim` and `Evidence` rows that reference real chunk IDs. Cover generation is an independent optional queue job.

## URL acquisition (current)

![URL acquisition paths](assets/diagrams/en/url-acquisition.svg)

- `url_acquirer` routes **public X/Twitter status URLs** to the pinned **FxEmbed v2** adapter only.
- All other public web URLs (including GitHub pages) use **Crawl4AI 0.9.5** inside the existing RQ worker.
- Crawl4AI/Chromium egress is filtered for SSRF; see [CRAWL4AI_EGRESS_SECURITY.en.md](CRAWL4AI_EGRESS_SECURITY.en.md).
- PDF, DOCX, text, Markdown, and image inputs keep their dedicated extractors; Crawl4AI is not a second generic engine for those types.

Windows local installs require `crawl4ai==0.9.5` from locked Python dependencies and a one-time `python -m playwright install chromium`.

## Bounded linked collection

![Linked collection](assets/diagrams/en/linked-collection.svg)

After a successful URL extraction, the worker may enqueue a **bounded** `LinkedCollectionRun` that discovers in-body links, applies policy limits, records `SourceRelation` edges and selected snapshots, and can drive a **unified** `AnalysisRun` over the snapshot set.

Manual discovery APIs (`OriginalSourceCandidate`, user confirmation) remain separate. **Do not describe** a fully automated X → GitHub → analysis chain unless your instance has passed end-to-end validation; relation edges do not guarantee extraction or analysis success.

## Models and retrieval

![Models and retrieval](assets/diagrams/en/models-and-retrieval.svg)

Search uses PostgreSQL FTS/trigram. Optional embeddings (external BGE-M3-compatible, 1024 dimensions) enable hybrid retrieval. Ask re-retrieves per turn, validates citations against retrieved quotes, and can stream provisional tokens before the persisted final answer.

## Docker deployment

![Docker topology](assets/diagrams/en/docker-topology.svg)

The [release Compose file](../compose.release.yaml) defines frontend (Nginx), API, worker, PostgreSQL, Redis, and the `app_data` volume. Model and embedding calls leave the stack only when configured.

## Service boundaries (summary)

| Area | Rule |
|---|---|
| Ingestion | Immutable `data/raw`; ingestion dedup by content hash |
| Analysis | Non-overwriting `AnalysisRun`; PARTIAL when evidence validation fails |
| Ask | Retrieval-grounded; SENSITIVE sources stay local |
| Notes / Brief | Consumes completed analysis; does not rewrite Claims |
| Credentials | API keys in vault/env names only; never in git |

Milestone-specific rules (M3 discovery, M4 routing, M6 retrieval, M7 briefs) remain in the Chinese architecture companion where they were first recorded: [ARCHITECTURE.zh-CN.md](ARCHITECTURE.zh-CN.md).

## Stack

Python 3.11, FastAPI, SQLAlchemy 2, Alembic, React + TypeScript + Vite, PostgreSQL 17 + pgvector, Redis + RQ, local filesystem. v1 scope excludes Elasticsearch, separate vector DBs, and service splits unless recorded in `docs/RULES.md`.