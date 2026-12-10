"""Guarded one-time provider cutover. Dry-run by default; never calls a model."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from redis import Redis
from rq import Queue
from sqlalchemy import func, select

from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.models.analysis import AnalysisRun, LLMModelDeployment, LLMProviderConfig, LLMWorkflowRoute
from app.services.llm.credential_resolver import resolve_api_key
from app.services.llm.deployments import sync_deployments

OLD_PROVIDERS = {"SILICONFLOW", "DEEPSEEK", "LOCAL_OPENAI_COMPATIBLE"}
WORKFLOWS = ("EXTRACTION_AI", "ANALYSIS", "ASK_PLANNER", "ASK_ANSWER", "BRIEF")
REQUIRED_PROBES = {"verified_chat", "verified_json_object", "verified_streaming"}


def queue_activity(settings) -> dict[str, int]:
    redis = Redis.from_url(settings.redis_url)
    counts = {"queued": 0, "started": 0, "scheduled": 0}
    for queue in Queue.all(connection=redis):
        counts["queued"] += queue.count
        counts["started"] += len(queue.started_job_registry.get_job_ids())
        counts["scheduled"] += len(queue.scheduled_job_registry.get_job_ids())
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="apply route cutover and retire legacy providers")
    args = parser.parse_args()
    settings = get_settings()
    session = get_sessionmaker()()
    try:
        zai = session.scalar(select(LLMProviderConfig).where(LLMProviderConfig.provider_type == "ZAI"))
        key_ready = bool(zai and resolve_api_key("ZAI", zai.api_key_env, settings, session).value)
        activity = queue_activity(settings)
        active_runs = int(session.scalar(select(func.count()).select_from(AnalysisRun).where(AnalysisRun.status.in_(["PENDING", "RUNNING"]))) or 0)
        report: dict = {"zai_provider_exists": zai is not None, "zai_key_configured": key_ready, "queue": activity, "active_analysis_runs": active_runs, "routes": []}
        for workflow in WORKFLOWS:
            route = session.get(LLMWorkflowRoute, workflow)
            deployment = session.get(LLMModelDeployment, route.deployment_id) if route else None
            provider = session.get(LLMProviderConfig, deployment.provider_config_id) if deployment else None
            report["routes"].append({"workflow": workflow, "provider": provider.provider_type if provider else None, "model": deployment.model_id if deployment else None})
        if not args.apply:
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0
        if zai is None or not key_ready:
            raise RuntimeError("ZAI_KEY_REQUIRED")
        if any(activity.values()) or active_runs:
            raise RuntimeError("QUEUE_OR_ANALYSIS_RUN_ACTIVE")

        sync_deployments(session, settings)
        zai = session.scalar(select(LLMProviderConfig).where(LLMProviderConfig.provider_type == "ZAI"))
        deployments = list(session.scalars(select(LLMModelDeployment).where(LLMModelDeployment.provider_config_id == zai.id, LLMModelDeployment.archived_at.is_(None))))
        by_model = {dep.model_id: dep for dep in deployments}
        flash = by_model.get("glm-5.3-flash")
        flashx = by_model.get("glm-5.3-flashx")
        if flash is None or flashx is None:
            raise RuntimeError("ZAI_FLASH_DEPLOYMENT_MISSING")
        for deployment in (flash, flashx):
            caps = deployment.capabilities_json or {}
            if not REQUIRED_PROBES.issubset(caps) or any(caps.get(probe) != "SUPPORTED" for probe in REQUIRED_PROBES):
                raise RuntimeError(f"ZAI_DEPLOYMENT_REQUIRES_SUCCESSFUL_CHAT_JSON_STREAM_PROBES:{deployment.model_id}")

        now = datetime.now(timezone.utc)
        for workflow in WORKFLOWS:
            target = flashx if workflow == "EXTRACTION_AI" else flash
            route = session.get(LLMWorkflowRoute, workflow)
            if route is None:
                session.add(LLMWorkflowRoute(workflow=workflow, deployment_id=target.id, updated_at=now))
            else:
                route.deployment_id = target.id
                route.updated_at = now
        session.flush()
        for old in session.scalars(select(LLMProviderConfig).where(LLMProviderConfig.provider_type.in_(OLD_PROVIDERS))):
            old.enabled = False
            old.is_default = False
            old.updated_at = now
            for dep in session.scalars(select(LLMModelDeployment).where(LLMModelDeployment.provider_config_id == old.id)):
                dep.enabled = False
                if dep.archived_at is None:
                    dep.archived_at = now
                dep.updated_at = now
        session.commit()
        report["applied"] = True
        report["legacy_provider_config_rows_preserved"] = True
        report["legacy_run_history_preserved"] = True
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        session.rollback()
        print(json.dumps({"applied": False, "blocked": str(exc)}, ensure_ascii=False))
        return 2
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
