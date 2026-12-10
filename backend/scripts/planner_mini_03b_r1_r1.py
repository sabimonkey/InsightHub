"""Mini planner benchmark after R1-R1 structured contract fix."""

from __future__ import annotations

import json
import sys

from app.core.config import PROJECT_ROOT, get_settings
from app.db.session import get_sessionmaker
from app.services.benchmark.pilot_03b_r1.ask_runner import run_planner
from app.services.benchmark.pilot_03b_r1.constants import PLANNER_QUERIES, PLANNER_RUNS_PER_QUERY, PROVIDER_DEEPSEEK, PROVIDER_GLM


def main() -> int:
    session = get_sessionmaker()()
    settings = get_settings()
    rows = []
    for item in PLANNER_QUERIES:
        for provider in (PROVIDER_DEEPSEEK, PROVIDER_GLM):
            for run_index in range(max(2, PLANNER_RUNS_PER_QUERY)):
                result = run_planner(session, settings, item["text"], provider)
                result.update(
                    {
                        "query_id": item["id"],
                        "expected_mode": item["expected"],
                        "mode_correct": result.get("mode") == item["expected"],
                        "run_index": run_index + 1,
                    }
                )
                rows.append(result)
    session.close()
    out = PROJECT_ROOT / "artifacts" / "benchmarks" / "pilot_03b_r1" / "planner_mini_r1_r1.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    summary: dict[str, dict] = {}
    for provider in (PROVIDER_DEEPSEEK, PROVIDER_GLM):
        subset = [row for row in rows if row.get("provider") == provider]
        n = len(subset) or 1
        summary[provider] = {
            "n": len(subset),
            "parse_success_pct": round(100 * sum(1 for r in subset if r.get("parse_success")) / n, 1),
            "mode_accuracy_pct": round(100 * sum(1 for r in subset if r.get("mode_correct")) / n, 1),
            "fallback_rate_pct": round(100 * sum(1 for r in subset if not r.get("parse_success")) / n, 1),
            "median_latency_ms": sorted(r.get("latency_ms") or 0 for r in subset)[len(subset) // 2] if subset else 0,
        }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(out)
    gate = all(summary[p]["parse_success_pct"] >= 95 for p in (PROVIDER_DEEPSEEK, PROVIDER_GLM))
    return 0 if gate else 1


if __name__ == "__main__":
    sys.exit(main())
