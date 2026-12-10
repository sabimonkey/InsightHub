from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from urllib.parse import urlsplit

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.discovery import SourceRelation
from app.models.enums import ConfirmedBy, RelationType, SourceType
from app.models.extraction import ExtractedDocument, ExtractionRun
from app.models.linked_collection import LinkedCollectionRun
from app.models.source_item import SourceItem
from app.services.extraction.ssrf import SsrfError, assert_public_http_url
from app.services.ingestion.errors import IngestionError
from app.services.ingestion.service import IngestionService
from app.services.ingestion.url_normalization import canonicalize_url

POLICY_VERSION = "linked-collection-v1"
MAX_PAGES = 4
MAX_DEPTH = 2
MAX_CHILDREN_PER_PAGE = 3

_RECOMMEND = re.compile(r"\b(recommend(?:ed|s)?|check out|built this|open.?source|repository|repo|project)\b|推荐|开源|项目|仓库|代码", re.I)
_AUTHOR_PROJECT = re.compile(r"\b(?:i|we)\s+(?:ported|built|created|released|published|wrote|launched)\b|我(?:将|把|已)?(?:移植|开发|创建|发布|编写)", re.I)
_REFERENCE = re.compile(r"\b(reference|refer(?:s|red)? to|paper|study|doi|source)\b|引用|论文|研究|原文|来源", re.I)
_DOCS = re.compile(r"\b(documentation|docs|getting started|installation|usage|api reference)\b|文档|使用指南|安装指南|API 参考", re.I)


def decide_link(url: str, anchor: str, context: str, parent_url: str) -> dict:
    """Conservative deterministic link selection; the hostname alone never selects a URL."""
    evidence = " ".join(part.strip() for part in (anchor, context) if part and part.strip())[:1000]
    host = (urlsplit(url).hostname or "").lower()
    role = None
    score = 0
    reasons: list[str] = []
    if _RECOMMEND.search(evidence) or _AUTHOR_PROJECT.search(evidence):
        role = RelationType.RECOMMENDS.value
        score += 5
        reasons.append("明确的项目/推荐或作者创建语义")
    if _REFERENCE.search(evidence):
        role = RelationType.REFERENCES.value if role is None else role
        score += 4
        reasons.append("正文包含引用/来源语义")
    if _DOCS.search(evidence):
        role = RelationType.PROJECT_DOC.value
        score += 5
        reasons.append("明确的文档用途语义")
    if host in {"github.com", "www.github.com"} and role == RelationType.RECOMMENDS.value:
        score += 2
        reasons.append("推荐语义指向 GitHub 项目")
    if not role:
        reason = "链接上下文没有足够的关联证据"
    elif (urlsplit(url).hostname or "").lower() == (urlsplit(parent_url).hostname or "").lower() and role != RelationType.PROJECT_DOC.value:
        reason = "同域链接缺少独立资料价值"
        role = None
    else:
        reason = "; ".join(reasons)
    return {
        "url": url,
        "anchor_text": anchor[:300],
        "evidence": evidence,
        "role": role,
        "score": score,
        "selected": bool(role and score >= 5),
        "reason": reason,
    }


def ensure_linked_collection(session: Session, source: SourceItem, extraction: ExtractionRun) -> LinkedCollectionRun:
    row = session.scalar(
        select(LinkedCollectionRun).where(LinkedCollectionRun.root_extraction_run_id == extraction.id)
    )
    if row is not None:
        return row
    row = LinkedCollectionRun(
        id=uuid.uuid4(),
        root_source_id=source.id,
        root_extraction_run_id=extraction.id,
        status="PENDING" if extraction.status in {"SUCCEEDED", "PARTIAL"} else "FAILED",
        policy_version=POLICY_VERSION,
        max_pages=MAX_PAGES,
        max_depth=MAX_DEPTH,
        selected_sources_json=[],
        candidate_decisions_json=[],
        failures_json=[] if extraction.status in {"SUCCEEDED", "PARTIAL"} else [{"source_id": str(source.id), "code": extraction.error_code or "ROOT_EXTRACTION_FAILED", "message": extraction.error_message}],
        error_code=None if extraction.status in {"SUCCEEDED", "PARTIAL"} else extraction.error_code or "ROOT_EXTRACTION_FAILED",
        error_message=None if extraction.status in {"SUCCEEDED", "PARTIAL"} else extraction.error_message,
        completed_at=None if extraction.status in {"SUCCEEDED", "PARTIAL"} else datetime.now(timezone.utc),
    )
    session.add(row)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        row = session.scalar(select(LinkedCollectionRun).where(LinkedCollectionRun.root_extraction_run_id == extraction.id))
        if row is None:
            raise
    return row


