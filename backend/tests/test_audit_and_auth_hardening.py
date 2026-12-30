from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.config as config_mod
import app.database as db_mod
import app.main as main_mod
from app.audit_checks import check_grand_total, check_tax_amounts, check_tax_regime
from app.audit_schemas import ExtractedDocumentData, LineItem
from app.database import Base, get_db
from app.gstin import extract_state_code, make_valid_gstin
from app.models import Organization, User

SUPP_MH = make_valid_gstin("27AABCS1234F1Z")
BUYER_KA = make_valid_gstin("29AAACB5678G1Z")


def _make_doc(**overrides) -> ExtractedDocumentData:
    base = dict(
        doc_type="invoice",
        supplier_name="Apex Pvt Ltd",
        supplier_gstin=SUPP_MH,
        buyer_name="Bharat MSME",
        buyer_gstin=BUYER_KA,
        doc_number="INV-101",
        doc_date="2026-12-15",
        place_of_supply="Maharashtra",
        gst_rate=Decimal("18"),
        line_items=[],
        subtotal=Decimal("100.00"),
        cgst=Decimal("9.00"),
        sgst=Decimal("9.00"),
        igst=Decimal("0.00"),
        grand_total=Decimal("118.00"),
    )
    base.update(overrides)
    return ExtractedDocumentData(**base)


