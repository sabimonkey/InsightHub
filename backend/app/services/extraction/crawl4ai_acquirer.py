"""Single generic HTML acquisition adapter backed by Crawl4AI."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import httpx

from app.services.extraction.egress_proxy import CrawlEgressProxy
from app.services.extraction.enums import ExtractionStatus
from app.services.extraction.markdown_extractor import extract_markdown
from app.services.extraction.ssrf import SsrfError, assert_public_http_url
from app.services.extraction.types import ExtractionPayload


def extract_web_with_crawl4ai(
    url: str,
    *,
    timeout: float,
    max_bytes: int,
    resolver=None,
    data_root: Path,
) -> ExtractionPayload:
    try:
        assert_public_http_url(url, resolver)
        return asyncio.run(_crawl(url, timeout, max_bytes, resolver, data_root))
    except SsrfError as exc:
        return _failed(exc.code, exc.message, {"requested_url": url})
    except Exception as exc:
        return _failed("CRAWL4AI_FAILED", f"Crawl4AI 采集失败（{type(exc).__name__}）。", {"requested_url": url})


async def _crawl(url: str, timeout: float, max_bytes: int, resolver, data_root: Path) -> ExtractionPayload:
    data_root.mkdir(parents=True, exist_ok=True)
    # Crawl4AI initializes its local metadata/cache DB during import. Keep it on
    # InsightHub's configured derived-data volume rather than the user's home.
    crawl_state_dir = (data_root / ".crawl4ai").resolve()
    crawl_state_dir.mkdir(parents=True, exist_ok=True)
    os.environ["CRAWL4_AI_BASE_DIRECTORY"] = str(crawl_state_dir)

    from crawl4ai import AsyncWebCrawler, BrowserConfig, CacheMode, CrawlerRunConfig
    from crawl4ai.markdown_generation_strategy import DefaultMarkdownGenerator

    proxy = CrawlEgressProxy(max_bytes=max_bytes, timeout_seconds=timeout, resolver=resolver)
    try:
        robot_allowed, robot_status = await _robots_allowed(url, proxy.server, timeout)
        if not robot_allowed:
            return _failed(
                "ROBOTS_DISALLOWED" if robot_status == "DISALLOWED" else "ROBOTS_UNAVAILABLE",
                "robots.txt 不允许采集该页面。" if robot_status == "DISALLOWED" else "无法通过安全出口确认 robots.txt 策略。",
                {"requested_url": url, "robots_status": robot_status},
            )

        blocked: list[str] = []
        browser = BrowserConfig(
            browser_type="chromium",
            headless=True,
            use_persistent_context=False,
            user_data_dir=None,
            storage_state=None,
            cookies=None,
            accept_downloads=False,
            ignore_https_errors=False,
            enable_stealth=False,
            proxy_config={"server": proxy.server},
            # Chromium otherwise bypasses loopback proxies, may use QUIC or
            # resolve a target directly if it tries proxy fallback. All target
            # DNS and sockets must go through the pinned Python proxy.
            extra_args=[
                "--proxy-bypass-list=<-loopback>",
                "--disable-quic",
                "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
                "--disable-features=ServiceWorker",
            ],
        )
        config = CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS,
            page_timeout=max(1000, int(timeout * 1000)),
            wait_until="domcontentloaded",
            check_robots_txt=False,
            markdown_generator=DefaultMarkdownGenerator(options={"citations": False}),
            word_count_threshold=1,
        )
        async with AsyncWebCrawler(config=browser, verbose=False) as crawler:
            async def on_page_context_created(page, context, **_kwargs):
                await context.route("**/*", lambda route: filter_crawl_request(route, blocked, resolver))
                return page

            crawler.crawler_strategy.set_hook("on_page_context_created", on_page_context_created)
            result = await crawler.arun(url, config=config)
        if not result.success:
            return _failed(
                "WEB_FETCH_FAILED",
                result.error_message or "Crawl4AI 未能获取页面。",
                {"requested_url": url, "status_code": result.status_code, "blocked_request_count": len(blocked)},
            )
        final_url = result.url or url
        assert_public_http_url(final_url, resolver)
        markdown = result.markdown
        if isinstance(markdown, str):
            raw_markdown = markdown
        elif markdown is not None:
            raw_markdown = getattr(markdown, "raw_markdown", "") or ""
        else:
            raw_markdown = ""
        if not raw_markdown.strip():
            return _failed(
                "WEB_CONTENT_EMPTY",
                "Crawl4AI 获取了页面，但没有生成可用正文。",
                {"requested_url": url, "final_url": final_url, "status_code": result.status_code},
            )
        payload = extract_markdown(raw_markdown)
        links = _links_from_result(result.links, final_url, raw_markdown)
        page_metadata = result.metadata if isinstance(result.metadata, dict) else {}
        payload.extractor_type = "WEB"
        payload.extractor_version = "crawl4ai-0.9.5"
        payload.title = page_metadata.get("title") or payload.title
        for key in ("description", "author", "publisher", "canonical_url", "og_url", "og:image", "og_image", "twitter:image", "twitter_image", "twitter:image:src"):
            value = page_metadata.get(key)
            if isinstance(value, str) and value.strip():
                payload.metadata[key] = value.strip()
        from app.services.extraction.preview_image import resolve_preview_url

        for key in ("preview_image_url", "og_image", "og:image", "twitter_image", "twitter:image", "twitter:image:src"):
            preview = resolve_preview_url(payload.metadata.get(key), final_url)
            if preview:
                payload.metadata["preview_image_url"] = preview
                payload.metadata["preview_image_reason"] = f"Crawl4AI:{key}"
                break
        payload.metadata.update({
            "requested_url": url,
            "final_url": final_url,
            "acquisition_mode": "CRAWL4AI",
            "status_code": result.status_code,
            "source_links": links,
            "content_completeness": "full_page_markdown",
            "blocked_request_count": len(blocked),
            "untrusted_content": True,
        })
        if len(raw_markdown.encode("utf-8")) > max_bytes:
            return _failed("WEB_RESPONSE_TOO_LARGE", "页面正文超过允许大小。", payload.metadata)
        payload.status = ExtractionStatus.SUCCEEDED.value
        return payload
    finally:
        proxy.close()


async def _robots_allowed(url: str, proxy_server: str, timeout: float) -> tuple[bool, str]:
    parts = urlsplit(url)
    robots_url = urlunsplit((parts.scheme, parts.netloc, "/robots.txt", "", ""))
    try:
        async with httpx.AsyncClient(proxy=proxy_server, timeout=timeout, follow_redirects=True, trust_env=False) as client:
            response = await client.get(robots_url, headers={"User-Agent": "InsightHub"})
    except httpx.HTTPError:
        return False, "UNAVAILABLE"
    if response.status_code == 404:
        return True, "NOT_FOUND"
    if response.status_code != 200:
        return False, f"HTTP_{response.status_code}"
    parser = RobotFileParser()
    parser.set_url(robots_url)
    parser.parse(response.text.splitlines())
    if not parser.can_fetch("InsightHub", url):
        return False, "DISALLOWED"
    return True, "ALLOWED"


def _links_from_result(result_links: object, final_url: str, markdown: str) -> list[dict]:
    if not isinstance(result_links, dict):
        return []
    links: list[dict] = []
    for group in ("internal", "external"):
        entries = result_links.get(group)
        if not isinstance(entries, list):
            continue
        for item in entries[:200]:
            if not isinstance(item, dict) or not isinstance(item.get("href"), str):
                continue
            candidate = urljoin(final_url, item["href"])
            parts = urlsplit(candidate)
            try:
                port = parts.port
            except ValueError:
                continue
            if (
                parts.scheme not in {"http", "https"}
                or not parts.hostname
                or parts.username is not None
                or parts.password is not None
                or port not in (None, 80 if parts.scheme == "http" else 443)
            ):
                continue
            anchor = item.get("text") if isinstance(item.get("text"), str) else ""
            context_line = next((line for line in markdown.splitlines() if anchor and anchor in line), "")
            links.append({
                "original_url": item["href"],
                "resolved_url": candidate,
                "anchor_text": anchor,
                "context_excerpt": (context_line or anchor)[:500],
                "provenance": "CRAWL4AI_LINKS",
                "link_scope": group.upper(),
            })
            if len(links) >= 200:
                return links
    return links


def _failed(code: str, message: str, metadata: dict) -> ExtractionPayload:
    return ExtractionPayload(
        extractor_type="WEB",
        extractor_version="crawl4ai-0.9.5",
        title=None,
        blocks=[],
        metadata=metadata,
        status=ExtractionStatus.FAILED.value,
        error_code=code,
        error_message=message,
    )


async def filter_crawl_request(route, blocked: list[str], resolver=None) -> None:
    """Validate every Chromium request before it can reach the egress proxy."""
    request = route.request
    try:
        parts = urlsplit(request.url)
        if parts.scheme in {"about", "blob", "data"}:
            await route.continue_()
            return
        assert_public_http_url(request.url, resolver)
        if parts.port not in (None, 80 if parts.scheme == "http" else 443):
            raise SsrfError("网页请求端口不允许。")
        if request.resource_type == "websocket" or request.method not in {"GET", "HEAD", "OPTIONS"}:
            raise SsrfError("网页请求类型不允许。")
    except (SsrfError, ValueError):
        blocked.append(request.url)
        await route.abort()
        return
    await route.continue_()
