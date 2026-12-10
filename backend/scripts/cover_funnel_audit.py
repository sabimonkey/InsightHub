"""Read-only USER cover funnel audit (stdout JSON)."""

from __future__ import annotations

import json

from app.db.session import get_sessionmaker
from app.services.cover.auto import audit_cover_funnel
from app.core.config import get_settings


def main() -> None:
    session = get_sessionmaker()()
    try:
        report = audit_cover_funnel(session, settings=get_settings())
        print(json.dumps(report, ensure_ascii=False, indent=2))
    finally:
        session.close()


if __name__ == "__main__":
    main()
