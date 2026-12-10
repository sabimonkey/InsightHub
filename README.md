<div align="center">

# InsightHub

**Local-first AI Knowledge Workspace**

Turn scattered information into searchable, traceable, and reusable knowledge.

[![Release](https://img.shields.io/github/v/release/sabimonkey/InsightHub?style=flat-square)](https://github.com/sabimonkey/InsightHub/releases/tag/v1.1.0)
[![License](https://img.shields.io/badge/license-AGPL--3.0-blue?style=flat-square)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.11-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-20232A?style=flat-square&logo=react&logoColor=61DAFB)](https://react.dev/)
[![Docker](https://img.shields.io/badge/Docker_Compose-2496ED?style=flat-square&logo=docker&logoColor=white)](docs/INSTALL.en.md)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL_17-4169E1?style=flat-square&logo=postgresql&logoColor=white)](https://www.postgresql.org/)

**[简体中文](README.zh-CN.md)** · [Install](docs/INSTALL.en.md) · [User guide](docs/USER-GUIDE.en.md) · [Architecture](docs/ARCHITECTURE.en.md)

![InsightHub knowledge library with cards, categories, and optional AI covers](docs/assets/screenshots/library.webp)

<sub>Knowledge library. Screenshots show the Simplified Chinese UI; they do not mean the product ships an English interface.</sub>

</div>

## 💡 Project overview

InsightHub is a **local-first, self-hosted AI knowledge workspace**. It turns web pages, social posts, pasted text, and documents into structured assets you can browse, retrieve, cite, and reuse.

It is not only a bookmark manager and not only a chatbot: it connects acquisition, raw-source persistence, optional analysis, evidence, search, and study notes.

One Docker Compose stack lets you:

1. Collect URLs, pasted text, or files, and persist the original bytes.
2. Fetch public web bodies (FxEmbed v2 for public X/Twitter statuses; Crawl4AI for other public pages).
3. Browse knowledge cards and open source details for extraction and optional AI analysis.
4. Recover saved material with keyword search or optional hybrid retrieval.
5. Ask questions grounded in the **retrieved** set, with an explicit coverage boundary.
6. Generate study notes from eligible analyzed sources and export them.

> [!IMPORTANT]
> **Local-first is not fully offline.** Cloud chat, web fetch, and image providers issue outbound requests when you configure them. You own the Docker volumes; workflow payloads sent to a cloud provider leave the machine.

## ✨ Key features

| | Capability | Summary |
|---|---|---|
| 📥 | Collection | One entry for URL, text, and files |
| 🔗 | Linked collection | Bounded discovery of related URLs |
| 📚 | Knowledge library | Cards, categories, status, optional covers |
| 🧠 | AI analysis | Claim / Evidence with provenance checks |
| 🔍 | Smart search | Full-text / trigram / optional vectors |
| 💬 | Knowledge Q&A | Answers cite the retrieved set |
| 📝 | Learning notes | Cross-source synthesis and export |
| 🎨 | AI covers | Separate queue, off the evidence chain |
| ⚙️ | Model routing | ANALYSIS / ASK / BRIEF on demand |

### 📥 Multi-source collection

The Collection page accepts a URL, pasted text, or a file. Recent items show extraction status. Uploads include PDF, DOCX, plain text / Markdown, and common images (default 100 MB cap). Later steps use the stored snapshot.

![Collection page with URL, text, and file input and recent items](docs/assets/screenshots/collection.webp)

| Input | Engine | Notes |
|---|---|---|
| Public X / Twitter status URLs | FxEmbed v2 | Not Crawl4AI |
| Other public pages, including GitHub | Crawl4AI 0.9.5 in the Worker | Outbound SSRF filtering |
| PDF / DOCX / text / images | Dedicated extractors | Not the generic web engine |

InsightHub does **not** claim every website, login walls, or paywalls. The current default is not the older static HTTP + Playwright fallback.

### 🔗 Bounded linked collection

After a successful URL extraction, a worker job may run a **bounded** `LinkedCollectionRun`: discover in-body links, apply caps, record `SourceRelation` edges, snapshot eligible sources, and **optionally** run one unified analysis. There is no separate frontend page.

Distinguish: manual discovery and user confirmation; bounded linked collection; single-source analysis; optional unified analysis. **A relation edge is not extraction success, and extraction success is not analysis success.**

### 📚 Visual knowledge library

Cards show optional covers, titles, origins, collected time, and processing status, with category filters and sorting.

![Knowledge library cards, categories, and optional AI covers](docs/assets/screenshots/library.webp)

### 🧠 Evidence-driven AI analysis

Source details keep the raw item, extraction, and chunks. On-demand analysis can add a summary, resource list, takeaways, Claim / Evidence, and provenance. **Partial completion** separates retained content from output that failed provenance checks.

![Source details with summary, evidence checks, and partial-completion status](docs/assets/screenshots/knowledge-detail.webp)

> [!WARNING]
> Citation checks improve traceability; they are **not** independent fact-checking and do not guarantee correctness. Analysis needs a Chat workflow and is not required for ordinary search.

### 🔍 Smart hybrid search

Keyword search, PostgreSQL full-text search, trigram matching, and—when a compatible embedding service is configured and indexed—vector or hybrid retrieval.

![Search page with query, filters, index status, and results](docs/assets/screenshots/search.webp)

> [!NOTE]
> Ordinary search **does not call Chat**. Without embeddings, keyword search still works. There is no separate vector database; vectors live in PostgreSQL / pgvector.

### 💬 Knowledge Q&A

Ask answers from the retrieved set, with evidence snippets, citations, and conversation history. Coverage notices mean the retrieved set is smaller than the selected scope or the whole library. Ask uses `ASK_PLANNER` / `ASK_ANSWER` and is a different branch from search.

![Ask page with citations, evidence snippets, and a coverage notice](docs/assets/screenshots/ask.webp)

> [!IMPORTANT]
> Do not treat unread or unretrieved sources as already known. Coverage is the retrieved set, not the entire library.

### 📝 Study notes

Preview candidates by date, category, or topic, then generate a note from **completed analyses**. History, regenerate, copy, and Markdown / PDF / DOCX export are supported.

![Notes page with candidate preview, generation, and history](docs/assets/screenshots/notes.webp)

### 🎨 AI covers

Optional, asynchronous, isolated from the evidence chain. The release registers MiniMax `image-01`; availability depends on your credentials and quota.

### ⚙️ Models and workflow routes

**Settings → AI models** manages providers, deployments, and routes: `ANALYSIS`, `ASK_PLANNER`, `ASK_ANSWER`, `BRIEF`, plus optional embedding and image generation.

![Settings page with workflow routes and runtime status](docs/assets/screenshots/settings.webp)

> [!TIP]
> **Configured is not the same as verified online.** You supply API credentials or a local model service. No cloud model is a hard dependency. Do not put API keys in Compose files, screenshots, or issues.

## 🖥️ Product screenshots

The seven screenshots cover primary navigation and source details. They were reviewed before publication: no API keys, Vault secrets, host paths, or private service URLs were found. Visible titles and stats come from a maintainer demo library of public technical material.

## 🚀 Quick start

Requires Docker Engine and Compose v2. Full steps: [🐳 install guide](docs/INSTALL.en.md).

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.docker.example .env }
# Set a long random POSTGRES_PASSWORD and keep .env private
docker compose -f compose.release.yaml up -d --build
docker compose -f compose.release.yaml ps
```

When healthy, open <http://localhost:8080> (or `WEB_PORT`). Collection and local storage work **without** an AI key.

```powershell
docker compose -f compose.release.yaml logs --tail 200 backend worker
docker compose -f compose.release.yaml down
```

> [!CAUTION]
> `down` keeps named volumes. Do not add `--volumes` unless you intend to delete PostgreSQL, Redis, and `app_data`.

Search does not require analysis. Ask requires retrieval and Chat routes. Notes require eligible completed analyses. Details: [📖 user guide](docs/USER-GUIDE.en.md).

## 🏗️ Architecture

Five Compose services: Nginx / React (container `:80`), FastAPI (container `:8090`), RQ Worker (same backend image, different command), PostgreSQL 17 + pgvector, Redis. Three volumes: `postgres_data`, `redis_data`, `app_data`.

<p align="center">
  <a href="docs/assets/diagrams/zh/architecture-overview.webp">
    <img src="docs/assets/diagrams/zh/architecture-overview.webp" alt="InsightHub v1.1.0 architecture overview (Simplified Chinese labels)" width="720">
  </a>
</p>

<p align="center"><sub>Conceptual overview with Simplified Chinese labels (1122×1402). Click the image for the original. Precise relationships follow the source, Compose file, and architecture docs.</sub></p>

> [!NOTE]
> This figure is a visual concept overview, not a deployment contract. Read it against the source: `WEB_PORT` is the host port to Nginx; PostgreSQL, Redis, and the Worker are separate Compose services; SSRF applies to request validation and actual egress; ordinary search does not depend on a Chat model; AI `AnalysisRun` is optional.

Special-purpose diagrams: [Docker topology](docs/assets/diagrams/en/docker-topology.svg) · [ingest to evidence](docs/assets/diagrams/en/ingest-to-evidence.svg) · [URL acquisition](docs/assets/diagrams/en/url-acquisition.svg) · [linked collection](docs/assets/diagrams/en/linked-collection.svg) · [models and retrieval](docs/assets/diagrams/en/models-and-retrieval.svg) · [user workflow](docs/assets/diagrams/en/user-workflow.svg). Narrative: [architecture](docs/ARCHITECTURE.en.md).

## 🛠️ Tech stack

[![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=flat-square&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![pgvector](https://img.shields.io/badge/pgvector-0F766E?style=flat-square)](https://github.com/pgvector/pgvector)
[![Redis](https://img.shields.io/badge/Redis-DC382D?style=flat-square&logo=redis&logoColor=white)](https://redis.io/)
[![Crawl4AI](https://img.shields.io/badge/Crawl4AI-111827?style=flat-square)](https://github.com/unclecode/crawl4ai)

The release stack is FastAPI + React / TypeScript, Docker Compose, PostgreSQL 17 + pgvector, Redis / RQ, Crawl4AI 0.9.5, and FxEmbed v2. Chat, embeddings, and image generation are configured at runtime. This repository does not bundle model weights.

## ⚙️ Model configuration

| Capability | How to enable | Without it |
|---|---|---|
| Analysis, Ask, notes | Add a Chat provider, deployment, and `ANALYSIS` / `ASK_*` / `BRIEF` routes | Those workflows unavailable; collect and store still work |
| Semantic retrieval | Run an OpenAI-compatible embedding service (1024-d) and set `.env` | Keyword search remains |
| Covers | Configure an image provider (release includes MiniMax `image-01`) and review cost | Library works without covers |

See [models](docs/MODELS.en.md).

## 🛡️ Security & privacy · 💾 Data management

- Uploads, exports, and the credential Vault live under `app_data`; back it up with PostgreSQL.
- Provider secrets belong in the UI Vault.
- Crawl4AI egress is SSRF-filtered: [egress notes](docs/CRAWL4AI_EGRESS_SECURITY.en.md).
- Backup and upgrade: [deployment](docs/DEPLOYMENT.en.md).

> [!CAUTION]
> Back up PostgreSQL and `app_data` together. Losing the credential master key in `app_data` makes stored provider secrets unreadable.

## 📖 Documentation

| Topic | English | 简体中文 |
|---|---|---|
| 🐳 Docker install | [Install](docs/INSTALL.en.md) | [安装指南](docs/INSTALL.zh-CN.md) |
| Windows local install | [Local install](docs/INSTALL-LOCAL.en.md) | [本机安装](docs/INSTALL-LOCAL.zh-CN.md) |
| 📖 User guide | [User guide](docs/USER-GUIDE.en.md) | [使用指南](docs/USER-GUIDE.zh-CN.md) |
| ⚙️ Models | [Models](docs/MODELS.en.md) | [模型说明](docs/MODELS.zh-CN.md) |
| 💾 Deployment | [Deployment](docs/DEPLOYMENT.en.md) | [部署运维](docs/DEPLOYMENT.zh-CN.md) |
| ❓ Troubleshooting | [Troubleshooting](docs/TROUBLESHOOTING.en.md) | [故障排查](docs/TROUBLESHOOTING.zh-CN.md) |
| 🏗️ Architecture | [Architecture](docs/ARCHITECTURE.en.md) | [架构说明](docs/ARCHITECTURE.zh-CN.md) |
| 📋 Changelog | [CHANGELOG](CHANGELOG.md) | [v1.1.0](docs/RELEASE-v1.1.0.zh-CN.md) |
| 📄 License | [AGPL-3.0](LICENSE) | [Third-party](docs/THIRD-PARTY-LICENSES.md) |

## ⚠️ Known limitations

- Pages behind login, paywall, or anti-bot controls may not extract.
- Linked collection is capped; edges do not guarantee extract or analysis success.
- Citation checks are not fact-checking.
- Ask coverage is the retrieved set, not the whole library.
- Embeddings and covers need extra services and may incur cost.
- The product UI is Simplified Chinese; English docs reuse those screenshots for layout only.

## 📄 License

InsightHub-authored code is licensed under [GNU AGPL-3.0-only](LICENSE). Third-party components keep their own terms; see [THIRD-PARTY-LICENSES.md](docs/THIRD-PARTY-LICENSES.md).
