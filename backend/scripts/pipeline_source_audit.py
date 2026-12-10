"""Read-only USER pipeline audit (stdout JSON). Writes copy under data/run/."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from app.core.config import PROJECT_ROOT, get_settings
from app.db.session import get_sessionmaker
from app.services.llm.routing import list_routes
from app.services.maintenance.pipeline_audit import audit_user_sources


def main() -> None:
    settings = get_settings()
    session = get_sessionmaker()()
    try:
        audit = audit_user_sources(session, settings)
        routes = list_routes(session, settings)
        out = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "workflow_routes": [
                {k: row[k] for k in ("workflow", "provider_type", "model", "label", "configured", "enabled")}
                for row in routes
            ],
            "audit": audit,
        }
        text = json.dumps(out, ensure_ascii=False, indent=2)
        print(text)
        run_dir = PROJECT_ROOT / "data" / "run"
        run_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        (run_dir / f"pipeline-source-audit-{stamp}.json").write_text(text, encoding="utf-8")
    finally:
        session.close()


if __name__ == "__main__":
    main()
