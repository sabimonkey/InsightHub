# InsightHub

**Turn scattered information into searchable, traceable, and reusable knowledge.**

InsightHub is a **local-first, self-hosted AI knowledge workspace**. It turns web pages, social posts, pasted text, and documents into structured assets you can browse, retrieve, cite, and reuse. It is not only a bookmark manager and not only a chatbot: it connects acquisition, raw-source persistence, optional analysis, evidence, search, and study notes.

[简体中文](README.zh-CN.md) · [Install](docs/INSTALL.en.md) · [User guide](docs/USER-GUIDE.en.md) · [Architecture](docs/ARCHITECTURE.en.md)

![License](https://img.shields.io/badge/license-AGPL--3.0-blue.svg)
![Version](https://img.shields.io/badge/version-v1.1.0-0F766E.svg)
![Docker](https://img.shields.io/badge/deploy-Docker%20Compose-2496ED.svg)
![Stack](https://img.shields.io/badge/stack-FastAPI%20%7C%20React%20%7C%20PostgreSQL%20%7C%20Redis-111827.svg)

![InsightHub knowledge library with cards, categories, and optional AI covers](docs/assets/screenshots/library.webp)

<p align="center"><sub>Knowledge library. Screenshots show the current Simplified Chinese UI; they do not mean the product ships an English interface.</sub></p>

## Project overview

InsightHub is for people who need to keep research material and actually use it later. One Docker Compose stack lets you:

1. Collect URLs, pasted text, or files, and persist the original bytes.
2. Fetch public web bodies (FxEmbed v2 for public X/Twitter statuses; Crawl4AI for other public pages).
3. Browse knowledge cards and open source details for extraction and optional AI analysis.
4. Recover saved material with keyword search or optional hybrid retrieval.
5. Ask questions grounded in the retrieved set, with an explicit coverage boundary.
6. Generate study notes from eligible analyzed sources and export them.

**Local-first is not fully offline.** Cloud chat, web fetch, and image providers issue outbound requests when you configure them. You own the Docker volumes; workflow payloads sent to a cloud provider leave the machine.

## Why InsightHub

1. **From a single link to related knowledge.** Raw snapshots stay on disk. When policy and limits allow, related URLs can be discovered and recorded as source relations.
2. **From a generic summary to evidence-bearing analysis.** Analysis can produce summaries, takeaways, and Claim / Evidence with provenance checks. Unvalidated model text is not treated as confirmed output.
3. **From a pile of bookmarks to a visual library.** Cards show title, origin, time, and status. Optional AI covers are visual only and sit outside the evidence chain.
4. **From passive storage to retrieval and Q&A.** Ordinary search uses PostgreSQL full-text and trigram search and does not require a Chat model.
5. **From one article to cross-source study notes.** Notes preview a candidate set, then synthesize eligible analyzed sources.
6. **Self-hosted runtime with optional models.** Five Compose services. Chat, embeddings, and image generation are configured at runtime. This repository does not bundle model weights.

## Key features

### Multi-source collection

The Collection page accepts a URL, pasted text, or a file. Recent items show extraction status. Supported uploads include PDF, DOCX, plain text / Markdown, and common images (default size cap 100 MB). Later analysis and search use the stored snapshot, not a live re-fetch of the public page.

![Collection: URL / text / file and recent items](docs/assets/screenshots/collection.webp)

### URL acquisition

| Input | Engine | Notes |
|---|---|---|
| Public X / Twitter status URLs | FxEmbed v2 | Not Crawl4AI |
| Other public pages, including GitHub | Crawl4AI 0.9.5 in the Worker | Outbound SSRF filtering |
| PDF / DOCX / text / images | Dedicated extractors | Not the generic web engine |

InsightHub does **not** claim every website, login walls, or paywalls. The current default is not the older static HTTP + Playwright fallback.

### Bounded linked collection

After a successful URL extraction, a worker job may run a **bounded** `LinkedCollectionRun`: discover in-body links, apply policy and caps, record `SourceRelation` edges, snapshot eligible sources, and **optionally** run one unified analysis. There is no separate frontend page for this flow.

Distinguish: manual discovery and user confirmation; bounded linked collection; single-source analysis; optional unified analysis. **A relation edge is not extraction success, and extraction success is not analysis success.** An unconditional “X → GitHub → auto-analysis” path is not a verified default.

### Visual knowledge library

Cards show optional covers, titles, origins, collected time, and processing status, with category filters and sorting.

![Knowledge library cards](docs/assets/screenshots/library.webp)

### Evidence-driven AI analysis

Source details keep the raw item, extraction, and chunks. On-demand analysis can add a summary, resource list, takeaways, Claim / Evidence, and provenance. **Partial completion** means retained content is separated from output that failed provenance checks.

Citation checks improve traceability; they are **not** independent fact-checking and do not guarantee correctness. Analysis needs a Chat workflow and is not required for ordinary search. The page supports re-analysis, Markdown copy, and PDF export.

![Source details with evidence and partial-completion status](docs/assets/screenshots/knowledge-detail.webp)

### Hybrid search

Keyword search, PostgreSQL full-text search, trigram matching, and—when a compatible embedding service is configured and indexed—vector or hybrid retrieval. Advanced search filters category and scope. You can inspect index status and rebuild.

**Ordinary search does not call Chat.** Without embeddings, keyword search still works. There is no separate vector database; vectors live in PostgreSQL / pgvector.

![Search query, filters, and results](docs/assets/screenshots/search.webp)

### Ask

Ask answers from the **retrieved** set, with evidence snippets, citations, conversation history, and persistence. Coverage notices mean the retrieved set is smaller than the selected scope or the whole library. Ask uses `ASK_PLANNER` / `ASK_ANSWER` and is a different branch from search.

![Ask with citations and coverage](docs/assets/screenshots/ask.webp)

### Study notes

Preview candidates by date, category, or topic, then generate a note from **completed analyses** (themes, highlights, claims vs facts). History, regenerate, copy, and Markdown / PDF / DOCX export are supported. Notes are not a naive concatenation of summaries; they still depend on selection, analysis completeness, and model routes.

![Notes: preview, generate, history](docs/assets/screenshots/notes.webp)

### AI covers

Optional, asynchronous, isolated from the evidence chain. The release registers MiniMax `image-01`; availability depends on your credentials and quota. Covers are not a prerequisite for analysis.

### Models and workflow routes

**Settings → AI models** manages providers, deployments, and routes: `ANALYSIS`, `ASK_PLANNER`, `ASK_ANSWER`, `BRIEF`, plus optional embedding and image generation, with runtime and worker status.

**Configured is not the same as verified online.** You supply API credentials or a local model service. No cloud model is a hard dependency.

![Settings: deployments, routes, runtime](docs/assets/screenshots/settings.webp)

## Product screenshots

The seven screenshots cover primary navigation and source details. They were reviewed before publication: no API keys, Vault secrets, host paths, or private service URLs were found. Visible titles and stats come from a maintainer demo library of public technical material. They are not an endorsement of third-party accounts and not a performance claim.

## Quick start

Requires Docker Engine and Compose v2. Full steps: [install guide](docs/INSTALL.en.md).

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.docker.example .env }
# Set a long random POSTGRES_PASSWORD and keep .env private
docker compose -f compose.release.yaml up -d --build
docker compose -f compose.release.yaml ps
```

When healthy, open <http://localhost:8080> (or `WEB_PORT`). The first build downloads images. Collection and local storage work **without** an AI key.

```powershell
docker compose -f compose.release.yaml logs --tail 200 backend worker
docker compose -f compose.release.yaml down
```

`down` keeps named volumes. Do not add `--volumes` unless you intend to delete local data.

## How it works

1. Collect → 2. Watch extraction → 3. Browse the library → 4. Open details and analyze on demand → 5. Search → 6. Ask → 7. Generate notes.

These steps are not a strict pipeline. Search does not require analysis. Ask requires retrieval and Chat routes. Notes require eligible completed analyses. Covers, embeddings, and linked collection are optional. Details: [user guide](docs/USER-GUIDE.en.md).

## Architecture

Five Compose services: Nginx / React (container `:80`), FastAPI (container `:8090`), RQ Worker (same backend image, different command), PostgreSQL 17 + pgvector, Redis. Three volumes: `postgres_data`, `redis_data`, `app_data`. The browser reaches Nginx through host `WEB_PORT` (default 8080).

![InsightHub v1.1.0 architecture overview](docs/assets/diagrams/en/architecture-overview.svg)

Vector source, also as [WebP](docs/assets/diagrams/en/architecture-overview.webp). Special-purpose diagrams: [Docker topology](docs/assets/diagrams/en/docker-topology.svg) · [ingest to evidence](docs/assets/diagrams/en/ingest-to-evidence.svg) · [URL acquisition](docs/assets/diagrams/en/url-acquisition.svg) · [linked collection](docs/assets/diagrams/en/linked-collection.svg) · [models and retrieval](docs/assets/diagrams/en/models-and-retrieval.svg) · [user workflow](docs/assets/diagrams/en/user-workflow.svg). Narrative: [architecture](docs/ARCHITECTURE.en.md).

Conceptual path: `input → Source + raw bytes → ExtractionService → ExtractedDocument → ContentChunk → library / search`. `AnalysisRun → Claim / Evidence` is on-demand. Notes depend on eligible completed analyses. Covers are off the evidence chain.

## Model configuration

| Capability | How to enable | Without it |
|---|---|---|
| Analysis, Ask, notes | Add a Chat provider, deployment, and `ANALYSIS` / `ASK_*` / `BRIEF` routes | Those workflows unavailable; collect and store still work |
| Semantic retrieval | Run an OpenAI-compatible embedding service (1024-d, commonly BGE-M3) and set `.env` | Keyword search remains |
| Covers | Configure an image provider (release includes MiniMax `image-01`) and review cost | Library works without covers |

Do not put API keys in Compose files, screenshots, or issues. See [models](docs/MODELS.en.md).

## Security and data management

- Uploads, exports, and the credential Vault live under `app_data`; back it up with PostgreSQL.
- Provider secrets belong in the UI Vault, not in `.env` as a long-term key store (embedding connection settings are documented separately).
- Crawl4AI egress is SSRF-filtered: [egress notes](docs/CRAWL4AI_EGRESS_SECURITY.en.md).
- Backup and upgrade: [deployment](docs/DEPLOYMENT.en.md).

## Documentation

| Topic | English | 简体中文 |
|---|---|---|
| Docker install | [Install](docs/INSTALL.en.md) | [安装指南](docs/INSTALL.zh-CN.md) |
| Windows local install | [Local install](docs/INSTALL-LOCAL.en.md) | [本机安装](docs/INSTALL-LOCAL.zh-CN.md) |
| User guide | [User guide](docs/USER-GUIDE.en.md) | [使用指南](docs/USER-GUIDE.zh-CN.md) |
| Models | [Models](docs/MODELS.en.md) | [模型说明](docs/MODELS.zh-CN.md) |
| Deployment | [Deployment](docs/DEPLOYMENT.en.md) | [部署运维](docs/DEPLOYMENT.zh-CN.md) |
| Troubleshooting | [Troubleshooting](docs/TROUBLESHOOTING.en.md) | [故障排查](docs/TROUBLESHOOTING.zh-CN.md) |
| Architecture | [Architecture](docs/ARCHITECTURE.en.md) | [架构说明](docs/ARCHITECTURE.zh-CN.md) |
| Quickstart | [Quickstart](docs/QUICKSTART.en.md) | [快速开始](docs/QUICKSTART.zh-CN.md) |
| Release notes | [v1.1.0](docs/RELEASE-v1.1.0.md) | [v1.1.0](docs/RELEASE-v1.1.0.zh-CN.md) |
| License | [AGPL-3.0](LICENSE) | [Third-party](docs/THIRD-PARTY-LICENSES.md) |

## Known limitations

- Pages behind login, paywall, or anti-bot controls may not extract.
- Linked collection is capped; edges do not guarantee extract or analysis success.
- Citation checks are not fact-checking.
- Ask coverage is the retrieved set, not the whole library.
- Embeddings and covers need extra services and may incur cost.
- The product UI is Simplified Chinese; English docs reuse those screenshots for layout only.

## License

InsightHub-authored code is licensed under [GNU AGPL-3.0-only](LICENSE). Third-party components keep their own terms; see [THIRD-PARTY-LICENSES.md](docs/THIRD-PARTY-LICENSES.md).
