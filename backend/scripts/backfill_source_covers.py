"""Backfill preview image metadata from original URLs (controlled, no re-analysis)."""

from __future__ import annotations

import argparse
import uuid

from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.models.extraction import ExtractedDocument
from app.models.source_item import SourceItem
from app.services.extraction.preview_image import resolve_preview_url
from app.services.extraction.url_acquirer import acquire_url
from app.services.library_preview import preview_image_from_document
from app.services.system_scope import USER_SCOPE


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill library cover metadata from source URLs.")
    parser.add_argument("--dry-run", action="store_true", help="Report changes without writing.")
    parser.add_argument("--limit", type=int, default=20, help="Max sources to process.")
    parser.add_argument("--source-id", type=str, default=None, help="Single source UUID.")
    args = parser.parse_args()

    session = get_sessionmaker()()
    settings = get_settings()
    try:
        query = select(SourceItem).where(SourceItem.system_scope == USER_SCOPE).order_by(SourceItem.created_at.desc())
        if args.source_id:
            query = query.where(SourceItem.id == uuid.UUID(args.source_id))
        sources = list(session.scalars(query.limit(max(1, args.limit))).all())
        updated = 0
        for source in sources:
            doc = session.scalar(
                select(ExtractedDocument)
                .where(ExtractedDocument.source_item_id == source.id)
                .order_by(ExtractedDocument.created_at.desc())
            )
            if doc is None:
                print(f"skip {source.id} no document")
                continue
            if preview_image_from_document(doc):
                print(f"skip {source.id} already has preview")
                continue
            url = source.canonical_url or source.original_url
            if not url or source.source_type not in {"URL", "X", "GITHUB"}:
                print(f"skip {source.id} no fetchable url type={source.source_type}")
                continue
            fetched = acquire_url(
                url,
                timeout=15,
                max_bytes=800_000,
                data_root=settings.extracted_storage_path().parent,
            )
            if fetched.error_code or not fetched.blocks:
                print(f"skip {source.id} fetch failed {fetched.error_code}")
                continue
            page_url = str(fetched.metadata.get("final_url") or url)
            merged = dict(doc.metadata_json or {})
            for key in ("preview_image_url", "og_image", "og:image", "twitter_image", "twitter:image", "twitter:image:src"):
                candidate = resolve_preview_url(fetched.metadata.get(key), page_url)
                if candidate:
                    merged["preview_image_url"] = candidate
                    merged["preview_image_reason"] = f"Crawl4AI:{key}"
                    merged["og_image"] = candidate
                    break
            if not merged.get("preview_image_url"):
                merged["preview_image_missing"] = True
                print(f"none {source.id} no preview in html")
                if args.dry_run:
                    continue
            else:
                print(f"found {source.id} {merged.get('preview_image_url')}")
            if args.dry_run:
                continue
            doc.metadata_json = merged
            session.add(doc)
            updated += 1
        if not args.dry_run and updated:
            session.commit()
        print(f"updated={updated} dry_run={args.dry_run}")
    finally:
        session.close()


if __name__ == "__main__":
    main()
