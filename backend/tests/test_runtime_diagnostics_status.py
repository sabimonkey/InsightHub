from app.runtime import diagnostics
from app.runtime.classification import HealthState


def test_crawl4ai_status_reports_installed_version(monkeypatch):
    monkeypatch.setattr(diagnostics, "version", lambda name: "0.9.5")

    result = diagnostics.check_crawl4ai()

    assert result == {"state": HealthState.READY.value, "detail": "Crawl4AI 0.9.5 installed"}


def test_crawl4ai_status_reports_missing_package(monkeypatch):
    def missing(_name):
        raise diagnostics.PackageNotFoundError()

    monkeypatch.setattr(diagnostics, "version", missing)

    result = diagnostics.check_crawl4ai()

    assert result["state"] == HealthState.MISSING.value
