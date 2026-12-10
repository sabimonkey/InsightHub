"""RQ jobs for cover image generation."""

import uuid

from redis import Redis
from rq import Queue
from rq.timeouts import JobTimeoutException

from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.services.cover.service import CoverGenerationService
from app.services.cover.monitoring import JOB_TIMEOUT_SECONDS, mark_cover_failed


def cover_job_failed(job, _connection, exc_type, _exc_value, _traceback):
    session = get_sessionmaker()()
    try:
        timeout = isinstance(exc_type, type) and issubclass(exc_type, JobTimeoutException)
        mark_cover_failed(session, uuid.UUID(str(job.args[0])),
                          "JOB_TIMEOUT" if timeout else "WORKER_INTERRUPTED",
                          "配图超过后台任务时间上限。" if timeout else "后台配图任务异常中断。")
    finally:
        session.close()


def execute_cover_generation_job(run_id: str) -> str:
    settings = get_settings()
    session = get_sessionmaker()()
    try:
        CoverGenerationService(session, settings=settings).execute(uuid.UUID(run_id))
        return run_id
    finally:
        session.close()


def enqueue_cover_generation(run_id: str) -> None:
    settings = get_settings()
    queue = Queue("insighthub", connection=Redis.from_url(settings.redis_url))
    queue.enqueue(execute_cover_generation_job, run_id, job_id=run_id,
                  job_timeout=JOB_TIMEOUT_SECONDS, on_failure=cover_job_failed,
                  result_ttl=86400, failure_ttl=604800)