@pytest.fixture()
def isolated_app(tmp_path, monkeypatch):
    db_file = tmp_path / "hardening.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    db_url = f"sqlite:///{db_file.as_posix()}"

    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("CORS_ORIGINS", "https://payparakh.example")

    config_mod.get_settings.cache_clear()

    engine = create_engine(db_url, connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    monkeypatch.setattr(db_mod, "engine", engine)
    monkeypatch.setattr(db_mod, "SessionLocal", SessionLocal)
    monkeypatch.setattr(main_mod, "engine", engine)
    monkeypatch.setattr(main_mod, "SessionLocal", SessionLocal)

    app = main_mod.create_app()

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield app, SessionLocal

    engine.dispose()
    config_mod.get_settings.cache_clear()


def _csrf(client: TestClient) -> dict[str, str]:
    token = client.cookies.get("lg_csrf")
    return {"X-CSRF-Token": token} if token else {}


def test_cors_preflight_allows_patch(isolated_app):
    app, _ = isolated_app
    with TestClient(app) as client:
        res = client.options(
            "/api/documents/some-id",
            headers={
                "Origin": "https://payparakh.example",
                "Access-Control-Request-Method": "PATCH",
                "Access-Control-Request-Headers": "Content-Type,X-CSRF-Token",
            },
        )
        assert res.status_code == 200
        allowed = res.headers.get("access-control-allow-methods", "")
        assert "PATCH" in allowed


def test_demo_org_blocks_delete_all_data(isolated_app):
    app, _ = isolated_app
    with TestClient(app) as client:
        r_demo = client.post("/api/auth/demo")
        assert r_demo.status_code == 200, r_demo.text
        r_del = client.delete("/api/settings/org/data", headers=_csrf(client))
        assert r_del.status_code == 403
        assert "demo" in r_del.json()["detail"].lower()


def test_separate_cgst_sgst_rounding_and_low_grand_total_round_off():
    # Subtotal 101.00 @ 5% = 5.05 total tax -> half is 2.525 each
    # Separate rounding to paise: CGST 2.53, SGST 2.53 -> should pass
    doc_paise = _make_doc(
        place_of_supply="27 - Maharashtra",
        gst_rate=Decimal("5"),
        subtotal=Decimal("101.00"),
        cgst=Decimal("2.53"),
        sgst=Decimal("2.53"),
        igst=Decimal("0.00"),
        grand_total=Decimal("106.06"),
    )
    assert check_tax_amounts(doc_paise) == []

    # Separate rounding to whole rupee: subtotal 105.00 @ 5% = 5.25 -> raw half 2.625 -> 3.00 each
    doc_rupee = _make_doc(
        place_of_supply="27 - Maharashtra",
        gst_rate=Decimal("5"),
        subtotal=Decimal("105.00"),
        cgst=Decimal("3.00"),
        sgst=Decimal("3.00"),
        igst=Decimal("0.00"),
        grand_total=Decimal("111.00"),
    )
    assert check_tax_amounts(doc_rupee) == []

    # Clearly wrong CGST/SGST must still fail high
    doc_bad = doc_rupee.model_copy(update={"cgst": Decimal("10.00"), "sgst": Decimal("10.00")})
    bad_findings = check_tax_amounts(doc_bad)
    assert len(bad_findings) == 2
    assert all(f.severity == "high" for f in bad_findings)

    # Grand total rounded to nearest whole rupee (diff <= 0.50) -> severity="low"
    doc_round_off = _make_doc(
        subtotal=Decimal("100.00"),
        cgst=Decimal("9.20"),
        sgst=Decimal("9.20"),
        grand_total=Decimal("118.00"),
    )
    gt_findings = check_grand_total(doc_round_off)
    assert len(gt_findings) == 1
    assert gt_findings[0].code == "grand_total_round_off"
    assert gt_findings[0].severity == "low"


def test_place_of_supply_accepts_state_names_and_warns_when_unreadable():
    assert extract_state_code("Maharashtra") == "27"
    assert extract_state_code("karnataka") == "29"
    assert extract_state_code("NCT of Delhi") == "07"
    assert extract_state_code("27 - Maharashtra") == "27"
    assert extract_state_code("Unknownland") is None

    # Intra-state by name ("Maharashtra" matches supplier state 27), IGST charged -> high
    doc_intra_err = _make_doc(
        place_of_supply="Maharashtra",
        cgst=Decimal("0.00"),
        sgst=Decimal("0.00"),
        igst=Decimal("18.00"),
    )
    f1 = check_tax_regime(doc_intra_err)
    assert len(f1) == 1
    assert f1[0].code == "tax_regime_mismatch"
    assert f1[0].severity == "high"

    # Inter-state by name ("Karnataka" != 27), CGST+SGST charged -> high
    doc_inter_err = _make_doc(
        place_of_supply="Karnataka",
        cgst=Decimal("9.00"),
        sgst=Decimal("9.00"),
        igst=Decimal("0.00"),
    )
    f2 = check_tax_regime(doc_inter_err)
    assert len(f2) == 1
    assert f2[0].code == "tax_regime_mismatch"
    assert f2[0].severity == "high"

    # Unreadable Place of Supply -> medium warning instead of silent skip
    doc_unreadable = _make_doc(place_of_supply="XYZ Territory")
    f3 = check_tax_regime(doc_unreadable)
    assert len(f3) == 1
    assert f3[0].code == "place_of_supply_unreadable"
    assert f3[0].severity == "medium"


def test_google_signin_does_not_link_existing_password_account_by_email(isolated_app):
    app, _ = isolated_app
    with TestClient(app) as client:
        # Register password account first
        r_reg = client.post(
            "/api/auth/register",
            json={
                "email": "priya@msme.in",
                "password": "StrongPassword123!",
                "full_name": "Priya",
                "organization_name": "Priya Textiles",
            },
        )
        assert r_reg.status_code == 201, r_reg.text

        # Attempt Google sign-in with the same email
        fake_claims = {
            "email": "priya@msme.in",
            "name": "Priya",
            "sub": "google-sub-priya-1",
        }
        with patch("app.main.verify_google_id_token", return_value=fake_claims):
            r_g = client.post(
                "/api/auth/google",
                json={"credential": "fake-google-token-1234567890"},
            )
            assert r_g.status_code == 409
            assert "password" in r_g.json()["detail"].lower()

        # New Google user signs up and can log back in using the same google_sub
        new_claims = {
            "email": "arjun@msme.in",
            "name": "Arjun",
            "sub": "google-sub-arjun-99",
        }
        with patch("app.main.verify_google_id_token", return_value=new_claims):
            r_g1 = client.post(
                "/api/auth/google",
                json={
                    "credential": "fake-google-token-arjun-12345",
                    "organization_name": "Arjun Trading",
                },
            )
            assert r_g1.status_code == 200, r_g1.text
            r_g2 = client.post(
                "/api/auth/google",
                json={"credential": "fake-google-token-arjun-12345"},
            )
            assert r_g2.status_code == 200, r_g2.text


def test_invite_code_guesses_rate_limited_per_client_ip_with_vercel_headers(isolated_app):
    app, _ = isolated_app
    with TestClient(app) as client:
        # 10 guesses from IP 203.0.113.10 with different emails -> 11th returns 429
        for i in range(10):
            res = client.post(
                "/api/auth/register",
                headers={"X-Forwarded-For": "203.0.113.10, 10.0.0.1"},
                json={
                    "email": f"attacker{i}@example.com",
                    "password": "ValidPassword123!",
                    "full_name": f"Attacker {i}",
                    "invite_code": f"PP-BAD-{i:04d}",
                },
            )
            assert res.status_code == 404, f"attempt {i}: {res.status_code} {res.text}"

        blocked = client.post(
            "/api/auth/register",
            headers={"X-Forwarded-For": "203.0.113.10, 10.0.0.1"},
            json={
                "email": "attacker-final@example.com",
                "password": "ValidPassword123!",
                "full_name": "Attacker Final",
                "invite_code": "PP-BAD-9999",
            },
        )
        assert blocked.status_code == 429
        assert "Retry-After" in blocked.headers

        # Different client IP is NOT blocked by 203.0.113.10's quota
        other_ip = client.post(
            "/api/auth/register",
            headers={"X-Real-IP": "198.51.100.77"},
            json={
                "email": "legit@example.com",
                "password": "ValidPassword123!",
                "full_name": "Legit User",
                "invite_code": "PP-BAD-0001",
            },
        )
        assert other_ip.status_code == 404


def test_explicit_google_link_for_signed_in_user(isolated_app):
    app, _ = isolated_app
    with TestClient(app) as client:
        # Unauthenticated link attempt -> 401
        r_unauth = client.post(
            "/api/auth/google/link",
            json={"credential": "fake-google-token-1234567890"},
        )
        assert r_unauth.status_code == 401

        # Demo user cannot link Google -> 403
        r_demo = client.post("/api/auth/demo")
        assert r_demo.status_code == 200
        r_demo_link = client.post(
            "/api/auth/google/link",
            headers=_csrf(client),
            json={"credential": "fake-google-token-1234567890"},
        )
        assert r_demo_link.status_code == 403

        # Register normal password account
        r_reg = client.post(
            "/api/auth/register",
            json={
                "email": "meera@msme.in",
                "password": "StrongPassword123!",
                "full_name": "Meera",
                "organization_name": "Meera Crafts",
            },
        )
        assert r_reg.status_code == 201
        assert r_reg.json()["google_linked"] is False

        # Login via Google BEFORE linking still returns 409 (no auto-link at login)
        meera_claims = {
            "email": "meera@msme.in",
            "name": "Meera",
            "sub": "google-sub-meera-1",
        }
        with patch("app.main.verify_google_id_token", return_value=meera_claims):
            r_login_before = client.post(
                "/api/auth/google",
                json={"credential": "fake-google-token-meera-12345"},
            )
            assert r_login_before.status_code == 409

        # Mismatched Google email -> 403
        wrong_email = {
            "email": "other@msme.in",
            "name": "Other",
            "sub": "google-sub-other-1",
        }
        with patch("app.main.verify_google_id_token", return_value=wrong_email):
            r_mismatch = client.post(
                "/api/auth/google/link",
                headers=_csrf(client),
                json={"credential": "fake-google-token-other-12345"},
            )
            assert r_mismatch.status_code == 403

        # Link with matching Google email while signed in -> 200
        with patch("app.main.verify_google_id_token", return_value=meera_claims):
            r_link = client.post(
                "/api/auth/google/link",
                headers=_csrf(client),
                json={"credential": "fake-google-token-meera-12345"},
            )
            assert r_link.status_code == 200, r_link.text
            assert r_link.json()["google_linked"] is True

        # Subsequent settings check reflects google_linked=True
        r_settings = client.get("/api/settings/org")
        assert r_settings.status_code == 200
        assert r_settings.json()["google_linked"] is True

        # Now Google login succeeds using the linked google_sub
        with patch("app.main.verify_google_id_token", return_value=meera_claims):
            r_login_after = client.post(
                "/api/auth/google",
                json={"credential": "fake-google-token-meera-12345"},
            )
            assert r_login_after.status_code == 200, r_login_after.text
            assert r_login_after.json()["email"] == "meera@msme.in"
            assert r_login_after.json()["google_linked"] is True

