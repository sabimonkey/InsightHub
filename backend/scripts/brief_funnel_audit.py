"""Read-only USER brief eligibility funnel for the current calendar month (app timezone)."""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.services.synthesis.date_bounds import app_timezone, calendar_range_utc
from app.services.synthesis.service import SynthesisService


def main() -> None:
    settings = get_settings()
    tz = app_timezone(settings)
    today = date.today()
    start = today.replace(day=1)
    filters = {
        "start_date": start.isoformat(),
        "end_date": today.isoformat(),
        "date_basis": "COLLECTED_AT",
        "category_slugs": [],
        "topic_ids": [],
    }
    session = get_sessionmaker()()
    try:
        service = SynthesisService(session, settings)
        preview = service.preview(filters)
        utc_start, utc_end = calendar_range_utc(start, today, settings)
        out = {
            "app_timezone": str(tz),
            "local_range": {"start": start.isoformat(), "end": today.isoformat()},
            "utc_range": {"start": utc_start.isoformat(), "end_exclusive": utc_end.isoformat()},
            "stats": preview.get("stats"),
            "diagnosis": preview.get("diagnosis"),
            "exclusion_reasons": preview.get("stats", {}).get("exclusion_reasons"),
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
    finally:
        session.close()


if __name__ == "__main__":
    main()
