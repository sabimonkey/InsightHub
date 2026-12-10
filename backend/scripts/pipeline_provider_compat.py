"""Deterministic ZAI GLM deployment compatibility audit (no paid calls)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.models.analysis import LLMModelDeployment, LLMProviderConfig
from app.services.analysis.schema import PROMPT_NAME, PROMPT_VERSION
from app.services.llm.capability_probe import workflow_eligibility
from app.services.llm.registry import endpoint_configured, provider_specs
from app.services.llm.routing import list_routes


def main() -> None:
    settings = get_settings()
    session = get_sessionmaker()()
    try:
        routes = {row["workflow"]: row for row in list_routes(session, settings)}
        specs = {s.provider_type: s for s in provider_specs(settings, session)}
        glm_row = session.scalar(
            select(LLMModelDeployment)
            .join(LLMProviderConfig, LLMProviderConfig.id == LLMModelDeployment.provider_config_id)
            .where(
                LLMProviderConfig.provider_type == "ZAI",
                LLMModelDeployment.model_id == "glm-5.3-flash",
                LLMModelDeployment.archived_at.is_(None),
            )
            .limit(1)
        )
        glm_audit = None
        if glm_row is not None:
            provider = session.get(LLMProviderConfig, glm_row.provider_config_id)
            spec = specs.get(provider.provider_type) if provider else None
            glm_audit = {
                "deployment_id": str(glm_row.id),
                "display_name": glm_row.display_name,
                "model_id": glm_row.model_id,
                "enabled": glm_row.enabled,
                "provider_configured": bool(spec and endpoint_configured(spec, settings, session)),
                "capabilities_json": glm_row.capabilities_json,
                "workflow_eligibility": workflow_eligibility(glm_row.capabilities_json),
            }

        configured = bool(glm_audit and glm_audit.get("provider_configured"))
        eligible = bool(glm_audit and glm_audit.get("workflow_eligibility", {}).get("ANALYSIS"))
        out = {
            "analysis_contract": {"prompt_name": PROMPT_NAME, "prompt_version": PROMPT_VERSION},
            "workflow_routes": routes,
            "glm_5_3_flash_deployment": glm_audit,
            "benchmark_status": "DETERMINISTIC_COMPATIBILITY_PASS" if configured and eligible else "DETERMINISTIC_COMPATIBILITY_INCOMPLETE",
            "real_provider_benchmark_status": "PENDING_USER_APPROVAL",
            "planned_real_pairs_max": 12,
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
    finally:
        session.close()


if __name__ == "__main__":
    main()
