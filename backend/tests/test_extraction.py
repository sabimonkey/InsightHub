import io
from pathlib import Path

import fitz
import pytest
from docx import Document
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_extraction_service, get_ingestion_service
from app.main import app
from app.models.extraction import ExtractedDocument, ExtractionRun
from app.models.ingestion_record import IngestionRecord
from app.services.extraction.chunking import chunk_blocks
from app.services.extraction.enums import ChunkType
from app.services.extraction.service import ExtractionService
from app.services.extraction.ssrf import SsrfError, assert_public_http_url
from app.services.extraction.types import ExtractedBlock
from app.services.ingestion.service import IngestionService


def _service(session: Session, raw_root: Path, tmp_path: Path, **kwargs) -> ExtractionService:
    return ExtractionService(
        session,
        raw_root,
        tmp_path / "extracted",
        inline=True,
        chunk_max_chars=kwargs.get("chunk_max_chars", 2000),
        chunk_overlap_chars=kwargs.get("chunk_overlap_chars", 50),
        max_pdf_pages=kwargs.get("max_pdf_pages", 5),
        web_timeout=2,
        web_max_bytes=kwargs.get("web_max_bytes", 100_000),
        ocr_image=kwargs.get("ocr_image"),
    )


def test_text_extraction_creates_document_and_chunk(client, db_session):
    created = client.post("/api/ingest/text", json={"text": "Hello extraction\nsecond line"})
    source_id = created.json()["source"]["id"]
    service = _service(db_session, Path("."), Path("."))
    from app.services.extraction.enums import ExtractionTrigger

    run = service.schedule(source_id, ExtractionTrigger.MANUAL.value, force=True)
    assert run.status == "SUCCEEDED"
    view_run, document, chunks = service.current_view(source_id)
    assert view_run.status == "SUCCEEDED"
    assert document is not None
    assert "Hello extraction" in document.plain_text
    assert "second line" in document.plain_text
    assert document.structured_text is None
    assert chunks
    assert chunks[0].chunk_type == "PARAGRAPH"
    assert "Hello extraction" in chunks[0].content


def test_markdown_keeps_heading_path(db_session, raw_root, tmp_path):
    markdown = "# Agent\n\nIntro\n\n## Memory\n\nRemember this\n\n```python\nprint(1)\n```\n"
    path = tmp_path / "note.md"
    path.write_text(markdown, encoding="utf-8")
    from app.services.extraction.markdown_extractor import extract_markdown

    payload = extract_markdown(path.read_text(encoding="utf-8"))
    paths = [block.heading_path for block in payload.blocks if block.chunk_type == "PARAGRAPH"]
    assert ["Agent"] in paths
    assert ["Agent", "Memory"] in paths
    assert any(block.chunk_type == "CODE" and "print(1)" in block.content for block in payload.blocks)
    service = _service(db_session, raw_root, tmp_path, chunk_max_chars=30, chunk_overlap_chars=5)
    huge = ExtractedBlock(ChunkType.PARAGRAPH.value, "A" * 80, ["Agent", "Memory"], {})
    pieces = chunk_blocks([huge], service.chunk_max_chars, service.chunk_overlap_chars)
    assert len(pieces) > 1
    assert all(piece.heading_path == ["Agent", "Memory"] for piece in pieces)


def test_docx_extracts_paragraph_and_table(tmp_path):
    document = Document()
    document.add_heading("Report", level=1)
    document.add_paragraph("Body text")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Name"
    table.cell(0, 1).text = "Value"
    table.cell(1, 0).text = "Alpha"
    table.cell(1, 1).text = "1"
    target = tmp_path / "sample.docx"
    document.save(target)
    from app.services.extraction.docx_extractor import extract_docx

    payload = extract_docx(target.read_bytes())
    assert any("Body text" in block.content for block in payload.blocks)
    table_blocks = [block for block in payload.blocks if block.chunk_type == "TABLE"]
    assert table_blocks
    assert "Alpha" in table_blocks[0].content
    assert payload.metadata["embedded_image_count"] == 0


def test_scanned_pdf_records_ocr_method(tmp_path):
    pdf = fitz.open()
    pdf.new_page()
    buffer = io.BytesIO()
    pdf.save(buffer)
    pdf.close()
    from app.services.extraction.pdf_extractor import extract_pdf

    payload = extract_pdf(
        buffer.getvalue(),
        max_pages=5,
        ocr_image=lambda _data: "SCANNED WORD",
        derived_dir=tmp_path / "derived",
    )
    assert payload.extractor_type == "PDF_OCR"
    assert payload.blocks[0].metadata["page_number"] == 1
    assert payload.blocks[0].metadata["method"] == "ocr"
    assert "SCANNED WORD" in payload.blocks[0].content
    assert (tmp_path / "derived" / "page-1.png").is_file()
    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "Visible PDF sentence")
    buffer = io.BytesIO()
    pdf.save(buffer)
    pdf.close()
    from app.services.extraction.pdf_extractor import extract_pdf

    payload = extract_pdf(buffer.getvalue(), max_pages=5, ocr_image=None, derived_dir=tmp_path / "derived")
    assert payload.extractor_type == "PDF_TEXT"
    assert payload.status == "SUCCEEDED"
    assert "Visible PDF sentence" in payload.blocks[0].content
    assert payload.blocks[0].metadata["page_number"] == 1


