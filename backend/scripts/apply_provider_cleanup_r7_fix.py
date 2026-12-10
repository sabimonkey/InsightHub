"""Apply the keyless, reversible R7 provider cutover; no provider API calls."""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from redis import Redis
from rq import Queue
from sqlalchemy import func, inspect, select, Table, MetaData

from app.core.config import get_settings
from app.db.session import get_engine, get_sessionmaker
from app.models.analysis import (
    AnalysisRun,
    LLMModelDeployment,
    LLMProviderConfig,
    LLMProviderCredential,
    LLMWorkflowRoute,
)
from app.services.llm.credential_resolver import resolve_api_key

LEGACY = ("LOCAL_OPENAI_COMPATIBLE", "DEEPSEEK", "SILICONFLOW", "GENERIC_OPENAI_COMPATIBLE")
WORKFLOW_MODELS = {
    "EXTRACTION_AI": "glm-5.3-flashx",
    "ANALYSIS": "glm-5.3-flash",
    "ASK_PLANNER": "glm-5.3-flash",
    "ASK_ANSWER": "glm-5.3-flash",
    "BRIEF": "glm-5.3-flash",
}


def activity_counts(redis_url: str) -> dict[str, int]:
    redis = Redis.from_url(redis_url)
    result = {"queued": 0, "started": 0, "scheduled": 0}
    for queue in Queue.all(connection=redis):
        result["queued"] += queue.count
        result["started"] += len(queue.started_job_registry.get_job_ids())
        result["scheduled"] += len(queue.scheduled_job_registry.get_job_ids())
    return result


def incoming_provider_references(provider_id: uuid.UUID) -> dict[str, int]:
    engine = get_engine()
    inspector = inspect(engine)
    metadata = MetaData()
    refs: dict[str, int] = {}
    for table_name in inspector.get_table_names():
        for foreign_key in inspector.get_foreign_keys(table_name):
            if foreign_key.get("referred_table") != "llm_provider_configs":
                continue
            for column_name, target_name in zip(foreign_key.get("constrained_columns") or (), foreign_key.get("referred_columns") or ()):
                if target_name != "id":
                    continue
                table = Table(table_name, metadata, autoload_with=engine)
                with engine.connect() as connection:
                    count = connection.execute(select(func.count()).select_from(table).where(table.c[column_name] == provider_id)).scalar_one()
                if count:
                    refs[f"{table_name}.{column_name}"] = int(count)
    return refs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="commit migration; default is read-only preview")
    args = parser.parse_args()
    settings = get_settings()
    session = get_sessionmaker()()
    try:
        activity = activity_counts(settings.redis_url)
        active_runs = int(session.scalar(select(func.count()).select_from(AnalysisRun).where(AnalysisRun.status.in_(("PENDING", "RUNNING")))) or 0)
        providers = {row.provider_type: row for row in session.scalars(select(LLMProviderConfig))}
        zai = providers.get("ZAI")
        if zai is None:
            raise RuntimeError("ZAI_PROVIDER_NOT_BOOTSTRAPPED")
        deployments = list(session.scalars(select(LLMModelDeployment).where(LLMModelDeployment.provider_config_id == zai.id, LLMModelDeployment.archived_at.is_(None))))
        by_model = {item.model_id: item for item in deployments}
        if any(model not in by_model for model in WORKFLOW_MODELS.values()):
            raise RuntimeError("ZAI_FLASH_OR_FLASHX_DEPLOYMENT_MISSING")

        report = {
            "database": {"host": session.get_bind().url.host, "port": session.get_bind().url.port, "name": session.get_bind().url.database},
            "apply_requested": args.apply,
            "api_calls": 0,
            "zai_key_configured": bool(resolve_api_key("ZAI", "ZAI_API_KEY", settings, session).value),
            "activity": activity,
            "active_analysis_runs": active_runs,
            "route_targets": WORKFLOW_MODELS,
            "legacy": {},
        }
        for provider_type in LEGACY:
            row = providers.get(provider_type)
            if row is None:
                continue
            deps = list(session.scalars(select(LLMModelDeployment).where(LLMModelDeployment.provider_config_id == row.id)))
            report["legacy"][provider_type] = {
                "provider_id": str(row.id),
                "run_history": int(session.scalar(select(func.count()).select_from(AnalysisRun).where(AnalysisRun.provider_config_id == row.id)) or 0),
                "deployment_ids": [str(item.id) for item in deps],
                "routes": list(session.scalars(select(LLMWorkflowRoute.workflow).where(LLMWorkflowRoute.deployment_id.in_([item.id for item in deps])))) if deps else [],
                "incoming_references": incoming_provider_references(row.id),
                "vault_entry_present": session.get(LLMProviderCredential, provider_type) is not None,
            }

        if not args.apply:
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0
        if any(activity.values()) or active_runs:
            raise RuntimeError("QUEUE_OR_ANALYSIS_RUN_ACTIVE")

        now = datetime.now(timezone.utc)
        for workflow, model_id in WORKFLOW_MODELS.items():
            route = session.get(LLMWorkflowRoute, workflow)
            target = by_model[model_id]
            if route is None:
                session.add(LLMWorkflowRoute(workflow=workflow, deployment_id=target.id, updated_at=now))
            else:
                route.deployment_id = target.id
                route.updated_at = now
        session.flush()

        for deployment in by_model.values():
            deployment.enabled = False
            deployment.updated_at = now

        for provider_type in LEGACY:
            row = providers.get(provider_type)
            if row is None:
                continue
            row.enabled = False
            row.is_default = False
            row.updated_at = now
            for deployment in session.scalars(select(LLMModelDeployment).where(LLMModelDeployment.provider_config_id == row.id)):
                deployment.enabled = False
                deployment.archived_at = deployment.archived_at or now
                deployment.updated_at = now
            credential = session.get(LLMProviderCredential, provider_type)
            if credential is not None:
                session.delete(credential)

        generic = providers.get("GENERIC_OPENAI_COMPATIBLE")
        if generic is not None:
            refs = incoming_provider_references(generic.id)
            route_refs = list(session.scalars(select(LLMWorkflowRoute.workflow).join(LLMModelDeployment, LLMModelDeployment.id == LLMWorkflowRoute.deployment_id).where(LLMModelDeployment.provider_config_id == generic.id)))
            if refs or route_refs:
                raise RuntimeError(f"GENERIC_HAS_HISTORICAL_REFERENCES:{refs}:{route_refs}")
            session.delete(generic)

        zai.name = "智谱 GLM"
        zai.base_url = "https://open.bigmodel.cn/api/paas/v4"
        zai.api_key_env = "ZAI_API_KEY"
        zai.enabled = True
        zai.is_default = False
        zai.updated_at = now
        session.commit()
        report["applied"] = True
        report["generic_deleted"] = generic is not None
        report["legacy_history_preserved"] = True
        report["legacy_routes_cleared"] = True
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
