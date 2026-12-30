from datetime import datetime, timedelta, timezone
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.config import Settings, get_settings
from app.database import Base, get_db
from app.main import create_app
from app.models import AuditEvent, Document, Organization, User, UserSession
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
def demo_iso_env(tmp_path: Path):
    db_path = tmp_path / "demo_iso.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    cfg = Settings(
        DATABASE_URL=f"sqlite:///{db_path}",
        UPLOAD_DIR=str(upload_dir),
        STORAGE_BACKEND="local",
        DEMO_WORKSPACE_ID="demo-workspace",
        LLM_API_KEY=None,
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

    yield app, SessionLocal, upload_dir, cfg

    app.dependency_overrides.clear()
    engine.dispose()


def test_two_demo_sessions_cannot_list_read_or_delete_each_others_documents(demo_iso_env):
    app, _, upload_dir, _ = demo_iso_env

    # Demo session A
    with TestClient(app) as client_a:
        attach_csrf_header(client_a)
        r_a = client_a.post("/api/auth/demo")
        assert r_a.status_code == 200, r_a.text
        user_a = r_a.json()
        assert user_a["is_demo"] is True
        assert user_a["invite_code"] is None

        # Seeded only with synthetic data, or uploading a private doc into demo A
        up_a = client_a.post(
            "/api/documents/upload",
            files={"file": ("demo-a-private.pdf", _make_pdf("Demo A secret invoice"), "application/pdf")},
        )
        assert up_a.status_code == 201, up_a.text
        doc_a_id = up_a.json()["id"]
        doc_a_path = upload_dir / up_a.json()["stored_filename"]
        assert doc_a_path.exists()

        # Demo orgs cannot rotate invite codes
        rot = client_a.post("/api/auth/invite/rotate")
        assert rot.status_code == 403

        # Demo session B (separate temporary demo org)
        with TestClient(app) as client_b:
            attach_csrf_header(client_b)
            r_b = client_b.post("/api/auth/demo")
            assert r_b.status_code == 200, r_b.text
            user_b = r_b.json()
            assert user_b["is_demo"] is True
            assert user_b["invite_code"] is None

            # Must be completely separate demo organisations & users
            assert user_a["organization_id"] != user_b["organization_id"]
            assert user_a["id"] != user_b["id"]

            # Session B cannot list Session A's document
            docs_b = client_b.get("/api/documents").json()
            assert all(d["id"] != doc_a_id for d in docs_b)
            assert all(d["original_filename"] != "demo-a-private.pdf" for d in docs_b)

            # Session B cannot read, extract, review, or delete Session A's document
            assert client_b.get(f"/api/documents/{doc_a_id}").status_code == 404
            assert client_b.get(f"/api/documents/{doc_a_id}/extract").status_code == 404
            assert client_b.post(f"/api/contracts/{doc_a_id}/review?run_ai=false").status_code == 404
            assert client_b.delete(f"/api/documents/{doc_a_id}").status_code == 404

            # Session A's file must still exist
            assert doc_a_path.exists()

            # Settings must not expose invite_code for demo org
            settings_b = client_b.get("/api/settings/org").json()
            assert settings_b["invite_code"] is None


def test_expired_demo_orgs_and_stored_files_are_cleaned_up(demo_iso_env):
    from app.auth import cleanup_expired_demo_orgs
    from app.storage_service import get_storage_backend

    app, SessionLocal, upload_dir, cfg = demo_iso_env

    with TestClient(app) as client_old:
        attach_csrf_header(client_old)
        r_old = client_old.post("/api/auth/demo")
        assert r_old.status_code == 200
        old_org_id = r_old.json()["organization_id"]
        up = client_old.post(
            "/api/documents/upload",
            files={"file": ("old-demo.pdf", _make_pdf("Old demo file"), "application/pdf")},
        )
        assert up.status_code == 201
        old_file = upload_dir / up.json()["stored_filename"]
        assert old_file.exists()

    # Backdate the demo org's created_at past expiry (e.g. 2 days ago)
    db = SessionLocal()
    try:
        org = db.execute(select(Organization).where(Organization.id == old_org_id)).scalar_one()
        org.created_at = datetime.now(timezone.utc) - timedelta(hours=48)
        db.commit()

        deleted_count = cleanup_expired_demo_orgs(
            db=db,
            storage=get_storage_backend(cfg),
            ttl_hours=24,
        )
        assert deleted_count >= 1

        # Org, user, session, documents, and stored file must all be gone
        assert db.execute(select(Organization).where(Organization.id == old_org_id)).scalar_one_or_none() is None
        assert db.execute(select(User).where(User.organization_id == old_org_id)).scalars().all() == []
        assert db.execute(select(UserSession).where(UserSession.organization_id == old_org_id)).scalars().all() == []
        assert db.execute(select(Document).where(Document.workspace_id == old_org_id)).scalars().all() == []
        assert db.execute(select(AuditEvent).where(AuditEvent.workspace_id == old_org_id)).scalars().all() == []
        assert not old_file.exists()
    finally:
        db.close()


def test_demo_creation_is_rate_limited(demo_iso_env):
    app, _, _, _ = demo_iso_env
    statuses = []
    with TestClient(app) as client:
        attach_csrf_header(client)
        for _ in range(12):
            statuses.append(client.post("/api/auth/demo").status_code)
    assert 429 in statuses