def test_corrupt_pdf_fails_without_changing_ingestion(client, db_session, raw_root):
    response = client.post("/api/ingest/file", files={"file": ("broken.pdf", b"%PDF-1.4\nbad", "application/pdf")})
    assert response.status_code == 200
    body = response.json()
    assert body["ingestion"]["status"] == "STORED"
    stored = raw_root / body["asset"]["stored_path"]
    before = stored.read_bytes()
    from app.services.extraction.enums import ExtractionTrigger

    service = _service(db_session, raw_root, raw_root.parent)
    run = service.schedule(body["source"]["id"], ExtractionTrigger.MANUAL.value, force=True)
    assert run.status == "FAILED"
    assert stored.read_bytes() == before
    record = db_session.get(IngestionRecord, body["ingestion"]["id"])
    assert record.status == "STORED"


def test_duplicate_collection_does_not_extract_again(db_session, raw_root, tmp_path):
    from app.services.extraction.enums import ExtractionTrigger

    service = _service(db_session, raw_root, tmp_path)
    ingest = IngestionService(db_session, raw_root, max_upload_size_bytes=10_000)
    first = ingest.ingest_text("same text body")
    run = service.schedule(first.source_item.id, ExtractionTrigger.AUTO.value, force=False)
    assert run.status == "SUCCEEDED"
    second = ingest.ingest_text("same text body")
    assert second.duplicate_detected is True
    again = service.schedule(second.source_item.id, ExtractionTrigger.AUTO.value, force=False)
    assert again.id == run.id
    count = db_session.scalar(select(func.count()).select_from(ExtractionRun).where(ExtractionRun.source_item_id == first.source_item.id))
    assert count == 1


def test_ssrf_blocks_local_destinations():
    with pytest.raises(SsrfError):
        assert_public_http_url("http://127.0.0.1/secret")
    with pytest.raises(SsrfError):
        assert_public_http_url("http://10.1.2.3/secret")


def test_reextract_keeps_history(db_session, raw_root, tmp_path):
    from app.services.extraction.enums import ExtractionTrigger

    ingest = IngestionService(db_session, raw_root, max_upload_size_bytes=10_000)
    created = ingest.ingest_text("versioned text")
    service = _service(db_session, raw_root, tmp_path)
    first = service.schedule(created.source_item.id, ExtractionTrigger.MANUAL.value, force=True)
    second = service.schedule(created.source_item.id, ExtractionTrigger.REEXTRACT.value, force=True)
    assert first.id != second.id
    assert second.is_current is True
    count = db_session.scalar(select(func.count()).select_from(ExtractionRun).where(ExtractionRun.source_item_id == created.source_item.id))
    assert count == 2


def test_image_ocr_finds_key_text(tmp_path):
    image = Image.new("RGB", (640, 200), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=48)
    draw.text((40, 70), "HELLO", fill="black", font=font)
    target = tmp_path / "hello.png"
    image.save(target)
    from app.services.extraction.image_extractor import extract_image, recognize_image_bytes

    payload = extract_image(target.read_bytes(), ".png", recognize_image_bytes)
    assert payload.status == "SUCCEEDED"
    assert payload.extractor_type == "IMAGE_OCR"
    assert "HELLO" in payload.blocks[0].content.upper()


def test_real_scanned_pdf_ocr_recovers_text(db_session, raw_root, tmp_path):
    image = Image.new("RGB", (980, 220), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=52)
    draw.text((30, 70), "HELLO PDF OCR", fill="black", font=font)
    png = io.BytesIO()
    image.save(png, format="PNG")
    pdf = fitz.open()
    page = pdf.new_page(width=980, height=220)
    page.insert_image(page.rect, stream=png.getvalue())
    assert len(page.get_text("text").strip()) < 20
    buffer = io.BytesIO()
    pdf.save(buffer)
    pdf.close()
    ingest = IngestionService(db_session, raw_root, max_upload_size_bytes=2_000_000)
    created = ingest.ingest_file("scan.pdf", io.BytesIO(buffer.getvalue()), "application/pdf")
    from app.services.extraction.enums import ExtractionTrigger

    service = _service(db_session, raw_root, tmp_path)
    run = service.schedule(created.source_item.id, ExtractionTrigger.MANUAL.value, force=True)
    assert run.status == "SUCCEEDED"
    assert run.extractor_type == "PDF_OCR"
    _view_run, document, chunks = service.current_view(created.source_item.id)
    assert document is not None
    assert document.extractor_type == "PDF_OCR"
    assert "HELLO" in document.plain_text.upper()
    assert chunks
    assert chunks[0].metadata_json["page_number"] == 1
    assert chunks[0].metadata_json["method"] == "ocr"


def test_extract_api_and_failure_status(db_session, raw_root, tmp_path):
    def override_ingestion():
        yield IngestionService(db_session, raw_root, max_upload_size_bytes=50_000)

    def override_extraction():
        yield _service(db_session, raw_root, tmp_path)

    app.dependency_overrides[get_ingestion_service] = override_ingestion
    app.dependency_overrides[get_extraction_service] = override_extraction
    try:
        with TestClient(app) as test_client:
            created = test_client.post("/api/ingest/text", json={"text": "API extracted body"})
            source_id = created.json()["source"]["id"]
            detail = test_client.get(f"/api/sources/{source_id}")
            assert detail.status_code == 200
            body = detail.json()
            assert body["extraction"]["run"]["status"] == "SUCCEEDED"
            assert "API extracted body" in body["extraction"]["document"]["plain_text"]
            again = test_client.post(f"/api/sources/{source_id}/reextract")
            assert again.status_code == 200
            assert again.json()["run"]["trigger"] == "REEXTRACT"
            inbox = test_client.get("/api/inbox")
            assert inbox.json()["items"][0]["extraction_status"] == "SUCCEEDED"
    finally:
        app.dependency_overrides.clear()
