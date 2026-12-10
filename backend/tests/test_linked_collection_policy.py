from types import SimpleNamespace
from unittest.mock import Mock
import uuid
from datetime import datetime, timedelta, timezone

from app.services.analysis.service import AnalysisService
from app.services.analysis.service import AnalysisError
from app.services.linked_collection.service import decide_link
from app.services.linked_collection.service import LinkedCollectionService
from app.services.maintenance.recovery import recover_stale_jobs


def test_link_policy_selects_contextual_project_and_docs_but_not_navigation_noise():
    project = decide_link(
        "https://github.com/acme/agent",
        "Acme Agent",
        "I built this open-source project to automate the workflow.",
        "https://x.com/post/1",
    )
    nav = decide_link(
        "https://github.com/acme/site",
        "GitHub",
        "",
        "https://example.com/article",
    )
    docs = decide_link(
        "https://docs.acme.dev/guide",
        "Documentation",
        "Getting started and API reference.",
        "https://github.com/acme/agent",
    )

    assert project["selected"] is True
    assert project["role"] == "RECOMMENDS"
    assert nav["selected"] is False
    assert docs["selected"] is True
    assert docs["role"] == "PROJECT_DOC"


def test_multisource_analysis_chunks_keep_real_ids_and_source_labels():
    source_id = uuid.uuid4()
    document_id = uuid.uuid4()
    extraction_id = uuid.uuid4()
    chunk_id = uuid.uuid4()
    document = SimpleNamespace(
        id=document_id,
        source_item_id=source_id,
        extraction_run_id=extraction_id,
        status="SUCCEEDED",
        content_hash="abc123",
    )
    extraction = SimpleNamespace(is_current=True)
    source = SimpleNamespace(canonical_url="https://github.com/acme/agent", original_url=None)
    chunk = SimpleNamespace(
        id=chunk_id,
        extracted_document_id=document_id,
        sequence=1,
        heading_path=["README"],
        chunk_type="PARAGRAPH",
        content="A real source paragraph.",
        char_count=25,
        token_count=7,
        metadata_json={"page_number": 1},
    )
    session = Mock()
    session.get.side_effect = lambda model, key: {
        ("ExtractedDocument", document_id): document,
        ("ExtractionRun", extraction_id): extraction,
        ("SourceItem", source_id): source,
    }.get((model.__name__, key))
    session.scalars.return_value.all.return_value = [chunk]
    service = AnalysisService.__new__(AnalysisService)
    service.session = session

    result, statuses = service._load_snapshot_chunks([{
        "source_id": str(source_id),
        "document_id": str(document_id),
        "url": source.canonical_url,
        "role": "RECOMMENDS",
        "content_hash": "abc123",
    }])

    assert statuses == ["SUCCEEDED"]
    assert result[0].id == chunk_id
    assert result[0].content == chunk.content
    assert result[0].metadata_json["analysis_source_url"] == source.canonical_url
    assert result[0].metadata_json["analysis_source_role"] == "RECOMMENDS"


def test_multisource_snapshot_rejects_a_changed_content_hash():
    source_id = uuid.uuid4()
    document_id = uuid.uuid4()
    extraction_id = uuid.uuid4()
    document = SimpleNamespace(
        id=document_id,
        source_item_id=source_id,
        extraction_run_id=extraction_id,
        status="SUCCEEDED",
        content_hash="new-hash",
    )
    session = Mock()
    session.get.side_effect = lambda model, key: document if model.__name__ == "ExtractedDocument" else SimpleNamespace(is_current=True)
    service = AnalysisService.__new__(AnalysisService)
    service.session = session

    try:
        service._load_snapshot_chunks([{
            "source_id": str(source_id),
            "document_id": str(document_id),
            "content_hash": "old-hash",
        }])
    except Exception as exc:
        assert getattr(exc, "code", None) == "ANALYSIS_SOURCE_SNAPSHOT_STALE"
    else:
        raise AssertionError("stale content hash should have been rejected")


def test_multisource_analysis_applies_sensitive_source_privacy_to_every_input():
    source_id = uuid.uuid4()
    service = AnalysisService.__new__(AnalysisService)
    service.session = Mock()
    service.session.get.return_value = SimpleNamespace(privacy_level="SENSITIVE")

    try:
        service._check_snapshot_privacy([{"source_id": str(source_id)}], SimpleNamespace(is_local=False))
    except AnalysisError as exc:
        assert exc.code == "PRIVACY_PROVIDER_NOT_ALLOWED"
    else:
        raise AssertionError("sensitive related sources must not use a cloud provider")


def test_linked_collection_execute_claims_pending_run_and_records_missing_root():
    run_id = uuid.uuid4()
    root_source_id = uuid.uuid4()
    row = SimpleNamespace(
        id=run_id,
        status="PENDING",
        root_source_id=root_source_id,
        root_extraction_run_id=uuid.uuid4(),
        failures_json=[],
    )
    session = Mock()
    session.get.side_effect = [row, row, None]
    session.execute.return_value.scalar_one_or_none.return_value = run_id
    service = LinkedCollectionService(session, Mock(), Mock(), None)

    result = service.execute(run_id)

    assert result is row
    assert row.status == "FAILED"
    assert row.failures_json[0]["code"] == "ROOT_CONTENT_MISSING"
    assert session.execute.call_count == 1
    assert session.commit.call_count == 2


def test_stale_pending_linked_collection_is_recovered():
    now = datetime.now(timezone.utc)
    row = SimpleNamespace(
        id=uuid.uuid4(),
        status="PENDING",
        created_at=now - timedelta(hours=1),
        completed_at=None,
        error_code=None,
        error_message=None,
    )

    class RecoverySession:
        def scalars(self, statement):
            entity = statement.column_descriptions[0]["entity"]
            params = statement.compile().params
            if entity.__name__ == "LinkedCollectionRun" and "PENDING" in params.values():
                return [row]
            return []

        def commit(self):
            return None

    result = recover_stale_jobs(
        RecoverySession(),
        SimpleNamespace(job_stale_after_seconds=60),
        now=now,
    )

    assert row.status == "FAILED"
    assert row.error_code == "WORKER_NOT_CONSUMING"
    assert result["recovered"][0]["reason"] == "stale_pending"
