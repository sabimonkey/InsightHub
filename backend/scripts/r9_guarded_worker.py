"""One isolated, explicitly authorized real-ZAI acceptance job; never production.

Requires isolated Redis /14, AUTOMATION_TEST, a source id and a new evidence file.
Reserves cost before every HTTP request using conservative UTF-8 bytes as input
token upper bound and the configured standard Flash price (0.8/2.8 CNY per million).
The runner retains the stricter R9 cap of three requests and CNY 1 total.
No prompts, response reasoning, headers or credentials are written to evidence.
"""
import argparse
import json
import time
import uuid
from pathlib import Path

import httpx
from redis import Redis
from rq import Queue, SimpleWorker

from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.models.analysis import AnalysisRun
from app.models.source_item import SourceItem


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=uuid.UUID)
    parser.add_argument("--evidence", required=True, type=Path)
    args = parser.parse_args()
    settings = get_settings()
    assert settings.insighthub_system_scope == "AUTOMATION_TEST"
    assert settings.redis_url.endswith("/14") and not settings.llm_enable_fake
    assert settings.llm_max_retries == 0
    assert not args.evidence.exists(), "Never overwrite acceptance evidence"
    records = []
    reserved = 0.0
    original = httpx.Client.send

    def guarded_send(client, request, **kwargs):
        nonlocal reserved
        assert str(request.url) == "https://open.bigmodel.cn/api/paas/v4/chat/completions"
        assert request.method == "POST"
        payload = json.loads(request.content)
        assert payload["model"] == "glm-5.3-flash"
        assert payload.get("reasoning_effort") == "low"
        output_cap = int(payload["max_tokens"])
        assert 0 < output_cap <= 6000
        # Full serialized request bytes + generous protocol allowance.
        upper = ((len(request.content) + 4096) * 0.8 + output_cap * 2.8) / 1_000_000
        assert len(records) < 3 and reserved + upper <= 1.0, "Authorized request/cost bound exceeded"
        reserved += upper
        record = {"endpoint": str(request.url), "model": payload["model"], "max_tokens": output_cap,
                  "thinking": payload.get("thinking"), "reasoning_effort": payload.get("reasoning_effort"),
                  "response_format": payload.get("response_format", {}).get("type"),
                  "reserved_upper_cny": upper, "total_reserved_upper_cny": reserved}
        records.append(record)
        args.evidence.write_text(json.dumps(records, indent=2), encoding="utf-8")
        started = time.monotonic()
        response = original(client, request, **kwargs)
        record.update(http_status=response.status_code, elapsed_ms=round((time.monotonic()-started)*1000))
        body = response.json()
        message = (body.get("choices") or [{}])[0]
        record.update(response_id=body.get("id"), finish_reason=message.get("finish_reason"), usage=body.get("usage"),
                      content_chars=len(message.get("message", {}).get("content") or ""),
                      reasoning_chars=len(message.get("message", {}).get("reasoning_content") or ""))
        args.evidence.write_text(json.dumps(records, indent=2), encoding="utf-8")
        return response

    class AcceptanceWorker(SimpleWorker):
        def perform_job(self, job, queue):
            assert job.func_name == "app.jobs.analysis.execute_analysis_job"
            with get_sessionmaker()() as db:
                run = db.get(AnalysisRun, uuid.UUID(job.args[0]))
                source = db.get(SourceItem, run.source_item_id)
                assert source.id == args.source and source.system_scope == "AUTOMATION_TEST"
                assert run.provider_type == "ZAI" and run.model_name == "glm-5.3-flash"
                assert run.status == "PENDING"
            return super().perform_job(job, queue)

    connection = Redis.from_url(settings.redis_url)
    queue = Queue("insighthub", connection=connection)
    assert queue.started_job_registry.count == 0
    queued_jobs = queue.get_jobs()
    assert len(queued_jobs) == 1, "Acceptance worker must consume exactly one isolated job"
    queued = queued_jobs[0]
    assert queued.func_name == "app.jobs.analysis.execute_analysis_job"
    assert queued.args == (str(uuid.UUID(queued.args[0])),)
    with get_sessionmaker()() as db:
        queued_run = db.get(AnalysisRun, uuid.UUID(queued.args[0]))
        queued_source = db.get(SourceItem, queued_run.source_item_id) if queued_run else None
        assert queued_run is not None and queued_source is not None
        assert queued_source.id == args.source and queued_source.system_scope == "AUTOMATION_TEST"
        assert queued_run.status == "PENDING" and queued_run.provider_type == "ZAI"
        assert queued_run.model_name == "glm-5.3-flash"
    httpx.Client.send = guarded_send
    AcceptanceWorker([queue], connection=connection).work(max_jobs=1, max_idle_time=180)


if __name__ == "__main__":
    main()
