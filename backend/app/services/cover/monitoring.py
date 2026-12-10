"""Reconcile confirmed queue failures without resubmitting model requests."""
from datetime import datetime, timezone

from redis import Redis
from rq.job import Job
from rq.exceptions import NoSuchJobError
from rq.registry import FailedJobRegistry, StartedJobRegistry
from sqlalchemy import update

from app.core.config import get_settings
from app.models.cover import CoverGenerationRun

ACTIVE = {"QUEUED", "GENERATING", "DECODING", "VALIDATING", "SAVING"}
JOB_TIMEOUT_SECONDS = 180


def mark_cover_failed(session, run_id, code, message):
    session.execute(update(CoverGenerationRun).where(
        CoverGenerationRun.id == run_id, CoverGenerationRun.status.in_(ACTIVE),
        CoverGenerationRun.asset_id.is_(None),
    ).values(status="FAILED", stage="FAILED", error_code=code, error_message=message,
             updated_at=datetime.now(timezone.utc)))
    session.commit()


def inspect_cover_job(run, connection):
    try:
        job = Job.fetch(str(run.id), connection=connection)
    except NoSuchJobError:
        job = None
        # Older tasks used random RQ IDs. Match the exact function and run ID.
        for registry in (FailedJobRegistry("insighthub", connection=connection), StartedJobRegistry("insighthub", connection=connection)):
            for job_id in registry.get_job_ids(start=0, end=199, cleanup=False):
                try:
                    candidate = Job.fetch(job_id, connection=connection)
                except NoSuchJobError:
                    continue
                if candidate.func_name == "app.jobs.cover_generation.execute_cover_generation_job" and candidate.args == (str(run.id),):
                    job = candidate
                    break
            if job is not None:
                break
    if job is None:
        return "UNKNOWN", None
    status = job.get_status(refresh=True)
    return getattr(status, "value", status), job.exc_info or ""


def check_cover_run(session, run, *, connection=None):
    if run.status not in ACTIVE:
        return "TERMINAL"
    connection = connection or Redis.from_url(get_settings().redis_url, socket_timeout=5, socket_connect_timeout=5)
    try:
        status, error = inspect_cover_job(run, connection)
    except Exception:
        return "UNAVAILABLE"
    if status in {"failed", "stopped", "canceled"}:
        timeout = "JobTimeoutException" in (error or "")
        code = "JOB_TIMEOUT" if timeout else "WORKER_INTERRUPTED"
        message = "配图超过后台任务时间上限。" if timeout else "后台配图任务已中断或被队列判定失效，未保存成功图片。"
        mark_cover_failed(session, run.id, code, message)
        session.refresh(run)
    elif status == "finished" and run.asset_id is None:
        mark_cover_failed(session, run.id, "COVER_RESULT_MISSING", "后台任务已结束，但没有保存成功图片。")
        session.refresh(run)
    return status
