from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.auth import SESSION_COOKIE_NAME, verify_password
from app.config import Settings, get_settings
from app.database import Base, get_db
from app.main import create_app
from app.models import User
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
def auth_env(tmp_path: Path):
    db_path = tmp_path / "auth_iso.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    test_settings = Settings(
        DATABASE_URL=f"sqlite:///{db_path}",
        UPLOAD_DIR=str(upload_dir),
        DEMO_WORKSPACE_ID="demo-workspace",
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


def test_unauthenticated_requests_return_401(auth_env):
    app, _, _ = auth_env
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/auth/me").status_code == 401
        assert client.get("/api/documents").status_code == 401
        assert client.get("/api/audit-log").status_code == 401
        assert client.post("/api/demo/load").status_code == 401


def test_password_hashed_and_cookie_is_httponly(auth_env):
    app, SessionLocal, _ = auth_env
    raw_password = "StrongPassword!123"

    with TestClient(app) as client:
        attach_csrf_header(client)
        res = client.post(
            "/api/auth/register",
            json={
                "email": "owner@alpha.in",
                "password": raw_password,
                "full_name": "Alpha Owner",
                "organization_name": "Alpha Traders",
            },
        )
        assert res.status_code == 201, res.text
        set_cookie = res.headers.get("set-cookie", "").lower()
        assert SESSION_COOKIE_NAME in set_cookie
        assert "httponly" in set_cookie

        # Verify password is stored hashed with scrypt, never plaintext
        db = SessionLocal()
        try:
            user = db.execute(select(User).where(User.email == "owner@alpha.in")).scalar_one()
            assert user.password_hash != raw_password
            assert user.password_hash.startswith("scrypt$")
            assert verify_password(raw_password, user.password_hash)
            assert not verify_password("wrong-password", user.password_hash)
        finally:
            db.close()

        # Logout clears session so /me returns 401
        assert client.post("/api/auth/logout").status_code == 204
        assert client.get("/api/auth/me").status_code == 401

        # Wrong password rejected
        bad = client.post(
            "/api/auth/login",
            json={"email": "owner@alpha.in", "password": "wrong-password"},
        )
        assert bad.status_code == 401

        # Valid login works
        ok = client.post(
            "/api/auth/login",
            json={"email": "owner@alpha.in", "password": raw_password},
        )
        assert ok.status_code == 200
        assert ok.json()["organization_name"] == "Alpha Traders"


def test_cross_organization_data_isolation(auth_env):
    app, _, upload_dir = auth_env

    # Org A registers & uploads a confidential document
    with TestClient(app) as client_a:
        attach_csrf_header(client_a)
        reg_a = client_a.post(
            "/api/auth/register",
            json={
                "email": "alice@org-a.in",
                "password": "AlicePassword!1",
                "full_name": "Alice A",
                "organization_name": "Org A Pvt Ltd",
            },
        )
        assert reg_a.status_code == 201
        org_a_id = reg_a.json()["organization_id"]

        up_a = client_a.post(
            "/api/documents/upload",
            files={"file": ("org-a-secret.pdf", _make_pdf("Org A Private Invoice"), "application/pdf")},
        )
        assert up_a.status_code == 201
        doc_a_id = up_a.json()["id"]
        doc_a_path = upload_dir / up_a.json()["stored_filename"]
        assert doc_a_path.exists()

    # Org B registers (different org)
    with TestClient(app) as client_b:
        attach_csrf_header(client_b)
        reg_b = client_b.post(
            "/api/auth/register",
            json={
                "email": "bob@org-b.in",
                "password": "BobPassword!1",
                "full_name": "Bob B",
                "organization_name": "Org B Pvt Ltd",
            },
        )
        assert reg_b.status_code == 201
        org_b_id = reg_b.json()["organization_id"]
        assert org_a_id != org_b_id

        # 1. Org B sees ZERO documents (even if attempting to spoof organization_id/workspace_id query param)
        assert client_b.get("/api/documents").json() == []
        assert client_b.get(f"/api/documents?workspace_id={org_a_id}").json() == []

        # 2. Org B CANNOT read, extract, review, or delete Org A's document
        assert client_b.get(f"/api/documents/{doc_a_id}").status_code == 404
        assert client_b.get(f"/api/documents/{doc_a_id}/extract").status_code == 404
        assert client_b.post(f"/api/contracts/{doc_a_id}/review").status_code == 404
        assert client_b.delete(f"/api/documents/{doc_a_id}").status_code == 404

        # 3. Org A's file on disk MUST still exist
        assert doc_a_path.exists()

        # 4. Org B's audit log MUST NOT contain Org A's events
        b_events = client_b.get("/api/audit-log").json()
        assert all("org-a-secret.pdf" not in e["subject"] for e in b_events)


def test_one_click_demo_account_login(auth_env):
    app, _, _ = auth_env
    with TestClient(app) as client:
        attach_csrf_header(client)
        res = client.post("/api/auth/demo")
        assert res.status_code == 200
        user = res.json()
        assert user["is_demo"] is True
        assert user["organization_id"].startswith("demo-")
        assert user["invite_code"] is None

        # Cookie allows accessing workspace routes
        assert client.get("/api/auth/me").status_code == 200
        assert client.get("/api/documents").status_code == 200
