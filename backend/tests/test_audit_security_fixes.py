from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.audit_chain import verify_audit_chain
from app.config import Settings, get_settings
from app.database import Base, get_db
from app.gstin import make_valid_gstin
from app.main import create_app
from app.models import AuditEvent, InvoiceRecord
from app.synthetic_pdfs import generate_synthetic_invoice_pdf, generate_synthetic_po_pdf
from tests.csrf_helper import attach_csrf_header

SUPP_GSTIN = make_valid_gstin("27AABCS1234F1Z")
BUYER_GSTIN = make_valid_gstin("27AAACB5678G1Z")


def _make_pdf(text: str) -> bytes:
    doc = pymupdf.open()
    try:
        page = doc.new_page()
        page.insert_text((40, 60), text)
        return doc.tobytes()
    finally:
        doc.close()


@pytest.fixture()
def sec_env(tmp_path: Path):
    db_path = tmp_path / "sec.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    cfg = Settings(DATABASE_URL=f"sqlite:///{db_path}", UPLOAD_DIR=str(upload_dir), STORAGE_BACKEND="local")
    app = create_app()

    def odb():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = odb
    app.dependency_overrides[get_settings] = lambda: cfg
    yield app, SessionLocal
    app.dependency_overrides.clear()
    engine.dispose()


def test_public_post_audit_log_is_removed(sec_env):
    app, _ = sec_env
    with TestClient(app) as client:
        attach_csrf_header(client)
        assert client.post("/api/auth/demo").status_code == 200
        res = client.post(
            "/api/audit-log",
            json={"event_type": "correction", "subject": "spoofed", "summary": "fake"},
        )
        assert res.status_code == 405


def test_delete_all_data_preserves_audit_chain_and_appends_delete_event(sec_env):
    app, SessionLocal = sec_env
    with TestClient(app) as client:
        attach_csrf_header(client)
        reg = client.post(
            "/api/auth/register",
            json={
                "email": "admin@keep-log.in",
                "password": "StrongPassword!1",
                "full_name": "Admin",
                "organization_name": "Keep Log Co",
            },
        )
        assert reg.status_code == 201
        org_id = reg.json()["organization_id"]

        up = client.post(
            "/api/documents/upload",
            files={"file": ("doc.pdf", _make_pdf("Hello world invoice"), "application/pdf")},
        )
        assert up.status_code == 201
        before_events = client.get("/api/audit-log").json()
        assert len(before_events) >= 1
        before_ids = {e["id"] for e in before_events}

        del_res = client.delete("/api/settings/org/data")
        assert del_res.status_code == 200
        assert client.get("/api/documents").json() == []

        after_events = client.get("/api/audit-log").json()
        after_ids = {e["id"] for e in after_events}
        # All prior events MUST be preserved, plus a new deletion event appended
        assert before_ids.issubset(after_ids)
        assert len(after_events) == len(before_events) + 1
        assert after_events[0]["event_type"] == "delete"

        db = SessionLocal()
        try:
            chain_rows = (
                db.execute(
                    select(AuditEvent)
                    .where(AuditEvent.workspace_id == org_id)
                    .order_by(AuditEvent.id.asc())
                )
                .scalars()
                .all()
            )
            verify = verify_audit_chain(list(chain_rows))
            assert verify["valid"] is True
        finally:
            db.close()


