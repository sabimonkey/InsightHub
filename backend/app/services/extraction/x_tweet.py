"""X post acquisition through the single FxEmbed API v2 endpoint."""

from __future__ import annotations

import json
import re
from urllib.parse import urlsplit

import httpx

from app.services.extraction.enums import ChunkType
from app.services.extraction.egress_proxy import CrawlEgressProxy
from app.services.extraction.ssrf import assert_public_http_url
from app.services.extraction.types import ExtractedBlock, ExtractionPayload
from app.services.ingestion.url_normalization import X_HOSTS

STATUS_ID_RE = re.compile(r"/status/(\d+)(?:/|$|\?)", re.I)
META_CONTENT_RE = re.compile(
    r'<meta[^>]+(?:property|name)=["\'](?P<key>og:title|og:description|twitter:title|twitter:description)["\'][^>]+content=["\'](?P<value>[^"\']+)["\']',
    re.I,
)
TWEET_URL_ONLY_RE = re.compile(r"^https?://\S+$", re.I)
FXEMBED_API = "https://api.fxtwitter.com/2/status/{tweet_id}"
_MAX_API_BYTES = 1_000_000


def is_x_status_url(url: str) -> bool:
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    if host not in X_HOSTS and not host.endswith(".x.com") and not host.endswith(".twitter.com"):
        return False
    return STATUS_ID_RE.search(parts.path or "") is not None


def is_usable_tweet_text(text: str) -> bool:
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if len(cleaned) < 20:
        return False
    if TWEET_URL_ONLY_RE.fullmatch(cleaned):
        return False
    return True


def payload_from_x_meta_html(html: str, url: str, fetch_metadata: dict) -> ExtractionPayload | None:
    if not html:
        return None
    values: dict[str, str] = {}
    for match in META_CONTENT_RE.finditer(html):
        values[match.group("key").lower()] = match.group("value")
    description = values.get("og:description") or values.get("twitter:description")
    if not description or not is_usable_tweet_text(description):
        return None
    title = values.get("og:title") or values.get("twitter:title") or "X post"
    metadata = {**fetch_metadata, "requested_url": url, "acquisition_mode": "X_META", "untrusted_content": True}
    return ExtractionPayload(
        extractor_type="WEB",
        extractor_version="fxembed-v2",
        title=title[:200],
        blocks=[ExtractedBlock(ChunkType.PARAGRAPH.value, description.strip(), [], {"platform": "x", "content_kind": "x_page_meta"})],
        metadata={**metadata, "content_completeness": "metadata_only", "body_text_source": "x_page_meta_description"},
        status="PARTIAL",
        error_code="X_METADATA_ONLY",
        error_message="仅获取到 X 页面元数据文本，完整推文或关联文章正文未能公开提取。",
    )


def tweet_id_from_url(url: str) -> str | None:
    try:
        match = STATUS_ID_RE.search(urlsplit(url.strip()).path or "")
    except ValueError:
        return None
    return match.group(1) if match else None


