from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pymupdf
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.auth import SESSION_COOKIE_NAME
from app.config import Settings, get_settings
from app.database import Base, get_db
from app.main import create_app
from app.models import AuditEvent, Document, UserSession
from app.synthetic_pdfs import generate_synthetic_invoice_pdf, generate_synthetic_po_pdf
from tests.csrf_helper import attach_csrf_header


def _make_pdf(text: str) -> bytes:
    doc = pymupdf.open()
    try:
        page = doc.new_page()
        page.insert_text((72, 72), text)
        return doc.tobytes()
    finally:
        doc.close()


@pytest.fixture()
def e2e_auth_env(tmp_path: Path):
    db_path = tmp_path / "auth_e2e.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    test_settings = Settings(
        DATABASE_URL=f"sqlite:///{db_path}",
        UPLOAD_DIR=str(upload_dir),
        DEMO_WORKSPACE_ID="demo-workspace",
        GOOGLE_CLIENT_ID="939887411047-test.apps.googleusercontent.com",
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

    yield app, TestingSessionLocal, upload_dir

    app.dependency_overrides.clear()
    engine.dispose()


def test_all_protected_apis_reject_signed_out_users(e2e_auth_env):
    app, _, _ = e2e_auth_env
    fake_id = "00000000-0000-0000-0000-000000000000"
    with TestClient(app) as client:
        # Public endpoints
        assert client.get("/api/health").status_code == 200

        # Protected GET endpoints -> 401
        for path in (
            "/api/auth/me",
            "/api/documents",
            f"/api/documents/{fake_id}",
            f"/api/documents/{fake_id}/extract",
            "/api/audit-log",
            "/api/audit-log/verify",
        ):
            res = client.get(path)
            assert res.status_code == 401, f"Expected 401 for GET {path}, got {res.status_code}"

        # Protected POST / DELETE endpoints -> 401
        for path, body in (
            ("/api/auth/logout", {}),
            ("/api/auth/invite/rotate", {}),
            ("/api/audit/demo-pair", {}),
            ("/api/audit/run", {"po_data": {"doc_type": "po"}, "invoice_data": {"doc_type": "invoice"}}),
            ("/api/audit/draft-email", {"findings": []}),
            ("/api/contracts/demo", {}),
            (f"/api/contracts/{fake_id}/review", {}),
            (f"/api/contracts/{fake_id}/decision", {"decision": "accepted", "clause_type": "payment", "title": "x"}),
            ("/api/reports/export-pdf", {"report_title": "r", "document_names": [], "findings": []}),
            ("/api/demo/load", {}),
        ):
            res = client.post(path, json=body)
            assert res.status_code == 401, f"Expected 401 for POST {path}, got {res.status_code}"

        res_del = client.delete(f"/api/documents/{fake_id}")
        assert res_del.status_code == 401


def test_full_auth_lifecycle_signup_login_logout_google_invite_roles_expired_session(e2e_auth_env):
    app, SessionLocal, _ = e2e_auth_env

    # 1. Sign-up (creates org, gets admin role & invite code)
    with TestClient(app) as admin:
        attach_csrf_header(admin)
        reg = admin.post(
            "/api/auth/register",
            json={
                "email": "admin@kaveri.in",
                "password": "StrongPassword!123",
                "full_name": "Kaveri Admin",
                "organization_name": "Kaveri Pvt Ltd",
            },
        )
        assert reg.status_code == 201, reg.text
        admin_data = reg.json()
        assert admin_data["role"] == "admin"
        invite_code = admin_data["invite_code"]
        assert invite_code

        # Logout invalidates session
        assert admin.post("/api/auth/logout").status_code == 204
        assert admin.get("/api/auth/me").status_code == 401

        # Login with valid password succeeds
        login_ok = admin.post(
            "/api/auth/login",
            json={"email": "admin@kaveri.in", "password": "StrongPassword!123"},
        )
        assert login_ok.status_code == 200
        assert admin.get("/api/auth/me").status_code == 200

        # Expire session directly in DB -> rejected with 401 and cleaned up
        token = admin.cookies.get(SESSION_COOKIE_NAME)
        db = SessionLocal()
        try:
            sess = db.execute(select(UserSession).where(UserSession.token == token)).scalar_one()
            sess.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
            db.commit()
        finally:
            db.close()

        assert admin.get("/api/auth/me").status_code == 401
        db = SessionLocal()
        try:
            assert db.execute(select(UserSession).where(UserSession.token == token)).scalar_one_or_none() is None
        finally:
            db.close()

    # 2. Join by invite code -> member role (cannot rotate invite code)
    with TestClient(app) as member:
        attach_csrf_header(member)
        joined = member.post(
            "/api/auth/register",
            json={
                "email": "member@kaveri.in",
                "password": "MemberPassword!123",
                "full_name": "Kaveri Member",
                "invite_code": invite_code,
            },
        )
        assert joined.status_code == 201, joined.text
        assert joined.json()["role"] == "member"
        assert joined.json()["organization_id"] == admin_data["organization_id"]
        assert joined.json()["invite_code"] is None
        assert member.post("/api/auth/invite/rotate").status_code == 403

    # 3. Google login (valid mocked claims -> 200; invalid token -> 401)
    with patch(
        "app.main.verify_google_id_token",
        return_value={"email": "guser@kaveri.in", "name": "Google User", "sub": "g-99"},
    ):
        with TestClient(app) as gclient:
            attach_csrf_header(gclient)
            ok = gclient.post(
                "/api/auth/google",
                json={"credential": "valid-mock-token-1234567890", "invite_code": invite_code},
            )
            assert ok.status_code == 200, ok.text
            assert ok.json()["role"] == "member"
            assert ok.json()["organization_id"] == admin_data["organization_id"]

    with patch("app.main.verify_google_id_token", side_effect=ValueError("Google rejected token")):
        with TestClient(app) as bad_g:
            res = bad_g.post("/api/auth/google", json={"credential": "bad-token-1234567890"})
            assert res.status_code == 401


