"""Helpers for llm routing tests — isolated from user provider enabled state."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.analysis import LLMModelDeployment, LLMProviderConfig
from app.services.llm.deployments import sync_deployments
from app.services.llm.registry import sync_provider_rows


def ensure_deployment_enabled(session: Session, settings: Settings, provider_type: str) -> LLMModelDeployment:
    """Enable provider + first deployment for tests that must route to this type."""
    sync_provider_rows(session, settings)
    provider = session.scalar(select(LLMProviderConfig).where(LLMProviderConfig.provider_type == provider_type))
    if provider is None:
        raise AssertionError(f"missing provider {provider_type}")
    provider.enabled = True
    session.flush()
    sync_deployments(session, settings)
    deployment = session.scalar(
        select(LLMModelDeployment)
        .where(LLMModelDeployment.provider_config_id == provider.id, LLMModelDeployment.archived_at.is_(None))
        .order_by(LLMModelDeployment.created_at.asc())
    )
    if deployment is None:
        now = datetime.now(timezone.utc)
        model_id = (provider.model or getattr(settings, "deepseek_model", "") or "test-model").strip() or "test-model"
        deployment = LLMModelDeployment(
            id=uuid.uuid4(),
            provider_config_id=provider.id,
            display_name=model_id,
            model_id=model_id,
            enabled=True,
            capabilities_json={
                "supports_json_schema": False,
                "supports_json_object": True,
                "supports_streaming": True,
            },
            created_at=now,
            updated_at=now,
        )
        session.add(deployment)
        session.flush()
    caps = dict(deployment.capabilities_json or {})
    if not caps.get("supports_json_schema") and not caps.get("supports_json_object"):
        caps["supports_json_object"] = True
        deployment.capabilities_json = caps
    deployment.enabled = True
    session.commit()
    return deployment


def ensure_deployment_disabled(session: Session, settings: Settings, provider_type: str) -> LLMModelDeployment:
    sync_provider_rows(session, settings)
    provider = session.scalar(select(LLMProviderConfig).where(LLMProviderConfig.provider_type == provider_type))
    assert provider is not None
    provider.enabled = True
    session.flush()
    sync_deployments(session, settings)
    deployment = session.scalar(
        select(LLMModelDeployment)
        .where(LLMModelDeployment.provider_config_id == provider.id, LLMModelDeployment.archived_at.is_(None))
        .order_by(LLMModelDeployment.created_at.asc())
    )
    if deployment is None:
        deployment = ensure_deployment_enabled(session, settings, provider_type)
    deployment.enabled = False
    session.commit()
    return deployment
