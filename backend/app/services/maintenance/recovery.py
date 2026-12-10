from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.logging import log_event
from app.models.analysis import AnalysisRun
from app.models.discovery import SourceDiscoveryRun
from app.models.extraction import ExtractionRun
from app.models.retrieval import AskTurn, IndexingRun
from app.models.cover import CoverGenerationRun
from app.models.linked_collection import LinkedCollectionRun
from app.models.synthesis import Brief, TopicSynthesis

COVER_ACTIVE = {"QUEUED", "GENERATING", "DECODING", "VALIDATING", "SAVING"}


def recover_stale_jobs(session: Session, settings: Settings | None = None, *, now: datetime | None = None) -> dict:
    settings = settings or get_settings()
    moment = now or datetime.now(timezone.utc)
    cutoff = moment - timedelta(seconds=settings.job_stale_after_seconds)
    recovered = []
    targets = (
        (ExtractionRun, "extraction", ExtractionRun.updated_at),
        (AnalysisRun, "analysis", AnalysisRun.started_at),
        (SourceDiscoveryRun, "discovery", SourceDiscoveryRun.started_at),
        (IndexingRun, "indexing", IndexingRun.started_at),
        (AskTurn, "ask", AskTurn.created_at),
        (Brief, "brief", Brief.created_at),
        (TopicSynthesis, "topic_synthesis", TopicSynthesis.created_at),
        (LinkedCollectionRun, "linked_collection", LinkedCollectionRun.created_at),
    )
    pending_targets = (
        (ExtractionRun, "extraction", ExtractionRun.created_at),
        (AnalysisRun, "analysis", AnalysisRun.created_at),
        (Brief, "brief", Brief.created_at),
        (TopicSynthesis, "topic_synthesis", TopicSynthesis.created_at),
        (LinkedCollectionRun, "linked_collection", LinkedCollectionRun.created_at),
    )
    for model, job_type, stamp in pending_targets:
        rows = list(session.scalars(select(model).where(model.status == "PENDING")))
        for row in rows:
            job_started_at = (getattr(row, "filters_json", None) or {}).get("worker_started_at")
            try:
                job_started_at = datetime.fromisoformat(job_started_at) if job_started_at else None
            except (TypeError, ValueError):
                job_started_at = None
            started = job_started_at or getattr(row, stamp.key, None) or getattr(row, "created_at", None)
            if started is not None and started.tzinfo is None:
                started = started.replace(tzinfo=timezone.utc)
            if started is None or started >= cutoff:
                continue
            if model is AnalysisRun:
                from app.services.analysis.monitoring import check_analysis_run

                queue_status = check_analysis_run(session, row)
                if row.status == "FAILED":
                    recovered.append({"job_type": job_type, "id": str(row.id), "reason": "confirmed_analysis_failure"})
                    continue
                if queue_status in {"UNKNOWN", None}:
                    row.status = "FAILED"
                    row.error_code = "WORKER_NOT_CONSUMING"
                    row.error_message = "后台任务长时间未开始，请确认 Worker 已启动后重试。"
                    if hasattr(row, "completed_at"):
                        row.completed_at = moment
                    recovered.append({"job_type": job_type, "id": str(row.id), "reason": "stale_pending"})
                    log_event("job_recovered", run_id=str(row.id), job_type=job_type, message="WORKER_NOT_CONSUMING")
                continue
            row.status = "FAILED"
            row.error_code = "WORKER_NOT_CONSUMING"
            row.error_message = "后台任务长时间未开始，请确认 Worker 已启动后重试。"
            if hasattr(row, "completed_at"):
                row.completed_at = moment
            recovered.append({"job_type": job_type, "id": str(row.id), "reason": "stale_pending"})
            log_event("job_recovered", run_id=str(row.id), job_type=job_type, message="WORKER_NOT_CONSUMING")
    for model, job_type, stamp in targets:
        rows = list(session.scalars(select(model).where(model.status == "RUNNING")))
        for row in rows:
            job_started_at = (getattr(row, "filters_json", None) or {}).get("worker_started_at")
            try:
                job_started_at = datetime.fromisoformat(job_started_at) if job_started_at else None
            except (TypeError, ValueError):
                job_started_at = None
            started = job_started_at or getattr(row, stamp.key, None) or getattr(row, "created_at", None)
            if started is not None and started.tzinfo is None:
                started = started.replace(tzinfo=timezone.utc)
            if started is None or started >= cutoff:
                continue
            if model is AnalysisRun:
                from app.services.analysis.monitoring import check_analysis_run

                queue_status = check_analysis_run(session, row)
                if row.status == "FAILED":
                    recovered.append({"job_type": job_type, "id": str(row.id), "reason": "confirmed_analysis_failure"})
                    continue
                if queue_status not in {"queued", "started", "deferred", "scheduled"}:
                    row.status = "FAILED"
                    row.error_code = "WORKER_INTERRUPTED"
                    row.error_message = "后台任务中断，可以重试。"
                    if hasattr(row, "completed_at"):
                        row.completed_at = moment
                    recovered.append({"job_type": job_type, "id": str(row.id)})
                    log_event("job_recovered", run_id=str(row.id), job_type=job_type, message="WORKER_INTERRUPTED")
                continue
            row.status = "FAILED"
            row.error_code = "WORKER_INTERRUPTED"
            row.error_message = "后台任务中断，可以重试。"
            if hasattr(row, "completed_at"):
                row.completed_at = moment
            recovered.append({"job_type": job_type, "id": str(row.id)})
            log_event("job_recovered", run_id=str(row.id), job_type=job_type, message="WORKER_INTERRUPTED")
    for row in session.scalars(select(LinkedCollectionRun).where(LinkedCollectionRun.status == "COLLECTING")):
        started = row.started_at or row.created_at
        if started is not None and started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        if started is None or started >= cutoff:
            continue
        row.status = "FAILED"
        row.error_code = "WORKER_INTERRUPTED"
        row.error_message = "关联资料采集任务中断，可以重新采集。"
        row.completed_at = moment
        recovered.append({"job_type": "linked_collection", "id": str(row.id), "reason": "stale_collecting"})
        log_event("job_recovered", run_id=str(row.id), job_type="linked_collection", message="WORKER_INTERRUPTED")
    for row in session.scalars(select(LinkedCollectionRun).where(LinkedCollectionRun.status == "ANALYZING")):
        analysis = session.get(AnalysisRun, row.analysis_run_id) if row.analysis_run_id else None
        if analysis is not None and analysis.status == "FAILED":
            row.status = "FAILED"
            row.error_code = analysis.error_code or "ANALYSIS_FAILED"
            row.error_message = analysis.error_message
            row.completed_at = analysis.completed_at or moment
            recovered.append({"job_type": "linked_collection", "id": str(row.id), "reason": "analysis_failed"})
        elif analysis is not None and analysis.status in {"SUCCEEDED", "PARTIAL"}:
            row.status = "PARTIAL" if analysis.status == "PARTIAL" or row.failures_json else "COMPLETED"
            row.completed_at = analysis.completed_at or moment
    cover_rows = list(session.scalars(select(CoverGenerationRun).where(CoverGenerationRun.status.in_(COVER_ACTIVE))))
    for row in cover_rows:
        stamp = row.updated_at or row.created_at
        if stamp is not None and stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        if stamp is None or stamp >= cutoff:
            continue
        # Age alone must not enable a second paid request while the old one
        # may still be executing. Reuse the same queue-backed reconciliation.
        from app.services.cover.monitoring import check_cover_run

        check_cover_run(session, row)
        if row.status == "FAILED":
            recovered.append({"job_type": "cover_generation", "id": str(row.id), "reason": "confirmed_cover_failure"})
            log_event("job_recovered", run_id=str(row.id), job_type="cover_generation", message=row.error_code)
    session.commit()
    return {"recovered": recovered, "count": len(recovered)}
