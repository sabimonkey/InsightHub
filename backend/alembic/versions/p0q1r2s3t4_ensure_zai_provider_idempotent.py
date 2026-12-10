"""Idempotently ensure a credential-free ZAI provider row exists.

Revision ID: p0q1r2s3t4
Revises: o1p2q3r4s5t6

Does not overwrite existing provider credentials, deployments, or workflow
routes. Fresh installs still use scripts/bootstrap_release_db.py before e7f8.
"""

from __future__ import annotations

import json
import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "p0q1r2s3t4"
down_revision: Union[str, Sequence[str], None] = "o1p2q3r4s5t6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ZAI_CAPS = {
    "supports_json_schema": False,
    "supports_json_object": True,
    "supports_streaming": True,
    "supports_multimodal": True,
    "supports_vision": True,
    "supports_reasoning": True,
    "context_window": 1_000_000,
    "max_output_tokens": 128_000,
    "timeout_seconds": 180,
}


def upgrade() -> None:
    conn = op.get_bind()
    existing = conn.execute(
        sa.text("SELECT id FROM llm_provider_configs WHERE provider_type = 'ZAI' LIMIT 1")
    ).mappings().first()
    if existing is not None:
        return
    provider_id = uuid.uuid4()
    conn.execute(
        sa.text(
            """
            INSERT INTO llm_provider_configs
            (id, name, provider_type, base_url, model, is_local, enabled, api_key_env,
             capabilities_json, is_default, created_at, updated_at)
            VALUES (:id, :name, 'ZAI', :base_url, :model, false, true, 'ZAI_API_KEY',
                    CAST(:caps AS jsonb), false, NOW(), NOW())
            """
        ),
        {
            "id": provider_id,
            "name": "智谱 GLM",
            "base_url": "https://open.bigmodel.cn/api/paas/v4",
            "model": "glm-5.3-flash",
            "caps": json.dumps(_ZAI_CAPS),
        },
    )
    has_deployment = conn.execute(
        sa.text("SELECT id FROM llm_model_deployments WHERE provider_config_id = :pid LIMIT 1"),
        {"pid": provider_id},
    ).mappings().first()
    if has_deployment is not None:
        return
    conn.execute(
        sa.text(
            """
            INSERT INTO llm_model_deployments
            (id, provider_config_id, display_name, model_id, enabled, capabilities_json, created_at, updated_at)
            VALUES (:id, :provider_config_id, :display_name, :model_id, true, CAST(:caps AS jsonb), NOW(), NOW())
            """
        ),
        {
            "id": uuid.uuid4(),
            "provider_config_id": provider_id,
            "display_name": "glm-5.3-flash",
            "model_id": "glm-5.3-flash",
            "caps": json.dumps(_ZAI_CAPS),
        },
    )


def downgrade() -> None:
    # Keep provider rows: they may hold operator-managed credentials.
    return
