# InsightHub v1.1.0

InsightHub is a local-first, self-hosted AI knowledge workspace: collect web pages, social posts, text, and documents, then turn them into searchable, traceable, reusable knowledge.

This tag is the public product snapshot. The git history is a clean initial commit and does not include operator data or internal development history.

## What this release includes

- **Multi-source collection:** URL, pasted text, file upload; recent items and extraction status; persisted raw bytes.
- **URL acquisition:** FxEmbed v2 for public X/Twitter statuses; Crawl4AI 0.9.5 in the Worker for other public pages (including GitHub), with SSRF-filtered egress.
- **Bounded linked collection:** policy and caps, relation edges, snapshots, optional unified analysis. Edges, extraction, and analysis are separate stages.
- **Visual library:** cards, categories, status, optional AI covers.
- **Evidence-driven analysis:** summary, takeaways, Claim / Evidence, provenance checks, partial completion. Citation checks are not fact-checking.
- **Hybrid search:** PostgreSQL full-text and trigram; optional vectors. Ordinary search does not call Chat.
- **Ask:** answers from the retrieved set, with citations and coverage notices.
- **Study notes:** preview candidates, generate, export Markdown / PDF / DOCX.
- **Models and routes:** `ANALYSIS`, `ASK_PLANNER`, `ASK_ANSWER`, `BRIEF`, plus optional embeddings and covers. You supply credentials.
- **Docker Compose install:** five services, three volumes. See [install](INSTALL.en.md) and the [user guide](USER-GUIDE.en.md).

## Known limitations

- Not every site extracts; login and paywalls are out of scope.
- Linked collection is capped; “X → GitHub → unconditional auto-analysis” is not a verified default.
- Local-first is not fully offline.
- The product UI is Simplified Chinese.

Back up PostgreSQL and `app_data` before upgrading. See [CHANGELOG.md](../CHANGELOG.md) and [中文说明](RELEASE-v1.1.0.zh-CN.md).
