"""RQ job for bounded linked URL collection and one evidence-based analysis."""

import uuid
from datetime import datetime, timezone

from redis import Redis
from rq import Queue

from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.jobs.analysis import enqueue_analysis
from app.jobs.extraction import enqueue_extraction
from app.models.linked_collection import LinkedCollectionRun
from app.services.analysis.service import AnalysisService
from app.services.extraction.factory import build_extraction_service
from app.services.ingestion.service import IngestionService
from app.services.linked_collection.service import LinkedCollectionService


def execute_linked_collection_job(run_id: str) -> str:
    settings = get_settings()
    session = get_sessionmaker()()
    try:
        ingestion = IngestionService(session, settings.raw_storage_path(), settings.max_upload_size_bytes)
        extraction = build_extraction_service(
            session,
            settings,
            inline=True,
            enqueue=enqueue_extraction,
            suppress_auto_analysis=True,
        )
        analysis = (
            AnalysisService(session, inline=settings.analysis_inline, settings=settings, enqueue=enqueue_analysis)
            if settings.pipeline_auto_analysis_enabled
            else None
        )
        try:
            LinkedCollectionService(session, ingestion, extraction, analysis).execute(uuid.UUID(run_id))
        except Exception:
            session.rollback()
            row = session.get(LinkedCollectionRun, uuid.UUID(run_id))
            if row is not None and row.status not in {"COMPLETED", "PARTIAL", "FAILED"}:
                row.status = "FAILED"
                row.error_code = "LINKED_COLLECTION_FAILED"
                row.error_message = "关联采集任务意外中断。"
                row.completed_at = datetime.now(timezone.utc)
                session.commit()
            raise
        return run_id
    finally:
        session.close()


def enqueue_linked_collection(run_id: str) -> None:
    settings = get_settings()
    connection = Redis.from_url(settings.redis_url)
    queue = Queue("insighthub", connection=connection)
    job_id = f"linked-collection-{run_id}"
    existing = queue.fetch_job(job_id)
    if existing is not None and existing.get_status(refresh=True) in {"queued", "started", "scheduled", "deferred"}:
        return
    queue.enqueue(
        execute_linked_collection_job,
        run_id,
        job_id=job_id,
        job_timeout=600,
        result_ttl=3600,
    )