def extract_x_tweet(
    url: str,
    *,
    timeout: float,
    client: httpx.Client | None,
    resolver=None,
) -> ExtractionPayload | None:
    """Fetch one public post from FxEmbed; deliberately has no fallback chain."""
    if not is_x_status_url(url):
        return None
    tweet_id = tweet_id_from_url(url)
    if not tweet_id:
        return None

    endpoint = assert_public_http_url(FXEMBED_API.format(tweet_id=tweet_id), resolver)
    owns = client is None
    proxy = CrawlEgressProxy(max_bytes=_MAX_API_BYTES, timeout_seconds=timeout, resolver=resolver) if owns else None
    http = client or httpx.Client(timeout=timeout, follow_redirects=False, proxy=proxy.server, trust_env=False)
    metadata: dict = {
        "requested_url": url,
        "acquisition_mode": "FXEMBED_V2",
        "tweet_id": tweet_id,
        "untrusted_content": True,
    }
    try:
        with http.stream("GET", endpoint, headers={"Accept": "application/json", "User-Agent": "InsightHub/1.0"}, follow_redirects=False) as response:
            metadata["fxembed_http_status"] = response.status_code
            if response.status_code in {401, 403}:
                return _failed("X_ACCESS_RESTRICTED", "FxEmbed 拒绝访问该推文。", metadata)
            if response.status_code == 404:
                return _failed("X_TWEET_NOT_FOUND", "推文不存在、已删除或不可公开访问。", metadata)
            if response.status_code == 429:
                metadata["retry_after"] = response.headers.get("retry-after")
                return _failed("X_RATE_LIMITED", "FxEmbed 请求频率受限，请稍后重试。", metadata)
            if response.status_code != 200:
                return _failed("X_PROVIDER_ERROR", f"FxEmbed 返回 HTTP {response.status_code}。", metadata)
            content_length = response.headers.get("content-length")
            if content_length and content_length.isdigit() and int(content_length) > _MAX_API_BYTES:
                return _failed("X_RESPONSE_TOO_LARGE", "FxEmbed 响应超过允许大小。", metadata)
            body_bytes = bytearray()
            for chunk in response.iter_bytes():
                body_bytes.extend(chunk)
                if len(body_bytes) > _MAX_API_BYTES:
                    return _failed("X_RESPONSE_TOO_LARGE", "FxEmbed 响应超过允许大小。", metadata)
        body = json.loads(body_bytes)
        if not isinstance(body, dict):
            return _failed("X_RESPONSE_INVALID", "FxEmbed 响应格式无效。", metadata)
        api_code = body.get("code")
        status = body.get("status")
        if api_code in {401, 403}:
            return _failed("X_ACCESS_RESTRICTED", "推文需要登录、受到限制或不可公开访问。", metadata)
        if api_code == 404:
            return _failed("X_TWEET_NOT_FOUND", "推文不存在、已删除或不可公开访问。", metadata)
        if api_code == 429:
            return _failed("X_RATE_LIMITED", "FxEmbed 请求频率受限，请稍后重试。", metadata)
        if api_code not in (None, 200):
            return _failed("X_PROVIDER_ERROR", f"FxEmbed API 返回状态码 {api_code}。", metadata)
        if isinstance(status, dict) and status.get("type") == "tombstone":
            return _failed("X_TWEET_NOT_FOUND", "推文不存在、已删除或不可公开访问。", metadata)
        if not isinstance(status, dict) or status.get("type") != "status":
            return _failed("X_RESPONSE_INVALID", "FxEmbed 响应中没有可用的推文对象。", metadata)

        raw_text = status.get("raw_text")
        raw_body = raw_text.get("text") if isinstance(raw_text, dict) else None
        text = status.get("text") if isinstance(status.get("text"), str) else raw_body
        if not isinstance(text, str) or not text.strip():
            return _failed("X_EXTRACTION_EMPTY", "FxEmbed 未返回推文正文。", metadata)
        author = status.get("author") if isinstance(status.get("author"), dict) else body.get("author")
        author_name = author.get("name") or author.get("screen_name") if isinstance(author, dict) else None
        created_at = status.get("created_at")
        article = status.get("article") if isinstance(status.get("article"), dict) else None
        article_blocks, article_links = _article_content(article)
        post_text = text.strip()
        blocks = [ExtractedBlock(ChunkType.PARAGRAPH.value, post_text, [], {"platform": "x", "author": author_name, "published_at": created_at})]
        blocks.extend(article_blocks)
        title = article.get("title") if article and isinstance(article.get("title"), str) else None
        title = title or (f"{author_name} on X" if author_name else "X post")
        metadata.update({
            "author": author_name,
            "author_handle": author.get("screen_name") if isinstance(author, dict) else None,
            "published_at": created_at,
            "final_url": status.get("url") or url,
            "source_links": [*_links_from_facets(raw_text, raw_body if isinstance(raw_body, str) else text), *article_links],
            "content_completeness": "x_article" if article_blocks else "x_post",
            "article_title": article.get("title") if article else None,
        })
        return ExtractionPayload(
            extractor_type="WEB",
            extractor_version="fxembed-v2",
            title=title,
            blocks=blocks,
            metadata=metadata,
            status="SUCCEEDED",
        )
    except httpx.TimeoutException:
        return _failed("WEB_TIMEOUT", "获取 X 推文超时。", metadata)
    except httpx.HTTPError as exc:
        metadata["provider_error"] = type(exc).__name__
        return _failed("X_PROVIDER_ERROR", "FxEmbed 请求失败。", metadata)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return _failed("X_RESPONSE_INVALID", "FxEmbed 返回的不是有效 JSON。", metadata)
    finally:
        if owns:
            http.close()
            proxy.close()


