"""Refuse operator-database URLs for automated tests and verify.ps1."""

from __future__ import annotations

import os
from urllib.parse import urlparse

OPERATOR_POSTGRES_PORTS = {"5434", "15434"}
FORBIDDEN_DB_NAMES = {"", "postgres", "insighthub", "template0", "template1"}


def parse_database_name(url: str) -> str:
    parsed = urlparse(url.replace("postgresql+psycopg://", "postgresql://", 1))
    return (parsed.path or "").lstrip("/").split("?")[0]


def parse_database_port(url: str) -> str:
    parsed = urlparse(url.replace("postgresql+psycopg://", "postgresql://", 1))
    if parsed.port:
        return str(parsed.port)
    return "5432"


def assert_isolated_test_database_url(url: str) -> str:
    cleaned = (url or "").strip()
    if not cleaned:
        raise RuntimeError(
            "TEST_DATABASE_URL is required. Automated tests and verify.ps1 refuse "
            "DATABASE_URL from .env and will not migrate the operator database."
        )
    name = parse_database_name(cleaned)
    if name.lower() in FORBIDDEN_DB_NAMES or not name.lower().endswith("_test"):
        raise RuntimeError(
            f"Refusing database name {name!r}. Tests only run against an isolated "
            "name that ends with _test."
        )
    port = parse_database_port(cleaned)
    if port in OPERATOR_POSTGRES_PORTS:
        raise RuntimeError(
            f"Refusing PostgreSQL port {port}. Tests must use the isolated "
            "compose.test.yaml instance, not the operator database."
        )
    return cleaned


def require_isolated_test_database() -> str:
    url = assert_isolated_test_database_url(os.environ.get("TEST_DATABASE_URL", ""))
    os.environ["DATABASE_URL"] = url
    os.environ["INSIGHTHUB_SYSTEM_SCOPE"] = "AUTOMATION_TEST"
    try:
        from app.core.config import get_settings
        from app.db.session import get_engine, get_sessionmaker

        get_settings.cache_clear()
        get_engine.cache_clear()
        get_sessionmaker.cache_clear()
    except Exception:
        pass
    return url
