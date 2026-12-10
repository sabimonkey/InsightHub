from app.services.extraction.enums import ExtractionStatus
from app.services.extraction.types import ExtractedBlock, ExtractionPayload
from app.services.extraction.url_acquirer import acquire_url


def _payload() -> ExtractionPayload:
    return ExtractionPayload(
        extractor_type="WEB",
        extractor_version="crawl4ai-0.9.5",
        title="Fixture",
        blocks=[ExtractedBlock("PARAGRAPH", "Extracted page content")],
        metadata={"acquisition_mode": "CRAWL4AI"},
        status=ExtractionStatus.SUCCEEDED.value,
    )


def test_generic_url_routes_only_to_crawl4ai(monkeypatch, tmp_path):
    from app.services.extraction import crawl4ai_acquirer

    calls = []

    def fake_crawl(url, **kwargs):
        calls.append((url, kwargs))
        return _payload()

    monkeypatch.setattr(crawl4ai_acquirer, "extract_web_with_crawl4ai", fake_crawl)
    resolver = lambda host: ["93.184.216.34"]
    payload = acquire_url(
        "https://example.test/article",
        timeout=3,
        max_bytes=4096,
        resolver=resolver,
        data_root=tmp_path,
    )

    assert payload.status == "SUCCEEDED"
    assert payload.metadata["acquisition_mode"] == "CRAWL4AI"
    assert calls == [(
        "https://example.test/article",
        {"timeout": 3, "max_bytes": 4096, "resolver": resolver, "data_root": tmp_path},
    )]


def test_generic_url_has_no_second_http_or_browser_fallback(monkeypatch, tmp_path):
    from app.services.extraction import crawl4ai_acquirer

    calls = []
    monkeypatch.setattr(
        crawl4ai_acquirer,
        "extract_web_with_crawl4ai",
        lambda *_args, **_kwargs: calls.append("crawl4ai") or _payload(),
    )
    payload = acquire_url(
        "https://example.test/page",
        timeout=2,
        max_bytes=1024,
        data_root=tmp_path,
    )

    assert calls == ["crawl4ai"]
    assert payload.metadata["acquisition_mode"] == "CRAWL4AI"
