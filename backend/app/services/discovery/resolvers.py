import json
import re
from pathlib import Path

from app.services.discovery.identifiers import IdentifierHit, SearchClues, build_search_clues, find_identifiers
from app.services.discovery.ranking import CandidateDraft, classify_host, from_search_result, merge_drafts
from app.services.discovery.search import SearchProvider, SearchResult, SearchUnavailable
from app.services.extraction.types import ExtractionPayload
from app.services.ingestion.errors import IngestionError
from app.services.ingestion.url_normalization import canonicalize_url

PRIMARY_HINTS = ("arxiv.org", "doi.org", "github.com", "pubmed.ncbi.nlm.nih.gov")
RESOLVER_VERSION = "discovery-v1"


def _draft_from_identifier(hit: IdentifierHit, source_text: str | None = None) -> CandidateDraft | None:
    try:
        _original, canonical = canonicalize_url(hit.url)
    except IngestionError:
        return None
    evidence = {"provenance": hit.provenance, "untrusted_content": True}
    if source_text:
        evidence["source_excerpt"] = source_text[:240]
    return CandidateDraft(
        url=hit.url,
        normalized_url=canonical,
        title=hit.title,
        author=hit.author,
        publisher=hit.publisher,
        candidate_type=hit.candidate_type,
        score=hit.score,
        confidence=min(hit.score, 0.99),
        match_reasons=[hit.reason],
        evidence=evidence,
    )


def _draft_from_url(url: str, provenance: str, reason: str, score: float, candidate_type: str, title: str | None, author: str | None, publisher: str | None) -> CandidateDraft | None:
    try:
        _original, canonical = canonicalize_url(url)
    except IngestionError:
        return None
    return CandidateDraft(
        url=url,
        normalized_url=canonical,
        title=title,
        author=author,
        publisher=publisher,
        candidate_type=candidate_type,
        score=score,
        confidence=min(score, 0.95),
        match_reasons=[reason],
        evidence={"provenance": provenance, "untrusted_content": True},
    )


def identifiers_from_text(text: str) -> list[CandidateDraft]:
    drafts = []
    for hit in find_identifiers(text):
        draft = _draft_from_identifier(hit, text)
        if draft is not None:
            drafts.append(draft)
    return drafts


