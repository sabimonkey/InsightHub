# InsightHub diagram sources

## Style

Documentation diagrams use a **2.5D isometric** look (pastel modules, platforms, cylinders, soft shadows, curved flow lines). Color semantics: cyan for ingestion, teal for processing, lavender for AI services, coral for outputs, yellow for optional paths.

## Locations

| Role | Path |
|------|------|
| Logical Mermaid sources | `docs/diagrams/*.mmd` |
| Rendered SVG (English) | `docs/assets/diagrams/en/*.svg` |
| Rendered SVG / conceptual overview (简体中文) | `docs/assets/diagrams/zh/*.svg`; README uses the user-provided `architecture-overview.webp` |
| Renderer | `scripts/render_diagrams.py` |
| SVG primitives | `scripts/diagrams/isometric_svg.py` |

## Regenerate SVGs

From the repository root (CPython 3.11, no extra pip packages):

```powershell
python scripts/render_diagrams.py
```

Commit both `.mmd` and generated `.svg` files. User-facing docs embed SVG, not default Mermaid renderings.

## Diagram set

- `architecture-overview.webp` — user-provided conceptual overview (Simplified Chinese, original resolution). Not produced by `render_diagrams.py` and not a deployment contract.
- `architecture` — browser, API, worker, PostgreSQL, Redis, app_data, optional providers
- `ingest-to-evidence` — collection through Claims/Evidence
- `docker-topology` — Compose services and volumes
- `models-and-retrieval` — FTS, optional vectors, Ask citations
- `url-acquisition` — Crawl4AI vs FxEmbed routing
- `linked-collection` — bounded post-extraction link run and unified analysis
- `user-workflow` — Collection → library → search / Ask / notes

Only components verified in source code appear in diagrams. Optional edges use dashed pipes in SVG.
