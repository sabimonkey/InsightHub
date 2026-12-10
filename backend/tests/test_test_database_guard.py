import os

import pytest

from app.core.test_database import assert_isolated_test_database_url, require_isolated_test_database


def test_rejects_missing_url():
    with pytest.raises(RuntimeError, match="TEST_DATABASE_URL is required"):
        assert_isolated_test_database_url("")


def test_rejects_operator_database_name():
    with pytest.raises(RuntimeError, match="ends with _test"):
        assert_isolated_test_database_url("postgresql+psycopg://insighthub:x@127.0.0.1:25432/insighthub")


def test_rejects_operator_port():
    with pytest.raises(RuntimeError, match="port 5434"):
        assert_isolated_test_database_url("postgresql+psycopg://insighthub_test:x@127.0.0.1:5434/insighthub_test")


def test_accepts_isolated_test_url():
    url = "postgresql+psycopg://insighthub_test:pytest-only-not-a-secret@127.0.0.1:25432/insighthub_test"
    assert assert_isolated_test_database_url(url) == url


def test_require_overwrites_database_url(monkeypatch):
    url = "postgresql+psycopg://insighthub_test:pytest-only-not-a-secret@127.0.0.1:25432/insighthub_test"
    monkeypatch.setenv("TEST_DATABASE_URL", url)
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://insighthub:secret@127.0.0.1:5434/insighthub")
    assert require_isolated_test_database() == url
    assert os.environ["DATABASE_URL"] == url
