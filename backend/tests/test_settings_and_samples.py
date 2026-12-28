from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import Settings, get_settings
from app.database import Base, get_db
from app.main import create_app
from app.synthetic_pdfs import generate_synthetic_invoice_pdf
from tests.csrf_helper import attach_csrf_header


@pytest.fixture()
def settings_env(tmp_path: Path):
    db_path = tmp_path / "settings_test.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    test_settings = Settings(
        DATABASE_URL=f"sqlite:///{db_path}",
        UPLOAD_DIR=str(upload_dir),
        DEMO_WORKSPACE_ID="demo-workspace",
    )

    app = create_app()
    app.dependency_overrides[get_db] = lambda: (yield from _get_db(TestingSessionLocal))
    app.dependency_overrides[get_settings] = lambda: test_settings

    def _get_db(factory):
        db = factory()
        try:
            yield db
        finally:
            db.close()

    yield app, upload_dir

    app.dependency_overrides.clear()
    engine.dispose()


def test_download_synthetic_sample_pdfs(settings_env):
    app, _ = settings_env
    with TestClient(app) as client:
        for sample in ("po", "invoice", "contract"):
            res = client.get(f"/api/samples/{sample}")
            assert res.status_code == 200
            assert res.headers["content-type"] == "application/pdf"
            assert "attachment" in res.headers["content-disposition"].lower()
            assert res.content.startswith(b"%PDF-")

        assert client.get("/api/samples/nonexistent").status_code == 404


def test_org_settings_members_and_admin_only_delete_all_data(settings_env):
    app, upload_dir = settings_env

    # Org A Admin creates org and uploads a file
    with TestClient(app) as admin_a:
        attach_csrf_header(admin_a)
        reg_a = admin_a.post(
            "/api/auth/register",
            json={
                "email": "admin@org-a.in",
                "password": "AdminPassword!1",
                "full_name": "Admin A",
                "organization_name": "Org A Traders",
            },
        )
        assert reg_a.status_code == 201
        invite_code = reg_a.json()["invite_code"]

        up_a = admin_a.post(
            "/api/documents/upload",
            files={"file": ("inv-a.pdf", generate_synthetic_invoice_pdf(), "application/pdf")},
        )
        assert up_a.status_code == 201
        file_a = upload_dir / up_a.json()["stored_filename"]
        assert file_a.exists()

    # Org B Admin uploads a separate file that MUST survive Org A's delete-all
    with TestClient(app) as admin_b:
        attach_csrf_header(admin_b)
        assert (
            admin_b.post(
                "/api/auth/register",
                json={
                    "email": "admin@org-b.in",
                    "password": "AdminBPassword!1",
                    "full_name": "Admin B",
                    "organization_name": "Org B Exports",
                },
            ).status_code
            == 201
        )
        up_b = admin_b.post(
            "/api/documents/upload",
            files={"file": ("inv-b.pdf", generate_synthetic_invoice_pdf(), "application/pdf")},
        )
        assert up_b.status_code == 201
        file_b = upload_dir / up_b.json()["stored_filename"]
        assert file_b.exists()

    # Member joins Org A -> can view settings/members, CANNOT see invite_code or delete all data (403)
    with TestClient(app) as member_a:
        attach_csrf_header(member_a)
        assert (
            member_a.post(
                "/api/auth/register",
                json={
                    "email": "member@org-a.in",
                    "password": "MemberPassword!1",
                    "full_name": "Member A",
                    "invite_code": invite_code,
                },
            ).status_code
            == 201
        )
        s = member_a.get("/api/settings/org").json()
        assert s["organization_name"] == "Org A Traders"
        assert s["role"] == "member"
        assert s["invite_code"] is None
        assert len(s["members"]) == 2

        deny = member_a.delete("/api/settings/org/data")
        assert deny.status_code == 403
        assert file_a.exists()

    # Admin A CAN see invite_code and delete all Org A data (leaving Org B untouched)
    with TestClient(app) as admin_a2:
        attach_csrf_header(admin_a2)
        assert (
            admin_a2.post(
                "/api/auth/login",
                json={"email": "admin@org-a.in", "password": "AdminPassword!1"},
            ).status_code
            == 200
        )
        s = admin_a2.get("/api/settings/org").json()
        assert s["invite_code"] == invite_code
        assert len(s["members"]) == 2

        deleted = admin_a2.delete("/api/settings/org/data")
        assert deleted.status_code == 200
        assert deleted.json()["deleted_documents"] == 1
        assert admin_a2.get("/api/documents").json() == []
        assert not file_a.exists()
        assert file_b.exists()