def test_invoice_record_persists_hand_corrected_invoice_for_duplicate_detection(sec_env):
    app, SessionLocal = sec_env
    with TestClient(app) as client:
        attach_csrf_header(client)
        assert client.post("/api/auth/demo").status_code == 200

        po = client.post(
            "/api/documents/upload",
            files={"file": ("po.pdf", generate_synthetic_po_pdf(), "application/pdf")},
        ).json()
        # Upload two docs whose raw page text has NO structured invoice number/GSTIN
        inv1 = client.post(
            "/api/documents/upload",
            files={"file": ("scan1.pdf", _make_pdf("Blurry scan 1"), "application/pdf")},
        ).json()
        inv2 = client.post(
            "/api/documents/upload",
            files={"file": ("scan2.pdf", _make_pdf("Blurry scan 2"), "application/pdf")},
        ).json()

        po_data = client.get(f"/api/documents/{po['id']}/extract").json()
        corrected_inv = {
            "doc_type": "invoice",
            "supplier_name": "Apex Pvt Ltd",
            "supplier_gstin": SUPP_GSTIN,
            "buyer_name": "Bharat MSME",
            "buyer_gstin": BUYER_GSTIN,
            "doc_number": "INV-MANUAL-777",
            "doc_date": "2026-12-10",
            "place_of_supply": "27 - Maharashtra",
            "gst_rate": "18",
            "line_items": [
                {"description": "Laptop stand", "quantity": "1", "unit_price": "100.00", "line_total": "100.00"}
            ],
            "subtotal": "100.00",
            "cgst": "9.00",
            "sgst": "9.00",
            "igst": "0.00",
            "grand_total": "118.00",
        }

        # Confirm inv1 with hand-corrected GSTIN & doc_number -> persisted in InvoiceRecord
        r1 = client.post(
            "/api/audit/run",
            json={"po_document_id": po["id"], "invoice_document_id": inv1["id"], "po_data": po_data, "invoice_data": corrected_inv},
        )
        assert r1.status_code == 200

        db = SessionLocal()
        try:
            rec = db.execute(
                select(InvoiceRecord).where(InvoiceRecord.document_id == inv1["id"])
            ).scalar_one_or_none()
            assert rec is not None
            assert rec.invoice_number == "INV-MANUAL-777"
            assert rec.supplier_gstin == SUPP_GSTIN
        finally:
            db.close()

        # Run inv2 with the SAME corrected GSTIN & doc_number -> duplicate MUST be flagged!
        r2 = client.post(
            "/api/audit/run",
            json={"po_document_id": po["id"], "invoice_document_id": inv2["id"], "po_data": po_data, "invoice_data": corrected_inv},
        )
        assert r2.status_code == 200
        assert any(f["code"] == "duplicate_invoice" for f in r2.json()["findings"])


def test_audit_run_ignores_client_existing_invoices_and_validates_org_doc_ids(sec_env):
    app, _ = sec_env

    # Org A creates a PO
    with TestClient(app) as client_a:
        attach_csrf_header(client_a)
        assert client_a.post(
            "/api/auth/register",
            json={"email": "a@iso.in", "password": "StrongPassword!1", "full_name": "A", "organization_name": "Org A"},
        ).status_code == 201
        po_a = client_a.post(
            "/api/documents/upload",
            files={"file": ("po_a.pdf", generate_synthetic_po_pdf(), "application/pdf")},
        ).json()
        po_a_data = client_a.get(f"/api/documents/{po_a['id']}/extract").json()
        inv_a_data = {
            **po_a_data,
            "doc_type": "invoice",
            "doc_number": "INV-SPOOF-CHECK",
        }

        # Client sends fake existing_invoices claiming duplicate -> MUST BE IGNORED
        r_ignore = client_a.post(
            "/api/audit/run",
            json={
                "po_document_id": po_a["id"],
                "po_data": po_a_data,
                "invoice_data": inv_a_data,
                "existing_invoices": [
                    {"id": "fake-id", "doc_number": "INV-SPOOF-CHECK", "supplier_gstin": SUPP_GSTIN}
                ],
            },
        )
        assert r_ignore.status_code == 200
        assert not any(f["code"] == "duplicate_invoice" for f in r_ignore.json()["findings"])

    # Org B tries to pass Org A's po_document_id -> MUST be rejected with 404
    with TestClient(app) as client_b:
        attach_csrf_header(client_b)
        assert client_b.post(
            "/api/auth/register",
            json={"email": "b@iso.in", "password": "StrongPassword!1", "full_name": "B", "organization_name": "Org B"},
        ).status_code == 201
        r_cross = client_b.post(
            "/api/audit/run",
            json={
                "po_document_id": po_a["id"],
                "po_data": po_a_data,
                "invoice_data": inv_a_data,
            },
        )
        assert r_cross.status_code == 404
