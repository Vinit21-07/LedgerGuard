import time
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import Settings, get_settings
from app.database import Base, get_db
from app.google_auth import validate_google_claims
from app.main import create_app
from tests.csrf_helper import attach_csrf_header


@pytest.fixture()
def auth_ext_env(tmp_path: Path):
    db_path = tmp_path / "auth_ext.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    test_settings = Settings(
        DATABASE_URL=f"sqlite:///{db_path}",
        UPLOAD_DIR=str(upload_dir),
        DEMO_WORKSPACE_ID="demo-workspace",
        GOOGLE_CLIENT_ID="12345-test.apps.googleusercontent.com",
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

    yield app, test_settings

    app.dependency_overrides.clear()
    engine.dispose()


def test_csrf_protection_blocks_missing_or_bad_header(auth_ext_env):
    app, _ = auth_ext_env
    with TestClient(app) as raw_client:
        res = raw_client.post("/api/auth/demo")
        assert res.status_code == 200
        assert raw_client.cookies.get("lg_csrf")

        # Mutation WITHOUT X-CSRF-Token header -> 403
        no_csrf = raw_client.post("/api/auth/logout")
        assert no_csrf.status_code == 403
        assert "csrf" in no_csrf.json()["detail"].lower()

        # Mutation WITH WRONG X-CSRF-Token header -> 403
        bad_csrf = raw_client.post(
            "/api/auth/logout", headers={"X-CSRF-Token": "wrong-token"}
        )
        assert bad_csrf.status_code == 403

        # Mutation WITH MATCHING X-CSRF-Token header -> 204
        ok_csrf = raw_client.post(
            "/api/auth/logout",
            headers={"X-CSRF-Token": raw_client.cookies.get("lg_csrf")},
        )
        assert ok_csrf.status_code == 204


def test_login_rate_limiting_returns_429(auth_ext_env):
    app, _ = auth_ext_env
    app.state.rate_limiter.max_attempts = 3
    db_gen = app.dependency_overrides[get_db]()
    db = next(db_gen)
    try:
        app.state.rate_limiter.reset(db)
    finally:
        db.close()

    with TestClient(app) as client:
        for _ in range(3):
            r = client.post(
                "/api/auth/login",
                json={"email": "spam@example.com", "password": "wrong"},
            )
            assert r.status_code == 401

        blocked = client.post(
            "/api/auth/login",
            json={"email": "spam@example.com", "password": "wrong"},
        )
        assert blocked.status_code == 429
        assert "retry-after" in {k.lower() for k in blocked.headers.keys()}


def test_invite_code_join_and_admin_vs_member_roles(auth_ext_env):
    app, _ = auth_ext_env
    with TestClient(app) as admin_client:
        attach_csrf_header(admin_client)
        reg = admin_client.post(
            "/api/auth/register",
            json={
                "email": "admin@msme.in",
                "password": "AdminPassword!1",
                "full_name": "Org Admin",
                "organization_name": "MSME One",
            },
        )
        assert reg.status_code == 201, reg.text
        admin_user = reg.json()
        assert admin_user["role"] == "admin"
        invite_code = admin_user["invite_code"]
        assert invite_code and invite_code.startswith("LG-")

        # Invalid invite code rejected
        bad_join = admin_client.post(
            "/api/auth/register",
            json={
                "email": "bad@msme.in",
                "password": "MemberPassword!1",
                "full_name": "Bad Join",
                "invite_code": "LG-0000-0000",
            },
        )
        assert bad_join.status_code == 404

    with TestClient(app) as member_client:
        attach_csrf_header(member_client)
        join = member_client.post(
            "/api/auth/register",
            json={
                "email": "member@msme.in",
                "password": "MemberPassword!1",
                "full_name": "Team Member",
                "invite_code": invite_code,
            },
        )
        assert join.status_code == 201, join.text
        member_user = join.json()
        assert member_user["role"] == "member"
        assert member_user["organization_id"] == admin_user["organization_id"]
        assert member_user["invite_code"] is None

        # Member CANNOT rotate invite code -> 403
        deny = member_client.post("/api/auth/invite/rotate")
        assert deny.status_code == 403

    with TestClient(app) as admin_client2:
        attach_csrf_header(admin_client2)
        assert (
            admin_client2.post(
                "/api/auth/login",
                json={"email": "admin@msme.in", "password": "AdminPassword!1"},
            ).status_code
            == 200
        )
        rotated = admin_client2.post("/api/auth/invite/rotate")
        assert rotated.status_code == 200
        assert rotated.json()["invite_code"] != invite_code


def test_google_claims_validation():
    cid = "12345-test.apps.googleusercontent.com"
    future_exp = str(int(time.time()) + 3600)

    valid = validate_google_claims(
        {
            "aud": cid,
            "iss": "https://accounts.google.com",
            "exp": future_exp,
            "email_verified": "true",
            "email": "Priya@Example.in",
            "name": "Priya Sharma",
            "sub": "google-sub-1",
        },
        cid,
    )
    assert valid["email"] == "priya@example.in"
    assert valid["name"] == "Priya Sharma"

    # Wrong audience
    with pytest.raises(ValueError, match="audience"):
        validate_google_claims(
            {"aud": "other.apps.googleusercontent.com", "iss": "accounts.google.com", "exp": future_exp, "email_verified": True, "email": "a@b.com"},
            cid,
        )

    # Wrong issuer
    with pytest.raises(ValueError, match="issuer"):
        validate_google_claims(
            {"aud": cid, "iss": "https://evil.example.com", "exp": future_exp, "email_verified": True, "email": "a@b.com"},
            cid,
        )

    # Expired token
    with pytest.raises(ValueError, match="expired"):
        validate_google_claims(
            {"aud": cid, "iss": "accounts.google.com", "exp": str(int(time.time()) - 10), "email_verified": True, "email": "a@b.com"},
            cid,
        )

    # Unverified email
    with pytest.raises(ValueError, match="verified"):
        validate_google_claims(
            {"aud": cid, "iss": "accounts.google.com", "exp": future_exp, "email_verified": False, "email": "a@b.com"},
            cid,
        )


def test_google_login_endpoint_creates_org_and_sets_httponly_cookie(auth_ext_env):
    app, _ = auth_ext_env
    fake_claims = {
        "email": "rohan@google-msme.in",
        "name": "Rohan Verma",
        "sub": "g-sub-42",
    }

    with patch("app.main.verify_google_id_token", return_value=fake_claims):
        with TestClient(app) as client:
            attach_csrf_header(client)
            res = client.post(
                "/api/auth/google",
                json={
                    "credential": "fake-id-token-value-1234567890",
                    "organization_name": "Verma Exports",
                },
            )
            assert res.status_code == 200, res.text
            data = res.json()
            assert data["email"] == "rohan@google-msme.in"
            assert data["organization_name"] == "Verma Exports"
            assert data["role"] == "admin"
            set_cookie = res.headers.get("set-cookie", "").lower()
            assert "httponly" in set_cookie
            assert client.get("/api/auth/me").status_code == 200
