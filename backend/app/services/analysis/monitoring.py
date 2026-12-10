"""Queue-confirmed analysis recovery; never submits a model request."""
from redis import Redis
from rq.job import Job
from rq.exceptions import NoSuchJobError
from sqlalchemy import select

from app.core.config import get_settings
from app.models.analysis import AnalysisRun, AnalysisResult


def fail_analysis_run(session, run_id, code, message):
    from app.services.analysis.service import AnalysisService

    run = session.get(AnalysisRun, run_id)
    if run is None or run.status not in {"PENDING", "RUNNING"}:
        return
    if session.scalar(select(AnalysisResult.id).where(AnalysisResult.analysis_run_id == run.id)) is not None:
        return
    # Existing failure handling preserves history, progress metadata and terminal runs.
    AnalysisService(session, inline=True, settings=get_settings())._fail(run, code, message)


def inspect_analysis_job(run, connection):
    job_id = (run.metadata_json or {}).get("rq_job_id") or str(run.id)
    try:
        job = Job.fetch(job_id, connection=connection)
    except NoSuchJobError:
        return "UNKNOWN", ""
    if job.func_name != "app.jobs.analysis.execute_analysis_job" or job.args != (str(run.id),):
        return "UNKNOWN", ""
    status = job.get_status(refresh=True)
    return getattr(status, "value", status), job.exc_info or ""


def check_analysis_run(session, run, *, connection=None):
    if run.status in {"SUCCEEDED", "PARTIAL"}:
        return "TERMINAL"
    connection = connection or Redis.from_url(get_settings().redis_url, socket_timeout=5, socket_connect_timeout=5)
    try:
        status, error = inspect_analysis_job(run, connection)
    except Exception:
        return "UNAVAILABLE"
    if status in {"failed", "stopped", "canceled", "finished"}:
        timeout = "JobTimeoutException" in error
        code = "ANALYSIS_TIMEOUT" if timeout else "ANALYSIS_RESULT_MISSING" if status == "finished" else "WORKER_INTERRUPTED"
        message = "分析超过后台任务时间上限。" if timeout else "后台分析任务已结束或中断，未生成完整分析结果。"
        fail_analysis_run(session, run.id, code, message)
        session.refresh(run)
    return status
