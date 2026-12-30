from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import Settings, get_settings
from app.database import Base, get_db
from app.main import create_app
from tests.csrf_helper import attach_csrf_header


def _make_text_pdf(text: str) -> bytes:
    doc = pymupdf.open()
    try:
        page = doc.new_page()
        page.insert_text((72, 72), text)
        return doc.tobytes()
    finally:
        doc.close()


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        return "\n".join(doc.load_page(i).get_text("text") or "" for i in range(doc.page_count))
    finally:
        doc.close()


@pytest.fixture()
def demo_client(tmp_path: Path):
    db_path = tmp_path / "demo_features.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    test_settings = Settings(
        DATABASE_URL=f"sqlite:///{db_path}",
        UPLOAD_DIR=str(upload_dir),
        DEMO_WORKSPACE_ID="demo-features-workspace",
        LLM_API_KEY=None,
    )

    app = create_app()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    def override_get_settings():
        return test_settings

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = override_get_settings

    with TestClient(app) as client:
        attach_csrf_header(client)
        client.post("/api/auth/demo")
        yield client

    app.dependency_overrides.clear()
    engine.dispose()


def test_export_pdf_review_report_contains_all_required_sections(demo_client: TestClient):
    res = demo_client.post(
        "/api/reports/export-pdf",
        json={
            "report_title": "PayParakh Review Report",
            "document_names": ["SYNTHETIC_PO_2026_001.pdf", "SYNTHETIC_INV_2026_001.pdf"],
            "is_demo_data": True,
            "findings": [
                {
                    "title": "Printed grand total does not match calculated total",
                    "category": "Invoice Audit",
                    "severity": "critical",
                    "expected_value": "36580.00",
                    "observed_value": "36850.00",
                    "difference": "+270.00",
                    "page": 1,
                    "source_text": "Grand Total: 36850.00",
                    "decision": "accepted",
                }
            ],
        },
    )
    assert res.status_code == 200, res.text
    assert res.headers["content-type"] == "application/pdf"
    assert res.content.startswith(b"%PDF-")

    text = _extract_pdf_text(res.content)
    assert "PayParakh Review Report" in text
    assert "SYNTHETIC_PO_2026_001.pdf" in text
    assert "SYNTHETIC_INV_2026_001.pdf" in text
    assert "Report Date:" in text
    assert "CRITICAL" in text
    assert "36580.00" in text
    assert "36850.00" in text
    assert "+270.00" in text
    assert "Page: 1" in text
    assert "Grand Total: 36850.00" in text
    assert "ACCEPTED" in text
    assert "NOT legal or tax advice" in text


def test_draft_vendor_email_template_without_llm(demo_client: TestClient):
    res = demo_client.post(
        "/api/audit/draft-email",
        json={
            "supplier_name": "Apex Peripherals Pvt Ltd",
            "invoice_number": "INV-SYNTH-2026-001",
            "po_number": "PO-SYNTH-2026-001",
            "findings": [
                {
                    "title": "Unit price variance vs PO: USB-C dock",
                    "expected_value": "3500.00",
                    "observed_value": "3800.00",
                    "difference": "+300.00 per unit",
                    "page": 1,
                },
                {
                    "title": "Printed grand total does not match calculated total",
                    "expected_value": "36580.00",
                    "observed_value": "36850.00",
                    "difference": "+270.00",
                    "page": 1,
                },
            ],
        },
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["generated_by"] == "template"
    assert "never sends" in data["notice"].lower()
    assert "INV-SYNTH-2026-001" in data["subject"]
    assert "PO-SYNTH-2026-001" in data["subject"]
    assert "Apex Peripherals Pvt Ltd" in data["body"]
    assert "+300.00 per unit" in data["body"]
    assert "+270.00" in data["body"]
    assert "36580.00" in data["body"]
    assert "36850.00" in data["body"]


def test_load_demo_data_runs_real_pipeline_and_logs_events(demo_client: TestClient):
    res = demo_client.post("/api/demo/load")
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["label"] == "Demo data"
    assert data["invoice_audit_summary"]["critical"] >= 1
    assert data["contract_review_summary"]["total_findings"] >= 5

    # All 3 synthetic PDFs must now exist in the real DB documents table
    docs_res = demo_client.get("/api/documents")
    assert docs_res.status_code == 200
    assert len(docs_res.json()) == 3

    # Audit log must contain upload and analysis events with timestamps
    log_res = demo_client.get("/api/audit-log")
    assert log_res.status_code == 200
    events = log_res.json()
    event_types = {e["event_type"] for e in events}
    assert "upload" in event_types
    assert "analysis" in event_types
    assert all(e["created_at"] for e in events)


def test_audit_log_records_all_event_types_and_never_logs_document_text(demo_client: TestClient):
    secret_phrase = "CONFIDENTIAL_DOC_BODY_TOKEN_987654"
    pdf_bytes = _make_text_pdf(f"Invoice secret text: {secret_phrase}")

    # 1. Upload
    up = demo_client.post(
        "/api/documents/upload",
        files={"file": ("secret-doc.pdf", pdf_bytes, "application/pdf")},
    )
    assert up.status_code == 201
    doc_id = up.json()["id"]

    # 2. Correction via server-side audit run; accept & dismiss via decision endpoint
    r_corr = demo_client.post(
        "/api/audit/run",
        json={
            "po_data": {"doc_type": "po"},
            "invoice_data": {"doc_type": "invoice", "doc_number": "INV-SEC"},
            "is_correction": True,
        },
    )
    assert r_corr.status_code == 200
    for decision in ("accepted", "dismissed"):
        r = demo_client.post(
            f"/api/contracts/{doc_id}/decision",
            json={
                "decision": decision,
                "clause_type": "payment",
                "title": "Payment terms",
                "page": 1,
            },
        )
        assert r.status_code == 200

    # 3. Export
    exp = demo_client.post(
        "/api/reports/export-pdf",
        json={
            "report_title": "Secret Check Report",
            "document_names": ["secret-doc.pdf"],
            "findings": [],
        },
    )
    assert exp.status_code == 200

    # 4. Delete
    dl = demo_client.delete(f"/api/documents/{doc_id}")
    assert dl.status_code == 204

    # Verify all event types logged and document text NEVER appears
    log_res = demo_client.get("/api/audit-log")
    assert log_res.status_code == 200
    events = log_res.json()
    types = {e["event_type"] for e in events}
    for required in ("upload", "correction", "accept", "dismiss", "export", "delete"):
        assert required in types, f"Missing audit event type: {required}"

    for e in events:
        assert secret_phrase not in e["subject"]
        assert secret_phrase not in e["summary"]
        assert e["created_at"]
