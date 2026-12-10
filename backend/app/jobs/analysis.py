"""RQ jobs for source analysis."""

import uuid

from redis import Redis
from rq import Queue
from rq.timeouts import JobTimeoutException

from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.models.analysis import AnalysisRun
from app.services.analysis.service import AnalysisService


def analysis_job_failed(job, _connection, exc_type, _exc_value, _traceback):
    from app.services.analysis.monitoring import fail_analysis_run

    session = get_sessionmaker()()
    try:
        timeout = isinstance(exc_type, type) and issubclass(exc_type, JobTimeoutException)
        fail_analysis_run(session, uuid.UUID(str(job.args[0])),
                          "ANALYSIS_TIMEOUT" if timeout else "WORKER_INTERRUPTED",
                          "分析超过后台任务时间上限。" if timeout else "后台分析任务异常中断。")
    finally:
        session.close()


def execute_analysis_job(run_id: str) -> str:
    settings = get_settings()
    session = get_sessionmaker()()
    try:
        run = session.get(AnalysisRun, uuid.UUID(run_id))
        if run is None:
            raise LookupError("ANALYSIS_RUN_NOT_FOUND")
        # AnalysisService acquires a slot for each outbound call. Holding another
        # slot for the job would deadlock two ZAI workers against its limit of two.
        service = AnalysisService(session, inline=True, settings=settings)
        service.execute(uuid.UUID(run_id))
        return run_id
    finally:
        session.close()


def enqueue_analysis(run_id: str) -> str:
    settings = get_settings()
    queue = Queue("insighthub", connection=Redis.from_url(settings.redis_url))
    job = queue.enqueue(
        execute_analysis_job,
        run_id,
        job_id=run_id,
        job_timeout=settings.analysis_job_timeout_seconds,
        on_failure=analysis_job_failed,
        result_ttl=86400,
        failure_ttl=604800,
    )
    return job.id
