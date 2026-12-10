"""User-facing titles for sources."""

from __future__ import annotations

from urllib.parse import urlsplit
import re

from app.models.source_item import SourceItem


def library_topic_title(source, *, document_title=None, analysis_title=None, analysis_summary=None, plain_text=None, analysis_topics=None):
    """Prefer an analyzed topic; derive legacy titles without model calls or writes."""
    title = analysis_title.strip() if isinstance(analysis_title, str) else ""
    # Legacy analyses already contain topic phrases: use them instead of
    # presenting the beginning of a narrative summary as a headline.
    topics = [item.strip() for item in analysis_topics if isinstance(item, str) and item.strip()] if isinstance(analysis_topics, list) else []
    topics = [item for item in topics if not _looks_like_url(item) and " on X" not in item]
    limit = 28 if re.search(r"[\u4e00-\u9fff]", title) else 64
    if title and len(title) <= limit:
        return title
    if topics:
        topic = topics[0]
        if len(topic) < 8 and len(topics) > 1 and topics[1] not in topic:
            topic += " · " + topics[1]
        text = topic
    elif title:
        text = title
    elif isinstance(analysis_summary, str) and analysis_summary.strip() not in {"", "（无摘要）"}:
        text = analysis_summary
    else:
        text = document_title or source.display_name or ""
        low_quality = (
            re.search(r"(?: on X\b| / X$|https?://)", text, re.I)
            or re.search(r"\.(?:png|jpe?g|webp|pdf|docx?|txt|md)$", text, re.I)
            or text in {"X post", "用户补充的 X 原文"}
        )
        if low_quality:
            text = plain_text or ""
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"^(?:作者|该来源|该推文|来源帖子)(?:在.*?平台|在推文中|在\s*X\s*上)?(?:介绍了?|推荐|分享|指出|整理分享)", "", text)
    text = re.sub(r"^[#\s>*-]+", "", text)
    text = re.split(r"[\n。！？!?]", text.strip(), maxsplit=1)[0].strip()
    if not text:
        return "待提取资料主题"
    limit = 28 if re.search(r"[\u4e00-\u9fff]", text) else 64
    if len(text) <= limit:
        return text
    # Prefer a complete phrase to a mid-sentence cut.
    phrase = re.split(r"[：:，,（(]", text, maxsplit=1)[0].strip()
    if 8 <= len(phrase) <= limit:
        return phrase
    cut = text[:limit - 1].rstrip()
    if cut and cut[-1].isascii() and " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut + "…"


def library_source_identity(source, document):
    metadata = document.metadata_json if document and isinstance(document.metadata_json, dict) else {}
    author = metadata.get("author") or metadata.get("author_handle")
    author = author if isinstance(author, str) else None
    host = (urlsplit(source.canonical_url or source.original_url or "").hostname or "").lower()
    is_x = host in {"x.com", "www.x.com", "twitter.com", "www.twitter.com"}
    if is_x and not author:
        match = re.match(r"^(.*?) on X(?:\b|:)", document.title or "") if document else None
        author = match.group(1) if match else None
    return {"source_author": author, "source_platform": "X" if is_x else host or source.source_type}


def inbox_list_title(source: SourceItem, *, document_title: str | None = None, analysis_summary: str | None = None, max_len: int = 96) -> str:
    title = resolve_display_title(source, document_title=document_title, analysis_summary=None)
    if len(title) > max_len:
        return title[: max_len - 1] + "…"
    return title


def library_card_title(
    source: SourceItem,
    *,
    document_title: str | None = None,
    analysis_summary: str | None = None,
    max_len: int = 96,
) -> str:
    """Short card title for knowledge grid (no LLM)."""
    title = resolve_display_title(source, document_title=document_title, analysis_summary=analysis_summary)
    if len(title) <= max_len:
        return title
    cut = title[: max_len - 1]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip("，。,. ") + "…"


def resolve_display_title(source: SourceItem, *, document_title: str | None = None, analysis_summary: str | None = None) -> str:
    for candidate in (document_title, source.display_name if source.display_name and not _looks_like_url(source.display_name) else None):
        if candidate and candidate.strip():
            return candidate.strip()
    if analysis_summary and analysis_summary.strip():
        line = analysis_summary.strip().splitlines()[0]
        if len(line) > 120:
            return line[:117] + "…"
        return line
    if source.original_url or source.canonical_url:
        url = source.canonical_url or source.original_url or ""
        host = urlsplit(url).hostname or ""
        if host:
            return f"{host} · {source.source_type}"
    return source.display_name or source.source_type or "未命名资料"


def _looks_like_url(value: str) -> bool:
    stripped = value.strip().lower()
    return stripped.startswith("http://") or stripped.startswith("https://")