class LinkedCollectionService:
    def __init__(
        self,
        session: Session,
        ingestion: IngestionService,
        extraction,
        analysis,
        *,
        resolver=None,
    ) -> None:
        self.session = session
        self.ingestion = ingestion
        self.extraction = extraction
        self.analysis = analysis
        self.resolver = resolver

    def execute(self, run_id: uuid.UUID) -> LinkedCollectionRun:
        row = self.session.get(LinkedCollectionRun, run_id)
        if row is None:
            raise LookupError("LINKED_COLLECTION_NOT_FOUND")
        if row.status != "PENDING":
            return row
        row_id = row.id
        now = datetime.now(timezone.utc)
        claimed = self.session.execute(
            update(LinkedCollectionRun)
            .where(LinkedCollectionRun.id == row_id, LinkedCollectionRun.status == "PENDING")
            .values(status="COLLECTING", started_at=now)
            .returning(LinkedCollectionRun.id)
            .execution_options(synchronize_session=False)
        ).scalar_one_or_none()
        self.session.commit()
        if claimed is None:
            self.session.refresh(row)
            return row
        row = self.session.get(LinkedCollectionRun, row_id)

        root = self.session.get(SourceItem, row.root_source_id)
        root_doc = self._document(row.root_extraction_run_id)
        if root is None or root_doc is None:
            return self._finish(row, "FAILED", [{"source_id": str(row.root_source_id), "code": "ROOT_CONTENT_MISSING"}])

        decisions: list[dict] = []
        selected: list[dict] = [{
            "source_id": str(root.id),
            "document_id": str(root_doc.id),
            "url": root.canonical_url or root.original_url,
            "final_url": (root_doc.metadata_json or {}).get("final_url") if isinstance(root_doc.metadata_json, dict) else None,
            "role": "ROOT",
            "depth": 0,
            "status": root_doc.status,
            "content_hash": root_doc.content_hash,
        }]
        failures: list[dict] = []
        visited = {root.canonical_url or root.original_url}
        frontier = [(root, root_doc, 0)]

        while frontier and len(selected) < row.max_pages:
            parent, document, depth = frontier.pop(0)
            if depth >= row.max_depth:
                continue
            links = document.metadata_json.get("source_links", []) if isinstance(document.metadata_json, dict) else []
            candidates = []
            for link in (links[:200] if isinstance(links, list) else []):
                if not isinstance(link, dict) or not isinstance(link.get("resolved_url"), str):
                    continue
                try:
                    _original, canonical = canonicalize_url(link["resolved_url"])
                except (IngestionError, ValueError) as exc:
                    decisions.append({"url": link.get("resolved_url", "")[:1000], "selected": False, "reason": getattr(exc, "code", "UNSAFE_URL")})
                    continue
                if canonical in visited:
                    decisions.append({"url": canonical, "selected": False, "reason": "重复或循环链接"})
                    continue
                decision = decide_link(canonical, str(link.get("anchor_text") or ""), str(link.get("context_excerpt") or ""), parent.canonical_url or "")
                decision.update({"parent_source_id": str(parent.id), "depth": depth + 1, "provenance": link.get("provenance")})
                decisions.append(decision)
                if decision["selected"]:
                    candidates.append((decision, link))
            candidates.sort(key=lambda pair: (-pair[0]["score"], pair[0]["url"]))

            for decision, link in candidates[:MAX_CHILDREN_PER_PAGE]:
                if len(selected) >= row.max_pages:
                    break
                canonical = decision["url"]
                try:
                    assert_public_http_url(canonical, self.resolver)
                except SsrfError as exc:
                    decision["selected"] = False
                    decision["reason"] = exc.code
                    failures.append({"url": canonical, "code": exc.code, "message": exc.message})
                    continue
                visited.add(canonical)
                try:
                    ingested = self.ingestion.ingest_discovered_url(canonical)
                    child = ingested.source_item
                    relation_type = decision["role"]
                    relation = self.session.scalar(select(SourceRelation).where(
                        SourceRelation.from_source_id == parent.id,
                        SourceRelation.to_source_id == child.id,
                        SourceRelation.relation_type == relation_type,
                    ))
                    if relation is None:
                        self.session.add(SourceRelation(
                            id=uuid.uuid4(),
                            from_source_id=parent.id,
                            to_source_id=child.id,
                            relation_type=relation_type,
                            confirmed_by=ConfirmedBy.SYSTEM.value,
                            created_at=datetime.now(timezone.utc),
                        ))
                        self.session.commit()
                    extraction_run = self.extraction.schedule(child.id, "AUTO", force=False)
                    child_doc = self._document(extraction_run.id)
                    child_metadata = child_doc.metadata_json if child_doc and isinstance(child_doc.metadata_json, dict) else {}
                    final_url = child_metadata.get("final_url")
                    if isinstance(final_url, str):
                        try:
                            visited.add(canonicalize_url(final_url)[1])
                        except IngestionError:
                            pass
                    result = {
                        "source_id": str(child.id),
                        "document_id": str(child_doc.id) if child_doc else None,
                        "url": child.canonical_url or canonical,
                        "final_url": final_url,
                        "role": relation_type,
                        "depth": depth + 1,
                        "status": child_doc.status if child_doc else extraction_run.status,
                        "content_hash": child_doc.content_hash if child_doc else None,
                        "evidence": decision["evidence"],
                        "reason": decision["reason"],
                    }
                    selected.append(result)
                    if child_doc and child_doc.status in {"SUCCEEDED", "PARTIAL"} and depth + 1 < row.max_depth:
                        frontier.append((child, child_doc, depth + 1))
                    elif child_doc is None or child_doc.status not in {"SUCCEEDED", "PARTIAL"}:
                        failures.append({"source_id": str(child.id), "url": canonical, "code": extraction_run.error_code or "LINK_EXTRACTION_FAILED"})
                except Exception as exc:
                    self.session.rollback()
                    failures.append({"url": canonical, "code": "LINK_COLLECTION_FAILED", "message": type(exc).__name__})

        row.candidate_decisions_json = decisions
        row.selected_sources_json = selected
        row.failures_json = failures
        self.session.commit()
        usable = [entry for entry in selected if entry.get("document_id") and entry.get("status") in {"SUCCEEDED", "PARTIAL"}]
        if not usable:
            return self._finish(row, "FAILED", failures or [{"code": "NO_ANALYZABLE_SOURCE"}])
        if self.analysis is None:
            row.status = "READY_FOR_ANALYSIS"
            row.completed_at = datetime.now(timezone.utc)
            self.session.commit()
            return row
        try:
            analysis_run = self.analysis.start(root.id, source_snapshot=usable, linked_collection_id=row.id)
            self.session.refresh(row)
            if row.status not in {"COMPLETED", "PARTIAL", "FAILED"}:
                row.analysis_run_id = analysis_run.id
                row.status = (
                    "ANALYZING"
                    if analysis_run.status in {"PENDING", "RUNNING"}
                    else "PARTIAL"
                    if analysis_run.status == "PARTIAL" or failures
                    else "COMPLETED"
                    if analysis_run.status == "SUCCEEDED"
                    else "FAILED"
                )
                row.completed_at = None if row.status == "ANALYZING" else datetime.now(timezone.utc)
                row.error_code = None if row.status != "FAILED" else analysis_run.error_code
                row.error_message = None if row.status != "FAILED" else analysis_run.error_message
                self.session.commit()
        except Exception as exc:
            code = getattr(exc, "code", "ANALYSIS_UNAVAILABLE")
            if getattr(exc, "status_code", None) == 409 or code in {"ANALYSIS_ROUTE_UNAVAILABLE", "PROVIDER_UNAVAILABLE", "WORKFLOW_ROUTE_UNAVAILABLE"}:
                return self._finish(row, "WAITING_FOR_MODEL", failures, code, str(exc)[:500])
            return self._finish(row, "FAILED", failures, code, str(exc)[:500])
        return row

    def _document(self, extraction_run_id: uuid.UUID) -> ExtractedDocument | None:
        return self.session.scalar(select(ExtractedDocument).where(ExtractedDocument.extraction_run_id == extraction_run_id))

    def _finish(self, row: LinkedCollectionRun, status: str, failures: list[dict], code: str | None = None, message: str | None = None):
        row.status = status
        row.failures_json = failures
        row.error_code = code
        row.error_message = message
        row.completed_at = datetime.now(timezone.utc)
        self.session.commit()
        return row
