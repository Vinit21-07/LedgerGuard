from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.audit_chain import verify_audit_chain
from app.config import Settings, get_settings
from app.contract_review import detect_clauses_by_rules, validate_and_merge_llm_findings
from app.contract_synthetic import generate_synthetic_vendor_agreement_pdf
from app.database import Base, get_db
from app.main import _log_audit_event_locked, _workspace_advisory_lock_key, create_app
from app.models import AuditEvent
from app.synthetic_pdfs import generate_synthetic_invoice_pdf, generate_synthetic_po_pdf
from tests.csrf_helper import attach_csrf_header


def test_concurrent_log_events_keep_hash_chain_valid(tmp_path: Path):
    db_path = tmp_path / "concurrent_chain.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    workspace_id = "org-concurrent-test"
    total_events = 40

    def write_one(i: int) -> None:
        db = SessionLocal()
        try:
            _log_audit_event_locked(
                db=db,
                workspace_id=workspace_id,
                event_type="analysis",
                subject=f"doc-{i}",
                summary=f"Concurrent event #{i}",
            )
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=10) as pool:
        futures = [pool.submit(write_one, i) for i in range(total_events)]
        for fut in futures:
            fut.result()

    db = SessionLocal()
    try:
        events = (
            db.execute(
                select(AuditEvent)
                .where(AuditEvent.workspace_id == workspace_id)
                .order_by(AuditEvent.id.asc())
            )
            .scalars()
            .all()
        )
        assert len(events) == total_events
        result = verify_audit_chain(list(events))
        assert result["valid"] is True, result
        assert result["total_checked"] == total_events
        assert result["broken_event_id"] is None
    finally:
        db.close()
        engine.dispose()

    # Ensure advisory lock key helper is deterministic signed 64-bit integer
    key1 = _workspace_advisory_lock_key(workspace_id)
    key2 = _workspace_advisory_lock_key(workspace_id)
    assert key1 == key2
    assert -(2**63) <= key1 < 2**63


def test_duplicate_ai_and_rule_contract_findings_are_removed():
    page_text = (
        "2. Term and Auto-Renewal\n"
        "This Agreement shall automatically renew for successive 12 month terms "
        "unless either party provides written notice of non-renewal at least 30 days "
        "prior to the end of the then-current term."
    )
    pages = [(1, page_text)]
    rule_findings = detect_clauses_by_rules(pages)
    assert any(f.clause_type == "renewal" for f in rule_findings)

    # AI returns an overlapping quote inside the same renewal clause on page 1
    raw_llm = [
        {
            "clause_type": "renewal",
            "title": "AI duplicate auto-renewal",
            "exact_quote": (
                "This Agreement shall automatically renew for successive 12 month terms "
                "unless either party provides written notice of non-renewal"
            ),
            "page": 1,
            "severity": "high",
            "explanation": "Duplicate finding from AI.",
            "lawyer_question": "Should we remove auto-renewal?",
        }
    ]
    merged, discarded = validate_and_merge_llm_findings(raw_llm, pages, rule_findings)
    assert discarded == 0
    assert merged == []  # duplicate removed, rule finding kept


def test_passive_dashboard_reads_do_not_log_events_or_call_ai(tmp_path: Path):
    db_path = tmp_path / "passive.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    cfg = Settings(
        DATABASE_URL=f"sqlite:///{db_path}",
        UPLOAD_DIR=str(upload_dir),
        STORAGE_BACKEND="local",
        LLM_API_KEY="fake-key",
    )
    app = create_app()

    def override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: cfg

    try:
        with TestClient(app) as client:
            attach_csrf_header(client)
            assert client.post("/api/auth/demo").status_code == 200
            po_res = client.post(
                "/api/documents/upload",
                files={"file": ("po_1.pdf", generate_synthetic_po_pdf(), "application/pdf")},
            )
            inv_res = client.post(
                "/api/documents/upload",
                files={"file": ("inv_1.pdf", generate_synthetic_invoice_pdf(), "application/pdf")},
            )
            con_res = client.post(
                "/api/documents/upload",
                files={"file": ("contract_1.pdf", generate_synthetic_vendor_agreement_pdf(), "application/pdf")},
            )
            assert po_res.status_code == 201 and inv_res.status_code == 201 and con_res.status_code == 201

            before_count = len(client.get("/api/audit-log").json())

            po_data = client.get(f"/api/documents/{po_res.json()['id']}/extract").json()
            inv_data = client.get(f"/api/documents/{inv_res.json()['id']}/extract").json()

            # Passive audit read -> no event logged
            r_audit = client.post(
                "/api/audit/run",
                json={
                    "po_document_id": po_res.json()["id"],
                    "invoice_document_id": inv_res.json()["id"],
                    "po_data": po_data,
                    "invoice_data": inv_data,
                    "log_event": False,
                },
            )
            assert r_audit.status_code == 200

            # Passive contract read -> no AI call and no event logged
            with patch("app.main.call_optional_llm") as llm_mock:
                r_con = client.post(
                    f"/api/contracts/{con_res.json()['id']}/review?run_ai=false&log_event=false"
                )
                assert r_con.status_code == 200
                llm_mock.assert_not_called()

            after_count = len(client.get("/api/audit-log").json())
            assert after_count == before_count
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
