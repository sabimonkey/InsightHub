"""Construct ExtractionService with shared settings wiring."""

from sqlalchemy.orm import Session

from app.core.config import Settings
from typing import TYPE_CHECKING

from app.services.extraction.zai_file_parser import ZaiFileParser

if TYPE_CHECKING:
    from app.services.extraction.service import ExtractionService


def build_extraction_service(
    session: Session,
    settings: Settings,
    *,
    inline: bool | None = None,
    enqueue=None,
    http_client=None,
    resolver=None,
    suppress_auto_analysis: bool = False,
):
    from app.services.extraction.service import ExtractionService

    file_parser = None
    if settings.zai_file_parser_enabled:
        from app.services.llm.credential_resolver import resolve_api_key

        key = resolve_api_key("ZAI", "ZAI_API_KEY", settings, session).value
        file_parser = ZaiFileParser(api_key=key) if key else None
    return ExtractionService(
        session,
        settings.raw_storage_path(),
        settings.extracted_storage_path(),
        inline=inline if inline is not None else settings.extraction_inline,
        chunk_max_chars=settings.chunk_max_chars,
        chunk_overlap_chars=settings.chunk_overlap_chars,
        max_pdf_pages=settings.max_pdf_pages,
        web_timeout=settings.web_fetch_timeout_seconds,
        web_max_bytes=settings.web_fetch_max_bytes,
        enqueue=enqueue,
        http_client=http_client,
        resolver=resolver,
        zai_file_parser=file_parser,
        zai_file_parser_enabled=settings.zai_file_parser_enabled,
        suppress_auto_analysis=suppress_auto_analysis,
)