def test_two_orgs_cannot_access_each_others_docs_findings_or_logs_and_demo_isolated(e2e_auth_env):
    app, SessionLocal, upload_dir = e2e_auth_env

    # Load demo data inside this demo session's isolated temporary org ONLY
    with TestClient(app) as demo_client:
        attach_csrf_header(demo_client)
        demo_login = demo_client.post("/api/auth/demo")
        assert demo_login.status_code == 200
        demo_org_id = demo_login.json()["organization_id"]
        assert demo_org_id.startswith("demo-")
        demo_res = demo_client.post("/api/demo/load")
        assert demo_res.status_code == 201
        demo_doc_ids = {d["id"] for d in demo_client.get("/api/documents").json()}
        assert len(demo_doc_ids) == 3

    # Org A uploads PO + Invoice + secret doc and logs an event
    with TestClient(app) as org_a:
        attach_csrf_header(org_a)
        reg_a = org_a.post(
            "/api/auth/register",
            json={
                "email": "a@org-a.in",
                "password": "OrgAPassword!123",
                "full_name": "Admin A",
                "organization_name": "Org Alpha",
            },
        )
        assert reg_a.status_code == 201
        org_a_id = reg_a.json()["organization_id"]

        # Demo data MUST NOT leak into Org A
        assert org_a.get("/api/documents").json() == []

        up_a = org_a.post(
            "/api/documents/upload",
            files={"file": ("alpha-invoice.pdf", _make_pdf("Alpha Secret Total 55555"), "application/pdf")},
        )
        assert up_a.status_code == 201
        doc_a_id = up_a.json()["id"]
        doc_a_path = upload_dir / up_a.json()["stored_filename"]
        assert doc_a_path.exists()

        # Upload PO & Invoice in Org A and run audit to create analysis events
        po_a = org_a.post(
            "/api/documents/upload",
            files={"file": ("PO_A.pdf", generate_synthetic_po_pdf(), "application/pdf")},
        ).json()
        inv_a = org_a.post(
            "/api/documents/upload",
            files={"file": ("INV_A.pdf", generate_synthetic_invoice_pdf(), "application/pdf")},
        ).json()
        assert org_a.get(f"/api/documents/{po_a['id']}/extract").status_code == 200
        assert org_a.get(f"/api/documents/{inv_a['id']}/extract").status_code == 200

        # Export report in Org A creates an export event
        assert (
            org_a.post(
                "/api/reports/export-pdf",
                json={"report_title": "Alpha Confidential Report", "document_names": ["alpha-invoice.pdf"], "findings": []},
            ).status_code
            == 200
        )

    # Org B registers and tries every cross-org access vector by guessing Org A & Demo IDs
    with TestClient(app) as org_b:
        attach_csrf_header(org_b)
        reg_b = org_b.post(
            "/api/auth/register",
            json={
                "email": "b@org-b.in",
                "password": "OrgBPassword!123",
                "full_name": "Admin B",
                "organization_name": "Org Beta",
            },
        )
        assert reg_b.status_code == 201

        # 1. Cannot list Org A or Demo documents (even spoofing query params)
        assert org_b.get("/api/documents").json() == []
        assert org_b.get(f"/api/documents?workspace_id={org_a_id}").json() == []
        assert org_b.get("/api/documents?organization_id=demo-workspace").json() == []

        # 2. Cannot open, extract, review, or delete Org A's or Demo's documents by ID
        for target_id in (doc_a_id, *demo_doc_ids):
            assert org_b.get(f"/api/documents/{target_id}").status_code == 404
            assert org_b.get(f"/api/documents/{target_id}/extract").status_code == 404
            assert org_b.post(f"/api/contracts/{target_id}/review").status_code == 404
            assert org_b.delete(f"/api/documents/{target_id}").status_code == 404

        # 3. Cannot see Org A's or Demo's audit logs or export events
        b_logs = org_b.get("/api/audit-log").json()
        assert all("alpha-invoice.pdf" not in e["subject"] for e in b_logs)
        assert all("Alpha Confidential Report" not in e["subject"] for e in b_logs)
        assert all("SYNTHETIC_INV_2026_001.pdf" not in e["subject"] for e in b_logs)

        # 4. Verify integrity only checks Org B's own chain (0 events for new org)
        b_verify = org_b.get("/api/audit-log/verify").json()
        assert b_verify["valid"] is True
        assert b_verify["total_checked"] == 0

        # 5. Org A's file on disk and DB rows are untouched
        assert doc_a_path.exists()
        db = SessionLocal()
        try:
            assert db.execute(select(Document).where(Document.id == doc_a_id)).scalar_one_or_none() is not None
            demo_docs_db = db.execute(
                select(Document).where(Document.workspace_id == demo_org_id)
            ).scalars().all()
            assert len(demo_docs_db) == 3
            a_logs_db = db.execute(
                select(AuditEvent).where(AuditEvent.workspace_id == org_a_id)
            ).scalars().all()
            assert any(e.subject == "Alpha Confidential Report" for e in a_logs_db)
        finally:
            db.close()
