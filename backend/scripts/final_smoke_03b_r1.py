"""Production smoke after PILOT-03B-R1 routing (not benchmark data)."""

from __future__ import annotations

import sys
import uuid

from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.services.analysis.service import AnalysisService
from app.services.llm.routing import list_routes
from app.services.retrieval.ask import AskService
from app.services.synthesis.service import SynthesisService

OPENKB_USER = uuid.UUID("b0ef2dac-661b-44f4-8c78-c631f7c6a91f")
ASK_Q1 = "总结我收藏的 OpenKB 资料的核心内容。"
ASK_Q2 = "最近收藏的资料中有哪些值得进一步关注的 AI 工具或项目？"
BRIEF_FILTERS = {
    "start_date": "2026-10-01",
    "end_date": "2026-10-15",
    "date_basis": "COLLECTED_AT",
    "detail_level": "STANDARD",
    "benchmark_source_ids": [
        "b0ef2dac-661b-44f4-8c78-c631f7c6a91f",
        "94bab2e9-814e-448e-a9c2-de95fce32859",
        "9c048eb7-67eb-400d-ab62-5286aa7f1abd",
    ],
}


def main() -> int:
    settings = get_settings()
    session = get_sessionmaker()()
    results: list[tuple[str, str, str]] = []
    routes = {row["workflow"]: row["label"] for row in list_routes(session, settings)}
    print("routes:", routes)

    run = AnalysisService(session, inline=True, settings=settings).start(OPENKB_USER)
    results.append(("OpenKB Analysis", run.status, run.error_code or ""))

    ask = AskService(session, settings, inline=True)
    ask_session = ask.create_session(title="pilot-03b-r1-smoke")
    for label, question in (("Ask Q1", ASK_Q1), ("Ask Q2", ASK_Q2)):
        turn = ask.start_turn(ask_session.id, question)
        turn = ask.execute(turn.id)
        if turn.status == "FAILED" and turn.error_code in {"STRUCTURED_OUTPUT_INVALID", "PROVIDER_UNAVAILABLE"}:
            turn = ask.execute(ask.start_turn(ask_session.id, question).id)
        results.append((label, turn.status, turn.error_code or ""))

    brief = SynthesisService(session, settings, inline=True).create_brief(BRIEF_FILTERS)
    results.append(("Brief trio", brief.status, brief.error_code or ""))

    session.close()
    failed = [item for item in results if item[1] not in {"SUCCEEDED", "PARTIAL"}]
    for name, status, code in results:
        print(f"{name}: {status} {code}")
    if failed:
        print("SMOKE_FAIL", failed)
        return 1
    print("SMOKE_PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
