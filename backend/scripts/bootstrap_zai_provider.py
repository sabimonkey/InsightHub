"""Idempotently create the official ZAI provider and Flash deployments; no API calls."""

from __future__ import annotations

import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.models.analysis import LLMModelDeployment, LLMProviderConfig
from app.services.llm.credential_resolver import resolve_api_key
from app.services.llm.deployments import zai_capabilities

PROVIDER_TYPE = "ZAI"
BASE_URL = "https://open.bigmodel.cn/api/paas/v4"
MODELS = ("glm-5.3-flash", "glm-5.3-flashx")


def main() -> int:
    settings = get_settings()
    session = get_sessionmaker()()
    try:
        now = datetime.now(timezone.utc)
        provider = session.scalar(select(LLMProviderConfig).where(LLMProviderConfig.provider_type == PROVIDER_TYPE))
        if provider is None:
            provider = LLMProviderConfig(
                id=uuid.uuid4(), name="智谱 GLM", provider_type=PROVIDER_TYPE,
                base_url=BASE_URL, model=MODELS[0], is_local=False, enabled=True,
                api_key_env="ZAI_API_KEY", capabilities_json={}, is_default=False,
                created_at=now, updated_at=now,
            )
            session.add(provider)
            session.flush()
        elif provider.base_url != BASE_URL or provider.api_key_env != "ZAI_API_KEY":
            raise RuntimeError("EXISTING_ZAI_PROVIDER_CONFIG_MISMATCH")
        else:
            provider.name = "智谱 GLM"

        for model in MODELS:
            active = session.scalar(select(LLMModelDeployment).where(
                LLMModelDeployment.provider_config_id == provider.id,
                LLMModelDeployment.model_id == model,
                LLMModelDeployment.archived_at.is_(None),
            ))
            if active is None:
                session.add(LLMModelDeployment(
                    id=uuid.uuid4(), provider_config_id=provider.id,
                    display_name="GLM-5.3-FlashX" if model.endswith("flashx") else "GLM-5.3-Flash",
                    model_id=model, enabled=False, capabilities_json=zai_capabilities(),
                    created_at=now, updated_at=now,
                ))
        session.commit()
        print(json.dumps({
            "provider_type": provider.provider_type,
            "base_url": provider.base_url,
            "credential_configured": bool(resolve_api_key(PROVIDER_TYPE, "ZAI_API_KEY", settings, session).value),
            "deployments": list(MODELS),
            "routes_changed": False,
            "api_calls": 0,
        }, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        session.rollback()
        print(json.dumps({"created": False, "error": str(exc)}, ensure_ascii=False))
        return 2
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
