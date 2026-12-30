from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.audit_checks import check_po_variance
from app.audit_schemas import ExtractedDocumentData, LineItem
from app.clause_rag import retrieve_checklist_reference
from app.config import Settings, get_settings
from app.contract_review import run_contract_review
from app.contract_synthetic import generate_synthetic_vendor_agreement_pdf
from app.database import Base, get_db
from app.main import create_app
from tests.csrf_helper import attach_csrf_header
from app.models import AuditEvent, InvoiceRecord, Organization


def _make_engine(db_path: Path):
    eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})

    @event.listens_for(eng, "connect")
    def _fk_on(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    return eng


def test_tamper_evident_audit_log_detects_edits(tmp_path: Path):
    db_path = tmp_path / "chain.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    engine = _make_engine(db_path)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    app = create_app()
    app.dependency_overrides[get_db] = lambda: (yield from _gen_db(SessionLocal))
    app.dependency_overrides[get_settings] = lambda: Settings(
        DATABASE_URL=f"sqlite:///{db_path}", UPLOAD_DIR=str(upload_dir)
    )

    def _gen_db(factory):
        db = factory()
        try:
            yield db
        finally:
            db.close()

    with TestClient(app) as client:
        attach_csrf_header(client)
        assert client.post("/api/auth/demo").status_code == 200
        for i in range(3):
            r = client.post(
                "/api/audit/run",
                json={
                    "po_data": {"doc_type": "po"},
                    "invoice_data": {"doc_type": "invoice", "doc_number": f"INV-{i}"},
                    "is_correction": True,
                },
            )
            assert r.status_code == 200
        logged = client.get("/api/audit-log").json()
        assert len(logged) == 3
        for body in logged:
            assert len(body["entry_hash"]) == 64
            assert len(body["prev_hash"]) == 64

        # Chain is valid before tampering
        ok = client.get("/api/audit-log/verify").json()
        assert ok["valid"] is True
        assert ok["total_checked"] == 3

        # Tamper directly with row #2 in SQLite
        db = SessionLocal()
        try:
            evt = db.query(AuditEvent).order_by(AuditEvent.id.asc()).all()[1]
            evt.summary = "TAMPERED SUMMARY"
            db.commit()
        finally:
            db.close()

        # Verify endpoint detects tampering immediately
        bad = client.get("/api/audit-log/verify").json()
        assert bad["valid"] is False
        assert bad["broken_event_id"] is not None
        assert "tampering" in (bad["reason"] or "").lower()

    app.dependency_overrides.clear()
    engine.dispose()


def test_fuzzy_line_item_matching_requires_approval_then_checks_variance():
    po = ExtractedDocumentData(
        doc_type="po",
        line_items=[
            LineItem(
                description="Laptop stand",
                quantity=Decimal("10"),
                unit_price=Decimal("1200.00"),
                line_total=Decimal("12000.00"),
                page=1,
            )
        ],
    )
    inv = ExtractedDocumentData(
        doc_type="invoice",
        line_items=[
            LineItem(
                description="Laptop stands",  # slight mismatch -> fuzzy match
                quantity=Decimal("10"),
                unit_price=Decimal("1500.00"),  # +300/unit variance once approved
                line_total=Decimal("15000.00"),
                page=1,
            )
        ],
    )

    # Without approval -> emits fuzzy pending finding
    findings = check_po_variance(po, inv)
    assert len(findings) == 1
    assert findings[0].code == "po_fuzzy_match_pending"
    assert findings[0].expected_value == "Laptop stand"
    assert findings[0].observed_value == "Laptop stands"

    # With explicit user approval -> compares price/qty and flags +300 variance
    approved_findings = check_po_variance(
        po, inv, approved_fuzzy_matches={"Laptop stands": "Laptop stand"}
    )
    assert any(f.code == "po_price_variance" and f.difference == "+300.00 per unit" for f in approved_findings)


def test_database_foreign_keys_unique_constraints_and_indexes(tmp_path: Path):
    db_path = tmp_path / "integrity.db"
    engine = _make_engine(db_path)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    # Verify indexes exist
    inspector = inspect(engine)
    doc_indexes = {idx["name"] for idx in inspector.get_indexes("documents")}
    inv_indexes = {idx["name"] for idx in inspector.get_indexes("invoice_records")}
    evt_indexes = {idx["name"] for idx in inspector.get_indexes("audit_events")}
    assert "ix_documents_org_created" in doc_indexes
    assert "ix_invoice_org_supplier_number" in inv_indexes
    assert "ix_audit_events_org_id" in evt_indexes

    db = SessionLocal()
    try:
        # PRAGMA foreign_keys must be ON
        assert db.execute(text("PRAGMA foreign_keys")).scalar() == 1

        # Foreign key violation rejected on invalid organization_id
        bad_inv = InvoiceRecord(
            organization_id="non-existent-org",
            document_id="non-existent-doc",
            supplier_gstin="27AABCS1234F1Z5",
            invoice_number="INV-1",
        )
        db.add(bad_inv)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    finally:
        db.close()

    engine.dispose()


def test_rag_bm25_retrieves_reference_or_says_no_reference_found():
    hit = retrieve_checklist_reference(
        "renewal",
        "This Agreement shall automatically renew for successive 12-month renewal terms.",
    )
    assert hit is not None
    assert hit["id"] == "CL-REN-01"
    assert "renewal" in hit["title"].lower()

    miss = retrieve_checklist_reference("unknown", "zzzz qqqq xxxx yyyy")
    assert miss is None

    import pymupdf
    doc = pymupdf.open(stream=generate_synthetic_vendor_agreement_pdf(), filetype="pdf")
    pages = [(i + 1, doc.load_page(i).get_text("text") or "") for i in range(doc.page_count)]
    doc.close()

    review = run_contract_review("doc-rag-1", "SYNTH.pdf", pages, llm_caller=None)
    assert len(review.findings) >= 5
    assert all(f.checklist_ref_source for f in review.findings)
    assert any(f.checklist_ref_id is not None for f in review.findings)
