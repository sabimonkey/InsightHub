import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import select

from app.api.deps import get_analysis_service, get_extraction_service, get_ingestion_service
from app.api.extraction import _view
from app.api.presenters import asset_summary, ingestion_summary, source_summary
from app.core.config import get_settings
from app.models.linked_collection import LinkedCollectionRun
from app.services.analysis.service import AnalysisError, AnalysisService
from app.schemas.ingestion import LinkedCollectionView, SourceDetail
from app.services.extraction.service import ExtractionService
from app.services.ingestion.service import IngestionService
from app.services.research_note import build_research_note, research_note_markdown
from app.services.synthesis.exporting import write_docx, write_markdown, write_pdf

router = APIRouter(prefix="/api", tags=["sources"])


@router.get("/sources/{source_id}", response_model=SourceDetail)
def get_source(
    source_id: uuid.UUID,
    service: IngestionService = Depends(get_ingestion_service),
    extraction: ExtractionService = Depends(get_extraction_service),
) -> SourceDetail:
    source, asset, records = service.get_source(source_id)
    run, document, chunks = extraction.current_view(source_id)
    linked = service.session.scalar(
        select(LinkedCollectionRun)
        .where(LinkedCollectionRun.root_source_id == source_id)
        .order_by(LinkedCollectionRun.created_at.desc(), LinkedCollectionRun.id.desc())
    )
    return SourceDetail(
        source=source_summary(source),
        asset=asset_summary(asset),
        ingestions=[ingestion_summary(record) for record in records],
        extraction=_view(run, document, chunks),
        linked_collection=LinkedCollectionView(
            id=linked.id,
            status=linked.status,
            policy_version=linked.policy_version,
            max_pages=linked.max_pages,
            max_depth=linked.max_depth,
            selected_sources=linked.selected_sources_json or [],
            candidate_decisions=linked.candidate_decisions_json or [],
            failures=linked.failures_json or [],
            analysis_run_id=linked.analysis_run_id,
            error_code=linked.error_code,
            error_message=linked.error_message,
            started_at=linked.started_at,
            completed_at=linked.completed_at,
        ) if linked else None,
    )


@router.post("/sources/{source_id}/linked-collection/analyze")
def analyze_linked_collection(
    source_id: uuid.UUID,
    service: IngestionService = Depends(get_ingestion_service),
    analysis: AnalysisService = Depends(get_analysis_service),
) -> dict:
    linked = service.session.scalar(
        select(LinkedCollectionRun)
        .where(LinkedCollectionRun.root_source_id == source_id)
        .order_by(LinkedCollectionRun.created_at.desc(), LinkedCollectionRun.id.desc())
    )
    if linked is None:
        raise HTTPException(status_code=404, detail="找不到关联采集任务。")
    if linked.status not in {"READY_FOR_ANALYSIS", "WAITING_FOR_MODEL", "PARTIAL"}:
        raise HTTPException(status_code=409, detail="当前关联采集任务不能启动分析。")
    snapshot = [
        item for item in (linked.selected_sources_json or [])
        if isinstance(item, dict) and item.get("document_id") and item.get("status") in {"SUCCEEDED", "PARTIAL"}
    ]
    try:
        run = analysis.start(source_id, source_snapshot=snapshot, linked_collection_id=linked.id)
    except AnalysisError:
        raise
    service.session.refresh(linked)
    if linked.status not in {"COMPLETED", "PARTIAL", "FAILED"}:
        linked.analysis_run_id = run.id
        linked.status = "ANALYZING" if run.status in {"PENDING", "RUNNING"} else "PARTIAL" if run.status == "PARTIAL" or linked.failures_json else "COMPLETED" if run.status == "SUCCEEDED" else "FAILED"
        linked.error_code = run.error_code
        linked.error_message = run.error_message
        linked.completed_at = None if linked.status == "ANALYZING" else datetime.now(timezone.utc)
        service.session.commit()
    return {"linked_collection_id": linked.id, "analysis_run_id": run.id, "status": linked.status}


@router.get("/sources/{source_id}/note")
def get_research_note(source_id: uuid.UUID, service: IngestionService = Depends(get_ingestion_service)) -> dict:
    settings = get_settings()
    try:
        return build_research_note(service.session, source_id, settings)
    except LookupError:
        raise HTTPException(status_code=404, detail="找不到该资料。") from None


@router.get("/sources/{source_id}/note/export")
def export_research_note(source_id: uuid.UUID, format: str = "markdown", service: IngestionService = Depends(get_ingestion_service)) -> Response:
    from datetime import date
    from urllib.parse import quote

    from app.services.synthesis.exporting import safe_filename

    settings = get_settings()
    try:
        note = build_research_note(service.session, source_id, settings)
    except LookupError:
        raise HTTPException(status_code=404, detail="找不到该资料。") from None
    markdown = research_note_markdown(note)
    title = note.get("title") or "research-note"
    export_doc = type("ExportDoc", (), {"title": title, "content_markdown": markdown, "filters_json": {}, "start_date": date.today(), "end_date": date.today()})()
    name = safe_filename(title)
    if format == "markdown":
        payload = write_markdown(export_doc)
        media = "text/markdown; charset=utf-8"
        filename = f"{name}.md"
    elif format == "docx":
        payload = write_docx(export_doc, [])
        media = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        filename = f"{name}.docx"
    elif format == "pdf":
        payload = write_pdf(export_doc)
        media = "application/pdf"
        filename = f"{name}.pdf"
    else:
        raise HTTPException(status_code=400, detail="不支持的导出格式。")
    return Response(content=payload, media_type=media, headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"})
