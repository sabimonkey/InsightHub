# Changelog

## 1.1.0

- Sync product code: Crawl4AI 0.9.5 + FxEmbed URL routing, egress filtering, bounded linked collection, unified analysis hooks, analysis/cover queue monitoring fixes, UI and cover pipeline updates.
- Bilingual documentation refresh with split architecture pages and expanded user-guide extraction notes.
- Isometric SVG diagram set under `docs/assets/diagrams/` with `scripts/render_diagrams.py` regeneration.
- Locked Python dependencies include `crawl4ai==0.9.5`; local installs require Playwright Chromium for web extraction.
- Public screenshots are reviewed WebP captures of the Simplified Chinese UI; operator PNG originals are not in this tree.

## 1.0.0

- First reproducible self-hosted release package.
- Added Docker Compose deployment for the application, worker, PostgreSQL, and Redis.
- Added English and Simplified Chinese installation and operations guides.
- BGE-M3 remains an optional external service; model weights are not bundled.