def _links_from_facets(raw_text: object, text: str) -> list[dict]:
    if not isinstance(raw_text, dict) or not isinstance(raw_text.get("facets"), list):
        return []
    links = []
    for facet in raw_text["facets"]:
        if not isinstance(facet, dict) or facet.get("type") != "url":
            continue
        original = facet.get("original")
        expanded = facet.get("replacement")
        resolved = expanded if isinstance(expanded, str) and expanded.startswith(("https://", "http://")) else original
        if not isinstance(resolved, str) or not resolved.startswith(("https://", "http://")):
            continue
        anchor = original if isinstance(original, str) else ""
        anchor_position = text.find(anchor) if anchor else -1
        excerpt = text[max(0, anchor_position - 500):anchor_position + len(anchor) + 200] if anchor_position >= 0 else text[:500]
        links.append({
            "original_url": original if isinstance(original, str) else resolved,
            "resolved_url": resolved,
            "anchor_text": facet.get("display") if isinstance(facet.get("display"), str) else anchor,
            "context_excerpt": excerpt.strip(),
            "provenance": "FXEMBED_RAW_TEXT_FACET",
        })
    return links


def _article_content(article: dict | None) -> tuple[list[ExtractedBlock], list[dict]]:
    content = article.get("content") if article else None
    if not isinstance(content, dict) or not isinstance(content.get("blocks"), list):
        return [], []
    entities = {
        str(item.get("key")): item.get("value")
        for item in content.get("entityMap", [])
        if isinstance(item, dict) and item.get("key") is not None
    } if isinstance(content.get("entityMap"), list) else {}
    blocks: list[ExtractedBlock] = []
    links: list[dict] = []
    for item in content["blocks"]:
        if not isinstance(item, dict):
            continue
        line = item.get("text")
        if not isinstance(line, str) or not line.strip():
            continue
        line = _apply_markdown_entities(line, item.get("entityRanges"), entities)
        block_type = str(item.get("type") or "unstyled")
        chunk_type = ChunkType.CODE.value if block_type == "code-block" else ChunkType.SECTION.value if block_type.startswith("header-") else ChunkType.PARAGRAPH.value
        heading = [line.strip()] if block_type.startswith("header-") else []
        blocks.append(ExtractedBlock(chunk_type, line.strip(), heading, {"platform": "x", "content_kind": "x_article", "article_block_type": block_type}))
        for match in re.finditer(r"\[([^\]]+)\]\((https?://[^)\s]+)\)|https?://[^\s)\]>]+", line):
            if match.group(2):
                label, candidate = match.group(1), match.group(2)
            else:
                label, candidate = match.group(0), match.group(0)
            links.append({
                "original_url": candidate,
                "resolved_url": candidate,
                "anchor_text": label,
                "context_excerpt": line[:500],
                "provenance": "FXEMBED_ARTICLE_CONTENT",
            })
    return blocks, links


def _apply_markdown_entities(line: str, ranges: object, entities: dict) -> str:
    if not isinstance(ranges, list):
        return line
    replacements = []
    for entry in ranges:
        if not isinstance(entry, dict):
            continue
        start = entry.get("offset")
        length = entry.get("length")
        value = entities.get(str(entry.get("key")))
        data = value.get("data") if isinstance(value, dict) else None
        markdown = data.get("markdown") if isinstance(data, dict) else None
        if isinstance(start, int) and isinstance(length, int) and isinstance(markdown, str) and markdown:
            replacements.append((start, start + length, markdown))
    for start, end, markdown in sorted(replacements, reverse=True):
        if 0 <= start <= end <= len(line):
            line = line[:start] + markdown + line[end:]
    return line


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
