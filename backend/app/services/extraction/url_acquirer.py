"""Route public X posts to FxEmbed and all other URLs to Crawl4AI."""

from __future__ import annotations

import httpx
from pathlib import Path

from app.services.extraction.types import ExtractionPayload


def acquire_url(
    url: str,
    timeout: float,
    max_bytes: int,
    *,
    client: httpx.Client | None = None,
    resolver=None,
    data_root: Path | None = None,
) -> ExtractionPayload:
    from app.services.extraction.x_tweet import extract_x_tweet, is_x_status_url

    if is_x_status_url(url):
        x_payload = extract_x_tweet(url, timeout=timeout, client=client, resolver=resolver)
        if x_payload is None:
            return _failed("X_EXTRACTION_FAILED", "FxEmbed 未返回可用的推文结果。", {"requested_url": url})
        return x_payload

    from app.core.config import get_settings
    from app.services.extraction.crawl4ai_acquirer import extract_web_with_crawl4ai

    storage_root = data_root or get_settings().extracted_storage_path().parent
    return extract_web_with_crawl4ai(
        url,
        timeout=timeout,
        max_bytes=max_bytes,
        resolver=resolver,
        data_root=storage_root,
    )


def _failed(code: str, message: str, metadata: dict) -> ExtractionPayload:
    return ExtractionPayload(
        extractor_type="WEB",
        extractor_version="fxembed-v2",
        title=None,
        blocks=[],
        metadata=metadata,
        status="FAILED",
        error_code=code,
        error_message=message,
    )
