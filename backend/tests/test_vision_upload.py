import re
from pathlib import Path
from unittest.mock import patch

import pymupdf
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import Settings, get_settings
from app.database import Base, get_db
from app.main import create_app
from tests.csrf_helper import attach_csrf_header
from app.vision_extract import VISION_VERIFY_LABEL


def _make_png_bytes() -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20), 0)
    pix.set_rect(pix.irect, (255, 255, 255))
    return pix.tobytes("png")


def _make_jpg_bytes() -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20), 0)
    pix.set_rect(pix.irect, (255, 255, 255))
    return pix.tobytes("jpeg")


def _make_scanned_pdf() -> bytes:
    doc = pymupdf.open()
    try:
        page = doc.new_page(width=200, height=200)
        pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20), 0)
        pix.set_rect(pix.irect, (240, 240, 240))
        page.insert_image(pymupdf.Rect(10, 10, 100, 100), pixmap=pix)
        return doc.tobytes()
    finally:
        doc.close()


@pytest.fixture()
def vision_client(tmp_path: Path):
    db_path = tmp_path / "vision_test.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    test_settings = Settings(
        DATABASE_URL=f"sqlite:///{db_path}",
        UPLOAD_DIR=str(upload_dir),
        DEMO_WORKSPACE_ID="vision-demo-workspace",
        LLM_API_KEY="test-placeholder-key",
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


def test_png_upload_uses_vision_and_requires_confirmation(vision_client):
    client, upload_dir = vision_client
    fake_text = "Invoice Number: INV-PNG-1\nGrand Total: 1500.00"

    with patch(
        "app.main.extract_text_from_image_vision",
        return_value=(fake_text, "vision active (mock)"),
    ):
        res = client.post(
            "/api/documents/upload",
            files={"file": ("receipt.png", _make_png_bytes(), "image/png")},
        )

    assert res.status_code == 201, res.text
    doc = res.json()
    assert doc["status"] == "vision_extracted"
    assert doc["page_count"] == 1
    assert re.fullmatch(r"[0-9a-f]{32}\.png", doc["stored_filename"])
    assert (upload_dir / doc["stored_filename"]).exists()
    assert "INV-PNG-1" in doc["pages"][0]["text_content"]

    ext = client.get(f"/api/documents/{doc['id']}/extract").json()
    assert ext["requires_confirmation"] is True
    assert ext["external_llm_used"] is True
    assert VISION_VERIFY_LABEL in (ext["extraction_status"] or "")
    assert VISION_VERIFY_LABEL in (ext["external_llm_notice"] or "")


def test_jpg_upload_uses_vision_and_stores_random_jpg_filename(vision_client):
    client, upload_dir = vision_client
    fake_text = "Invoice Number: INV-JPG-2\nGrand Total: 2500.00"

    with patch(
        "app.main.extract_text_from_image_vision",
        return_value=(fake_text, "vision active (mock)"),
    ):
        res = client.post(
            "/api/documents/upload",
            files={"file": ("photo.jpg", _make_jpg_bytes(), "image/jpeg")},
        )

    assert res.status_code == 201, res.text
    doc = res.json()
    assert doc["status"] == "vision_extracted"
    assert re.fullmatch(r"[0-9a-f]{32}\.jpg", doc["stored_filename"])
    assert (upload_dir / doc["stored_filename"]).exists()


def test_scanned_pdf_falls_back_to_vision_and_marks_verify(vision_client):
    client, upload_dir = vision_client
    fake_text = "Scanned Invoice #SC-1\nTotal: 4200.00"

    with patch(
        "app.main.extract_text_from_image_vision",
        return_value=(fake_text, "vision active (mock)"),
    ):
        res = client.post(
            "/api/documents/upload",
            files={"file": ("scanned.pdf", _make_scanned_pdf(), "application/pdf")},
        )

    assert res.status_code == 201, res.text
    doc = res.json()
    assert doc["status"] == "vision_extracted"
    assert "SC-1" in doc["pages"][0]["text_content"]

    ext = client.get(f"/api/documents/{doc['id']}/extract").json()
    assert ext["requires_confirmation"] is True
    assert VISION_VERIFY_LABEL in (ext["external_llm_notice"] or "")


def test_image_without_api_key_returns_clear_422(vision_client):
    client, upload_dir = vision_client
    with patch(
        "app.main.extract_text_from_image_vision",
        return_value=(None, "vision disabled (no LLM_API_KEY configured in .env)"),
    ):
        res = client.post(
            "/api/documents/upload",
            files={"file": ("receipt.png", _make_png_bytes(), "image/png")},
        )

    assert res.status_code == 422
    assert "llm_api_key" in res.json()["detail"].lower()
    assert list(upload_dir.iterdir()) == []


def test_spoofed_png_and_oversized_jpg_rejected(vision_client):
    client, upload_dir = vision_client
    bad = client.post(
        "/api/documents/upload",
        files={"file": ("fake.png", b"NOT_A_PNG_FILE", "image/png")},
    )
    assert bad.status_code == 400
    assert list(upload_dir.iterdir()) == []

    oversized = b"\xff\xd8\xff" + (b"0" * (10 * 1024 * 1024 + 1))
    big = client.post(
        "/api/documents/upload",
        files={"file": ("huge.jpg", oversized, "image/jpeg")},
    )
    assert big.status_code == 413
    assert list(upload_dir.iterdir()) == []
