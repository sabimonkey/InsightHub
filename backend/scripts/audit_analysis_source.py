"""Read-only forensic audit for one InsightHub Source and its AnalysisRuns.

This script prints evidence to stdout and never changes database rows or files.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from sqlalchemy import func, select

from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.models.analysis import AnalysisResult, AnalysisRun, Claim, Evidence, LLMModelDeployment, LLMProviderConfig, LLMWorkflowRoute
from app.models.extraction import ContentChunk, ExtractedDocument, ExtractionRun
from app.models.source_item import SourceItem
from app.models.synthesis import Brief, BriefCitation, BriefSource, TopicSynthesis, TopicSynthesisCitation, TopicSynthesisSource
from app.models.organization import OrganizationRun, SourceCategoryAssignment, SourceTopicAssignment
from app.services.maintenance.pipeline_audit import audit_user_sources


def iso(value):
    return value.isoformat() if value else None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-id", required=True)
    parser.add_argument("--run-id", help="Optional Run to call out separately")
    args = parser.parse_args()
    source_id = args.source_id
    session = get_sessionmaker()()
    try:
        source = session.get(SourceItem, source_id)
        if source is None:
            print(json.dumps({"source_id": source_id, "exists": False}, indent=2))
            return
        extraction_runs = list(session.scalars(select(ExtractionRun).where(
            ExtractionRun.source_item_id == source.id).order_by(ExtractionRun.created_at)).all())
        documents = {d.id: d for d in session.scalars(select(ExtractedDocument).where(
            ExtractedDocument.source_item_id == source.id)).all()}
        runs = list(session.scalars(select(AnalysisRun).where(
            AnalysisRun.source_item_id == source.id).order_by(AnalysisRun.created_at)).all())
        analyses = []
        for run in runs:
            result = session.scalar(select(AnalysisResult).where(AnalysisResult.analysis_run_id == run.id))
            claim_count = int(session.scalar(select(func.count()).select_from(Claim).where(
                Claim.analysis_result_id == result.id)) or 0) if result else 0
            evidence_count = int(session.scalar(select(func.count()).select_from(Evidence).join(
                Claim, Evidence.claim_id == Claim.id).where(Claim.analysis_result_id == result.id)) or 0) if result else 0
            evidence_rows = list(session.execute(select(Evidence, ContentChunk).join(
                Claim, Claim.id == Evidence.claim_id).join(ContentChunk, ContentChunk.id == Evidence.content_chunk_id).where(
                    Claim.analysis_result_id == result.id)) if result else [])
            doc = documents.get(run.extracted_document_id)
            provider = session.get(LLMProviderConfig, run.provider_config_id) if run.provider_config_id else None
            analyses.append({
                "run_id": str(run.id), "system_scope": source.system_scope,
                "created_at": iso(run.created_at), "started_at": iso(run.started_at), "completed_at": iso(run.completed_at),
                "status": run.status, "is_current": run.is_current,
                "provider_type": run.provider_type, "model_name": run.model_name,
                "provider_config_id": str(run.provider_config_id) if run.provider_config_id else None,
                "provider_config_type": provider.provider_type if provider else None,
                "prompt_name": run.prompt_name, "prompt_version": run.prompt_version,
                "extracted_document_id": str(run.extracted_document_id), "document_exists": bool(doc),
                "rq_job_id": (run.metadata_json or {}).get("rq_job_id") or (run.metadata_json or {}).get("job_id"),
                "metadata": run.metadata_json or {}, "error_code": run.error_code, "error_message": run.error_message,
                "input_tokens": run.input_tokens, "output_tokens": run.output_tokens, "total_tokens": run.total_tokens,
                "latency_ms": run.latency_ms, "analysis_result_id": str(result.id) if result else None,
                "summary_present": bool(result and result.summary.strip()), "claim_count": claim_count,
                "evidence_count": evidence_count,
                "all_evidence_traceable_to_run_document": bool(evidence_rows) and all(
                    chunk.extracted_document_id == run.extracted_document_id and
                    bool((evidence.quote_text or "").strip()) and
                    (evidence.quote_text or "").strip() in chunk.content
                    for evidence, chunk in evidence_rows
                ),
                "valid_analysis_content": bool(result and result.summary.strip() and claim_count and evidence_count),
            })
        fake_by_scope = {}
        fake_rows = []
        for scope in ("USER", "AUTOMATION_TEST"):
            stmt = select(AnalysisRun.status, AnalysisRun.is_current, func.count()).join(
                SourceItem, SourceItem.id == AnalysisRun.source_item_id).where(
                SourceItem.system_scope == scope, AnalysisRun.model_name == "fake-model").group_by(
                AnalysisRun.status, AnalysisRun.is_current)
            fake_by_scope[scope] = [{"status": s, "is_current": c, "count": n} for s, c, n in session.execute(stmt)]
        for row, source in session.execute(
            select(AnalysisRun, SourceItem)
            .join(SourceItem, SourceItem.id == AnalysisRun.source_item_id)
            .where(AnalysisRun.model_name == "fake-model")
            .order_by(SourceItem.system_scope, AnalysisRun.created_at)
        ):
            fake_rows.append({"run_id": str(row.id), "source_id": str(source.id), "scope": source.system_scope,
                              "status": row.status, "is_current": row.is_current, "provider_type": row.provider_type,
                              "created_at": iso(row.created_at), "actual_provider": (row.metadata_json or {}).get("actual_provider"),
                              "requested_provider": (row.metadata_json or {}).get("requested_provider"),
                              "result_id": (str(session.scalar(select(AnalysisResult.id).where(AnalysisResult.analysis_run_id == row.id)))
                                            if session.scalar(select(AnalysisResult.id).where(AnalysisResult.analysis_run_id == row.id)) else None)})
        failure_rows = session.execute(
            select(SourceItem.system_scope, AnalysisRun.status, AnalysisRun.error_code,
                   AnalysisRun.provider_type, func.count())
            .join(SourceItem, SourceItem.id == AnalysisRun.source_item_id)
            .where(AnalysisRun.status.in_(("FAILED", "PARTIAL")))
            .group_by(SourceItem.system_scope, AnalysisRun.status, AnalysisRun.error_code, AnalysisRun.provider_type)
            .order_by(SourceItem.system_scope, AnalysisRun.status, AnalysisRun.error_code)
        )
        user_failures = list(session.scalars(
            select(AnalysisRun).join(SourceItem, SourceItem.id == AnalysisRun.source_item_id).where(
                SourceItem.system_scope == "USER", AnalysisRun.status == "FAILED")
        ).all())
        root_causes: dict[str, int] = {}
        for failed in user_failures:
            code = (failed.error_code or "").upper()
            message = (failed.error_message or "").upper()
            if "JOBTIMEOUTEXCEPTION" in message:
                cause = "RQ_JOB_TIMEOUT"
            elif "503" in message or code == "PROVIDER_OVERLOADED":
                cause = "HTTP_503_OR_OVERLOAD"
            elif "502" in message or "504" in message:
                cause = "HTTP_502_504"
            elif "429" in message or code == "RATE_LIMITED":
                cause = "HTTP_429"
            elif code in {"TIMEOUT", "PROVIDER_TIMEOUT"} or "TIMED OUT" in message:
                cause = "PROVIDER_TIMEOUT"
            elif code == "ANALYSIS_OUTPUT_TRUNCATED":
                cause = "OUTPUT_TRUNCATED"
            elif code in {"STRUCTURED_OUTPUT_INVALID", "SCHEMA_VALIDATION_FAILED"}:
                cause = "STRUCTURED_OR_SCHEMA_VALIDATION"
            elif code == "EVIDENCE_VALIDATION_FAILED":
                cause = "EVIDENCE_VALIDATION"
            elif code in {"WORKER_INTERRUPTED", "WORKER_NOT_CONSUMING"}:
                cause = code
            elif "CONNECTION" in message or "NETWORK" in message:
                cause = "NETWORK_CONNECTION"
            else:
                cause = code or "OTHER"
            root_causes[cause] = root_causes.get(cause, 0) + 1
        fake_current_user_source_ids = list(session.scalars(
            select(SourceItem.id).join(AnalysisRun, AnalysisRun.source_item_id == SourceItem.id).where(
                SourceItem.system_scope == "USER", AnalysisRun.model_name == "fake-model", AnalysisRun.is_current.is_(True))
        ).all())
        fake_current_user_run_ids = list(session.scalars(
            select(AnalysisRun.id).join(SourceItem, SourceItem.id == AnalysisRun.source_item_id).where(
                SourceItem.system_scope == "USER", AnalysisRun.model_name == "fake-model", AnalysisRun.is_current.is_(True))
        ).all())
        fake_current_result_ids = list(session.scalars(select(AnalysisResult.id).where(
            AnalysisResult.analysis_run_id.in_(fake_current_user_run_ids or ["00000000-0000-0000-0000-000000000000"]))
        ).all())
        fake_current_claim_ids = list(session.scalars(select(Claim.id).where(
            Claim.analysis_result_id.in_(fake_current_result_ids or ["00000000-0000-0000-0000-000000000000"]))
        ).all())
        impact = {
            "current_user_fake_source_count": len(fake_current_user_source_ids),
            "current_user_fake_organization_runs": int(session.scalar(select(func.count()).select_from(OrganizationRun).where(
                OrganizationRun.analysis_run_id.in_(fake_current_user_run_ids or ["00000000-0000-0000-0000-000000000000"]))) or 0),
            "current_user_fake_system_category_assignments": int(session.scalar(select(func.count()).select_from(SourceCategoryAssignment).where(
                SourceCategoryAssignment.analysis_run_id.in_(fake_current_user_run_ids or ["00000000-0000-0000-0000-000000000000"]))) or 0),
            "current_user_fake_system_topic_assignments": int(session.scalar(select(func.count()).select_from(SourceTopicAssignment).where(
                SourceTopicAssignment.analysis_run_id.in_(fake_current_user_run_ids or ["00000000-0000-0000-0000-000000000000"]))) or 0),
            "user_brief_inclusions_for_fake_current_sources": int(session.scalar(select(func.count()).select_from(BriefSource).join(
                Brief, Brief.id == BriefSource.brief_id).where(BriefSource.source_item_id.in_(fake_current_user_source_ids or ["00000000-0000-0000-0000-000000000000"]),
                    Brief.system_scope == "USER", BriefSource.included.is_(True))) or 0),
            "user_brief_citations_to_fake_claims": int(session.scalar(select(func.count()).select_from(BriefCitation).join(
                Brief, Brief.id == BriefCitation.brief_id).where(BriefCitation.claim_id.in_(fake_current_claim_ids or ["00000000-0000-0000-0000-000000000000"]), Brief.system_scope == "USER")) or 0),
            "user_topic_synthesis_inclusions_for_fake_current_sources": int(session.scalar(select(func.count()).select_from(TopicSynthesisSource).join(
                TopicSynthesis, TopicSynthesis.id == TopicSynthesisSource.synthesis_id).where(
                    TopicSynthesisSource.source_item_id.in_(fake_current_user_source_ids or ["00000000-0000-0000-0000-000000000000"]), TopicSynthesisSource.included.is_(True))) or 0),
            "user_topic_synthesis_citations_to_fake_claims": int(session.scalar(select(func.count()).select_from(TopicSynthesisCitation).join(
                TopicSynthesis, TopicSynthesis.id == TopicSynthesisCitation.synthesis_id).where(
                    TopicSynthesisCitation.claim_id.in_(fake_current_claim_ids or ["00000000-0000-0000-0000-000000000000"]))) or 0),
        }
        routes = []
        for workflow, deployment_id in session.execute(select(LLMWorkflowRoute.workflow, LLMWorkflowRoute.deployment_id)):
            dep = session.get(LLMModelDeployment, deployment_id)
            provider = session.get(LLMProviderConfig, dep.provider_config_id) if dep else None
            routes.append({"workflow": workflow, "provider_type": provider.provider_type if provider else None,
                           "model_id": dep.model_id if dep else None})
        target = next((x for x in analyses if x["run_id"] == args.run_id), None) if args.run_id else None
        output = {
            "generated_at": datetime.now(timezone.utc).isoformat(), "source": {
                "id": str(source.id), "system_scope": source.system_scope, "original_url": source.original_url,
                "canonical_url": source.canonical_url, "source_type": source.source_type,
                "created_at": iso(source.created_at), "updated_at": iso(source.updated_at),
                "deleted_at": iso(source.deleted_at), "privacy_level": source.privacy_level,
                "documents": [{"id": str(d.id), "extraction_run_id": str(d.extraction_run_id), "status": d.status,
                               "plain_text_chars": len(d.plain_text or ""), "content_hash": d.content_hash,
                               "chunk_count": int(session.scalar(select(func.count()).select_from(ContentChunk).where(
                                   ContentChunk.extracted_document_id == d.id)) or 0)} for d in documents.values()],
            },
            "extraction_history": [{"id": str(r.id), "created_at": iso(r.created_at), "updated_at": iso(r.updated_at),
                                    "status": r.status, "trigger": r.trigger, "extractor_type": r.extractor_type,
                                    "is_current": r.is_current, "error_code": r.error_code, "error_message": r.error_message,
                                    "document_id": str(r.document.id) if r.document else None} for r in extraction_runs],
            "analysis_history": analyses,
            "target_run": target,
            "latest_run": analyses[-1] if analyses else None,
            "current_run": next((x for x in analyses if x["is_current"]), None),
            "latest_terminal_run": next((x for x in reversed(analyses) if x["status"] in {"SUCCEEDED", "PARTIAL", "FAILED"}), None),
            "fake_run_counts_by_scope_status_current": fake_by_scope,
            "fake_runs": fake_rows,
            "fake_current_user_impact": impact,
            "failure_groups_by_scope_status_code_provider": [
                {"scope": scope, "status": status, "error_code": code, "provider_type": provider, "count": count}
                for scope, status, code, provider, count in failure_rows
            ],
            "user_failed_run_root_cause_counts": root_causes,
            "user_pipeline_funnel": audit_user_sources(session, get_settings()),
            "workflow_routes": routes,
            "settings_fake_enabled": get_settings().llm_enable_fake,
        }
        print(json.dumps(output, ensure_ascii=False, indent=2, default=str))
    finally:
        session.close()


if __name__ == "__main__":
    main()
