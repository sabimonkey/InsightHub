from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.test_database import require_isolated_test_database

require_isolated_test_database()

from app.core.config import get_settings  # noqa: E402
from app.db.session import get_db, get_engine, get_sessionmaker  # noqa: E402
from app.main import app  # noqa: E402
from app.services.ingestion.service import IngestionService  # noqa: E402

get_settings.cache_clear()
get_engine.cache_clear()
get_sessionmaker.cache_clear()


@pytest.fixture(autouse=True)
def isolate_local_providers(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("EMBEDDING_ENABLE_FAKE", "false")
    monkeypatch.setenv("LOCAL_EMBEDDING_BASE_URL", "")
    monkeypatch.setenv("LOCAL_EMBEDDING_MODEL", "")
    monkeypatch.setenv("GENERIC_EMBEDDING_BASE_URL", "")
    monkeypatch.setenv("GENERIC_EMBEDDING_MODEL", "")
    monkeypatch.setenv("GENERIC_EMBEDDING_API_KEY", "")
    monkeypatch.setenv("SILICONFLOW_EMBEDDING_BASE_URL", "")
    monkeypatch.setenv("SILICONFLOW_EMBEDDING_MODEL", "")
    monkeypatch.setenv("SILICONFLOW_EMBEDDING_API_KEY", "")
    monkeypatch.setenv("LLM_ENABLE_FAKE", "false")
    monkeypatch.setenv("LLM_TEST_LEGACY_PROVIDERS", "true")
    monkeypatch.setenv("LLM_DEFAULT_PROVIDER", "")
    monkeypatch.setenv("INSIGHTHUB_SYSTEM_SCOPE", "AUTOMATION_TEST")
    monkeypatch.setenv("LMSTUDIO_MODEL", "")
    monkeypatch.setenv("PIPELINE_AUTO_ANALYSIS_ENABLED", "false")
    monkeypatch.setenv("COVER_AUTO_ENABLED", "false")
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    for name in (
        "ZAI_API_KEY",
        "DEEPSEEK_API_KEY",
        "SILICONFLOW_API_KEY",
        "GENERIC_LLM_API_KEY",
        "MINIMAX_API_KEY",
        "POSTGRES_PASSWORD",
    ):
        monkeypatch.setenv(name, "")
    monkeypatch.setenv("INSIGHTHUB_REQUIRE_TEST_DATABASE", "1")
    if os.environ.get("TEST_REDIS_URL"):
        monkeypatch.setenv("REDIS_URL", os.environ["TEST_REDIS_URL"])
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> None:
    os.environ["INSIGHTHUB_REQUIRE_TEST_DATABASE"] = "1"
    require_isolated_test_database()
    repo = Path(__file__).resolve().parents[2]
    subprocess.check_call(
        [sys.executable, str(repo / "scripts" / "bootstrap_release_db.py")],
        cwd=str(repo / "backend"),
        env=os.environ.copy(),
    )


@pytest.fixture
def db_session() -> Iterator[Session]:
    connection = get_engine().connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def raw_root(tmp_path: Path) -> Path:
    root = tmp_path / "raw"
    root.mkdir()
    return root


@pytest.fixture
def client(db_session: Session, raw_root: Path) -> Iterator[TestClient]:
    from app.api.deps import get_extraction_service, get_ingestion_service

    class _SkipExtraction:
        def schedule(self, *_args, **_kwargs):
            return None

        def current_view(self, *_args, **_kwargs):
            return None, None, []

    def override_service() -> Iterator[IngestionService]:
        yield IngestionService(db_session, raw_root, max_upload_size_bytes=1024)

    def override_extraction() -> Iterator[_SkipExtraction]:
        yield _SkipExtraction()

    def override_db() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_ingestion_service] = override_service
    app.dependency_overrides[get_extraction_service] = override_extraction
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
