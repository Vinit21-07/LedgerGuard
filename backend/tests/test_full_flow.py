from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import Settings, get_settings
from app.contract_synthetic import generate_synthetic_vendor_agreement_pdf
from app.database import Base, get_db
from app.main import create_app
from tests.csrf_helper import attach_csrf_header
from app.synthetic_pdfs import generate_synthetic_invoice_pdf, generate_synthetic_po_pdf


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        return "\n".join(doc.load_page(i).get_text("text") or "" for i in range(doc.page_count))
    finally:
        doc.close()


@pytest.fixture()
def e2e_client(tmp_path: Path):
    db_path = tmp_path / "e2e.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    test_settings = Settings(
        DATABASE_URL=f"sqlite:///{db_path}",
        UPLOAD_DIR=str(upload_dir),
        DEMO_WORKSPACE_ID="e2e-demo-workspace",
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
        yield client, upload_dir

    app.dependency_overrides.clear()
    engine.dispose()


def test_complete_end_to_end_demo_flow(e2e_client):
    client, upload_dir = e2e_client

    # 1. Upload PO PDF
    po_res = client.post(
        "/api/documents/upload",
        files={"file": ("SYNTHETIC_PO.pdf", generate_synthetic_po_pdf(), "application/pdf")},
    )
    assert po_res.status_code == 201, po_res.text
    po_doc = po_res.json()

    # 2. Upload Invoice PDF
    inv_res = client.post(
        "/api/documents/upload",
        files={"file": ("SYNTHETIC_INV.pdf", generate_synthetic_invoice_pdf(), "application/pdf")},
    )
    assert inv_res.status_code == 201, inv_res.text
    inv_doc = inv_res.json()

    # 3. Extract & review PO vs Invoice findings
    po_data = client.get(f"/api/documents/{po_doc['id']}/extract").json()
    inv_data = client.get(f"/api/documents/{inv_doc['id']}/extract").json()
    audit_res = client.post(
        "/api/audit/run",
        json={
            "po_document_id": po_doc["id"],
            "invoice_document_id": inv_doc["id"],
            "po_data": po_data,
            "invoice_data": inv_data,
        },
    )
    assert audit_res.status_code == 200, audit_res.text
    findings = audit_res.json()["findings"]
    codes = {f["code"] for f in findings}
    assert "grand_total_mismatch" in codes
    assert "po_price_variance" in codes
    assert "gstin_valid" in codes

    # 4. Upload Contract PDF
    con_res = client.post(
        "/api/documents/upload",
        files={
            "file": (
                "SYNTHETIC_CONTRACT.pdf",
                generate_synthetic_vendor_agreement_pdf(),
                "application/pdf",
            )
        },
    )
    assert con_res.status_code == 201, con_res.text
    con_doc = con_res.json()

    # 5. Review contract clauses
    review_res = client.post(f"/api/contracts/{con_doc['id']}/review")
    assert review_res.status_code == 200, review_res.text
    review = review_res.json()
    assert review["used_llm"] is False
    assert review["summary"]["total_findings"] >= 5

    # 6. Draft vendor email from invoice discrepancies
    email_res = client.post(
        "/api/audit/draft-email",
        json={
            "supplier_name": inv_data["supplier_name"],
            "invoice_number": inv_data["doc_number"],
            "po_number": po_data["doc_number"],
            "findings": [
                {
                    "title": f["title"],
                    "expected_value": f["expected_value"],
                    "observed_value": f["observed_value"],
                    "difference": f["difference"],
                    "page": f["page"],
                }
                for f in findings
                if f["severity"] != "info"
            ],
        },
    )
    assert email_res.status_code == 200, email_res.text
    assert "+270.00" in email_res.json()["body"]
    assert "+300.00 per unit" in email_res.json()["body"]

    # 7. Export PDF review report
    export_res = client.post(
        "/api/reports/export-pdf",
        json={
            "report_title": "LedgerGuard E2E Report",
            "document_names": [
                po_doc["original_filename"],
                inv_doc["original_filename"],
                con_doc["original_filename"],
            ],
            "is_demo_data": True,
            "findings": [
                {
                    "title": f["title"],
                    "category": "Invoice Audit",
                    "severity": f["severity"],
                    "expected_value": f["expected_value"],
                    "observed_value": f["observed_value"],
                    "difference": f["difference"],
                    "page": f["page"],
                    "source_text": f["source_text"],
                    "decision": "open",
                }
                for f in findings
            ],
        },
    )
    assert export_res.status_code == 200, export_res.text
    assert export_res.content.startswith(b"%PDF-")
    report_text = _extract_pdf_text(export_res.content)
    assert "NOT legal or tax advice" in report_text
    assert "SYNTHETIC_INV.pdf" in report_text

    # 8. Check audit log contains upload, analysis, export events
    log_before = client.get("/api/audit-log").json()
    types_before = {e["event_type"] for e in log_before}
    assert {"upload", "analysis", "export"}.issubset(types_before)

    # 9. Delete invoice document -> file and DB record removed, delete event logged
    inv_stored_path = upload_dir / inv_doc["stored_filename"]
    assert inv_stored_path.exists()
    del_res = client.delete(f"/api/documents/{inv_doc['id']}")
    assert del_res.status_code == 204
    assert not inv_stored_path.exists()

    remaining_ids = {d["id"] for d in client.get("/api/documents").json()}
    assert inv_doc["id"] not in remaining_ids
    assert po_doc["id"] in remaining_ids
    assert con_doc["id"] in remaining_ids

    log_after = client.get("/api/audit-log").json()
    assert "delete" in {e["event_type"] for e in log_after}
