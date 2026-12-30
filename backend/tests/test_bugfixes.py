from datetime import datetime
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


def _make_user_pdf(text: str = "User uploaded document content") -> bytes:
    doc = pymupdf.open()
    try:
        page = doc.new_page()
        page.insert_text((72, 72), text)
        return doc.tobytes()
    finally:
        doc.close()


@pytest.fixture()
def fix_client(tmp_path: Path):
    db_path = tmp_path / "fixes.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    test_settings = Settings(
        DATABASE_URL=f"sqlite:///{db_path}",
        UPLOAD_DIR=str(upload_dir),
        DEMO_WORKSPACE_ID="fix-test-workspace",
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


def test_audit_log_endpoint_exists_and_returns_200(fix_client):
    client, _ = fix_client
    res = client.get("/api/audit-log")
    assert res.status_code == 200
    assert res.json() == []

    # Public POST /api/audit-log is removed (405); events are logged server-side by actions
    post_res = client.post(
        "/api/audit-log",
        json={
            "event_type": "correction",
            "subject": "INV-1",
            "summary": "Manual correction test",
        },
    )
    assert post_res.status_code == 405

    # Server-side action logs an event
    up = client.post(
        "/api/documents/upload",
        files={"file": ("audit-check.pdf", _make_user_pdf("Hello"), "application/pdf")},
    )
    assert up.status_code == 201
    assert len(client.get("/api/audit-log").json()) == 1


def test_timestamps_are_timezone_aware_utc(fix_client):
    client, _ = fix_client
    up = client.post(
        "/api/documents/upload",
        files={"file": ("user-note.pdf", _make_user_pdf(), "application/pdf")},
    )
    assert up.status_code == 201
    doc_created_at = up.json()["created_at"]
    assert doc_created_at.endswith("+00:00") or doc_created_at.endswith("Z")
    parsed_doc_dt = datetime.fromisoformat(doc_created_at.replace("Z", "+00:00"))
    assert parsed_doc_dt.utcoffset().total_seconds() == 0

    docs = client.get("/api/documents").json()
    assert docs[0]["created_at"].endswith("+00:00") or docs[0]["created_at"].endswith("Z")

    events = client.get("/api/audit-log").json()
    assert len(events) >= 1
    evt_ts = events[0]["created_at"]
    assert evt_ts.endswith("+00:00") or evt_ts.endswith("Z")
    parsed_evt_dt = datetime.fromisoformat(evt_ts.replace("Z", "+00:00"))
    assert parsed_evt_dt.utcoffset().total_seconds() == 0


def test_load_demo_data_reuses_existing_demo_docs_and_preserves_user_uploads(fix_client):
    client, upload_dir = fix_client

    # Upload a user file first
    user_res = client.post(
        "/api/documents/upload",
        files={"file": ("my-real-contract.pdf", _make_user_pdf("Real user PDF"), "application/pdf")},
    )
    assert user_res.status_code == 201
    user_doc_id = user_res.json()["id"]
    user_stored = upload_dir / user_res.json()["stored_filename"]
    assert user_stored.exists()

    # Load demo data first time -> 1 user + 3 demo = 4 docs
    d1 = client.post("/api/demo/load")
    assert d1.status_code == 201
    docs_after_first = client.get("/api/documents").json()
    assert len(docs_after_first) == 4
    first_demo_ids = {
        d["id"]
        for d in docs_after_first
        if d["id"] != user_doc_id
    }
    first_demo_files = {
        d["stored_filename"]
        for d in docs_after_first
        if d["id"] != user_doc_id
    }
    assert len(first_demo_ids) == 3

    # Load demo data second time -> STILL 1 user + 3 demo = 4 docs, REUSED (same IDs & files)
    d2 = client.post("/api/demo/load")
    assert d2.status_code == 201
    docs_after_second = client.get("/api/documents").json()
    assert len(docs_after_second) == 4
    second_demo_ids = {
        d["id"]
        for d in docs_after_second
        if d["id"] != user_doc_id
    }
    assert second_demo_ids == first_demo_ids

    # User document and reused demo files untouched in DB and on disk
    remaining_ids = {d["id"] for d in docs_after_second}
    assert user_doc_id in remaining_ids
    assert user_stored.exists()
    for stored_name in first_demo_files:
        assert (upload_dir / stored_name).exists()

    # Loading demo pair again also reuses existing PO & Invoice documents (no duplicates)
    pair1 = client.post("/api/audit/demo-pair")
    assert pair1.status_code == 201
    pair2 = client.post("/api/audit/demo-pair")
    assert pair2.status_code == 201
    assert pair1.json()["po_document_id"] == pair2.json()["po_document_id"]
    assert pair1.json()["invoice_document_id"] == pair2.json()["invoice_document_id"]
    assert len(client.get("/api/documents").json()) == 4


def test_audit_summary_separates_issues_from_passed_checks(fix_client):
    client, _ = fix_client
    res = client.post("/api/demo/load")
    assert res.status_code == 201
    summary = res.json()["invoice_audit_summary"]
    assert summary["info"] >= 2  # both GSTIN checks passed
    assert summary["passed_count"] == summary["info"]
    assert summary["issues_count"] == summary["total_findings"] - summary["info"]
    assert summary["issues_count"] > 0
    assert summary["issues_count"] < summary["total_findings"]