class UrlSourceResolver:
    resolver_type = "URL"

    def __init__(
        self,
        search: SearchProvider,
        timeout: float,
        max_bytes: int,
        http_client=None,
        resolver=None,
        *,
        data_root: Path | None = None,
        acquirer=None,
    ) -> None:
        self.search = search
        self.timeout = timeout
        self.max_bytes = max_bytes
        self.http_client = http_client
        self.resolver = resolver
        self.data_root = data_root
        self.acquirer = acquirer

    def resolve(self, url: str) -> tuple[list[CandidateDraft], str, str | None, str | None]:
        from app.core.config import get_settings
        from app.services.extraction.url_acquirer import acquire_url

        fetched: ExtractionPayload = (self.acquirer or acquire_url)(
            url,
            self.timeout,
            self.max_bytes,
            client=self.http_client,
            resolver=self.resolver,
            data_root=self.data_root or get_settings().extracted_storage_path().parent,
        )
        if fetched.error_code in {"SSRF_BLOCKED", "BROWSER_SSRF_BLOCKED"}:
            return [], "url", fetched.error_code, fetched.error_message
        metadata = fetched.metadata or {}
        status = metadata.get("status_code") or metadata.get("http_status") or metadata.get("fxembed_http_status")
        access_error = None
        if status in {401, 403}:
            access_error = ("SOURCE_ACCESS_FAILED", fetched.error_message or f"HTTP {status}")
        elif fetched.error_code:
            access_error = (fetched.error_code, fetched.error_message)

        drafts: list[CandidateDraft] = []
        final_url = metadata.get("final_url")
        if final_url and final_url != url:
            draft = _draft_from_url(str(final_url), "REDIRECT", "采集器最终来源 URL", 0.55, "UNKNOWN", fetched.title, metadata.get("author"), None)
            if draft:
                drafts.append(draft)
        for key, provenance, reason, score in (
            ("canonical_url", "HTML_CANONICAL", "Crawl4AI canonical URL metadata", 0.8),
            ("og_url", "OG_URL", "Crawl4AI Open Graph URL metadata", 0.74),
        ):
            candidate_url = metadata.get(key)
            if isinstance(candidate_url, str):
                draft = _draft_from_url(candidate_url, provenance, reason, score, "ORIGINAL", fetched.title, metadata.get("author"), metadata.get("publisher"))
                if draft:
                    drafts.append(draft)

        body = "\n\n".join(block.content for block in fetched.blocks if block.content.strip())
        drafts.extend(identifiers_from_text(body))
        for link in metadata.get("source_links", []):
            if not isinstance(link, dict) or not isinstance(link.get("resolved_url"), str):
                continue
            candidate_url = link["resolved_url"]
            if not any(hint in candidate_url.lower() for hint in PRIMARY_HINTS):
                continue
            kind = classify_host(candidate_url)
            draft = _draft_from_url(
                candidate_url,
                "REFERENCED_LINK",
                "采集内容包含论文或项目主链接",
                0.86,
                kind if kind != "UNKNOWN" else "ORIGINAL",
                link.get("anchor_text") or None,
                None,
                None,
            )
            if draft:
                drafts.append(draft)

        strong = [item for item in drafts if item.evidence.get("provenance") in {"REDIRECT", "REFERENCED_LINK", "IDENTIFIER"}]
        summary = "采集内容中的来源链接" if strong else "采集内容 + 搜索"
        error_code = error_message = None
        if not strong:
            try:
                drafts.extend(_search_queries(self.search, [url], build_search_clues(body[:500] if body else url)))
            except SearchUnavailable as exc:
                error_code, error_message = exc.code, exc.message
                if access_error and not drafts:
                    error_code, error_message = access_error
        elif access_error and not drafts:
            error_code, error_message = access_error
        return merge_drafts(drafts), summary, error_code, error_message


class TextSourceResolver:
    resolver_type = "TEXT"

    def __init__(self, search: SearchProvider) -> None:
        self.search = search

    def resolve(self, text: str) -> tuple[list[CandidateDraft], str, str | None, str | None]:
        drafts = identifiers_from_text(text)
        clues = build_search_clues(text)
        if drafts:
            return merge_drafts(drafts), "identifier", None, None
        try:
            found = _search_queries(self.search, clues.queries, clues)
        except SearchUnavailable as exc:
            return [], "search", exc.code, exc.message
        return merge_drafts(found), "search:" + " | ".join(clues.queries), None, None


class ImageSourceResolver:
    resolver_type = "IMAGE"

    def __init__(self, search: SearchProvider) -> None:
        self.search = search

    def resolve(self, text: str) -> tuple[list[CandidateDraft], str, str | None, str | None]:
        return TextSourceResolver(self.search).resolve(text)


def _search_queries(search: SearchProvider, queries: list[str], clues: SearchClues) -> list[CandidateDraft]:
    drafts: list[CandidateDraft] = []
    last_error: SearchUnavailable | None = None
    for query in queries:
        if not query:
            continue
        try:
            results = search.search(query, limit=5)
        except SearchUnavailable as exc:
            last_error = exc
            continue
        for result in results:
            if _same_status_preferred(result, clues.text):
                result = SearchResult(
                    url=_canonical_status_url(result.url),
                    title=result.title,
                    snippet=result.snippet,
                    rank=result.rank,
                    provider=result.provider,
                )
            drafts.append(from_search_result(result, clues))
    if not drafts and last_error is not None:
        raise last_error
    return drafts


def _canonical_status_url(url: str) -> str:
    match = re.search(r"(?:x\.com|twitter\.com)/([A-Za-z0-9_]{1,15})/status/(\d+)", url, re.IGNORECASE)
    if not match:
        return url
    return f"https://x.com/{match.group(1)}/status/{match.group(2)}"


def _same_status_preferred(result: SearchResult, source_text: str) -> bool:
    source = re.search(r"/status/(\d+)", source_text or "")
    found = re.search(r"/status/(\d+)", result.url or "")
    return bool(source and found and source.group(1) == found.group(1))
