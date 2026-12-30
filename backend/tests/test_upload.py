import re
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


def _make_text_pdf(pages_text: list[str]) -> bytes:
    """Create a valid in-memory PDF with one page per text entry."""
    doc = pymupdf.open()
    try:
        for text in pages_text:
            page = doc.new_page()
            if text:
                page.insert_text((72, 72), text)
        return doc.tobytes()
    finally:
        doc.close()


def _make_encrypted_pdf(text: str = "Confidential invoice", password: str = "secret123") -> bytes:
    doc = pymupdf.open()
    try:
        page = doc.new_page()
        page.insert_text((72, 72), text)
        return doc.tobytes(
            encryption=pymupdf.PDF_ENCRYPT_AES_256,
            owner_pw="owner123",
            user_pw=password,
        )
    finally:
        doc.close()


def _make_image_only_pdf() -> bytes:
    """Create a valid PDF page containing an image but zero extractable text."""
    doc = pymupdf.open()
    try:
        page = doc.new_page(width=200, height=200)
        # Solid small pixmap embedded as an image (no text layer)
        pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20), 0)
        pix.set_rect(pix.irect, (200, 200, 200))
        page.insert_image(pymupdf.Rect(10, 10, 100, 100), pixmap=pix)
        return doc.tobytes()
    finally:
        doc.close()


@pytest.fixture()
def test_env(tmp_path: Path):
    db_path = tmp_path / "test.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    engine = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    test_settings = Settings(
        DATABASE_URL=f"sqlite:///{db_path}",
        UPLOAD_DIR=str(upload_dir),
        DEMO_WORKSPACE_ID="test-demo-workspace",
        MAX_UPLOAD_BYTES=10 * 1024 * 1024,
        MAX_PDF_PAGES=20,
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
        yield client, upload_dir, test_settings

    app.dependency_overrides.clear()
    engine.dispose()


def test_health_check(test_env):
    client, _upload_dir, settings = test_env
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["workspace_mode"] == "demo"
    assert data["workspace_id"] == settings.DEMO_WORKSPACE_ID
    assert data["limits"]["max_upload_bytes"] == 10 * 1024 * 1024
    assert data["limits"]["max_pdf_pages"] == 20


def test_upload_valid_multipage_pdf(test_env):
    client, upload_dir, settings = test_env
    pdf_bytes = _make_text_pdf(
        [
            "Invoice #LG-001\nSupplier: Acme MSME Pvt Ltd\nAmount: INR 12,500.00",
            "Page 2 Terms\nPayment due within 45 days as per MSMED Act.",
        ]
    )

    res = client.post(
        "/api/documents/upload",
        files={"file": ("my-invoice.pdf", pdf_bytes, "application/pdf")},
    )
    assert res.status_code == 201, res.text
    data = res.json()

    assert data["workspace_id"].startswith("demo-")
    assert data["is_demo_workspace"] is True
    assert data["original_filename"] == "my-invoice.pdf"
    assert data["page_count"] == 2
    assert data["status"] == "extracted"

    # Stored filename must be a random 32-char hex UUID + .pdf, not the original name
    assert data["stored_filename"] != "my-invoice.pdf"
    assert re.fullmatch(r"[0-9a-f]{32}\.pdf", data["stored_filename"])
    assert (upload_dir / data["stored_filename"]).exists()

    # Extracted text page by page
    assert len(data["pages"]) == 2
    assert data["pages"][0]["page_number"] == 1
    assert "Invoice #LG-001" in data["pages"][0]["text_content"]
    assert data["pages"][1]["page_number"] == 2
    assert "MSMED Act" in data["pages"][1]["text_content"]

    # Listing and detail retrieval work
    list_res = client.get("/api/documents")
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1
    assert list_res.json()[0]["id"] == data["id"]

    detail_res = client.get(f"/api/documents/{data['id']}")
    assert detail_res.status_code == 200
    assert len(detail_res.json()["pages"]) == 2


def test_reject_non_pdf_text_file(test_env):
    client, upload_dir, _ = test_env
    res = client.post(
        "/api/documents/upload",
        files={"file": ("notes.txt", b"Hello, this is not a PDF.", "text/plain")},
    )
    assert res.status_code == 400
    assert "invalid file type" in res.json()["detail"].lower()
    assert list(upload_dir.iterdir()) == []


def test_reject_spoofed_pdf_extension(test_env):
    client, upload_dir, _ = test_env
    fake_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
    res = client.post(
        "/api/documents/upload",
        files={"file": ("invoice.pdf", fake_png, "application/pdf")},
    )
    assert res.status_code == 400
    assert "pdf" in res.json()["detail"].lower()
    assert list(upload_dir.iterdir()) == []


def test_reject_empty_file(test_env):
    client, upload_dir, _ = test_env
    res = client.post(
        "/api/documents/upload",
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert res.status_code == 400
    assert "empty" in res.json()["detail"].lower()
    assert list(upload_dir.iterdir()) == []


def test_reject_corrupted_pdf_with_valid_signature(test_env):
    client, upload_dir, _ = test_env
    res = client.post(
        "/api/documents/upload",
        files={"file": ("corrupt.pdf", b"%PDF-1.4\nnot real pdf content", "application/pdf")},
    )
    assert res.status_code == 400
    assert "corrupted" in res.json()["detail"].lower() or "invalid" in res.json()["detail"].lower()
    assert list(upload_dir.iterdir()) == []


def test_reject_oversized_file(test_env):
    client, upload_dir, _ = test_env
    oversized = b"%PDF-1.4\n" + (b"0" * (10 * 1024 * 1024 + 1))
    res = client.post(
        "/api/documents/upload",
        files={"file": ("huge.pdf", oversized, "application/pdf")},
    )
    assert res.status_code == 413
    assert "10 mb" in res.json()["detail"].lower()
    assert list(upload_dir.iterdir()) == []


def test_reject_encrypted_pdf(test_env):
    client, upload_dir, _ = test_env
    encrypted_bytes = _make_encrypted_pdf()
    res = client.post(
        "/api/documents/upload",
        files={"file": ("locked.pdf", encrypted_bytes, "application/pdf")},
    )
    assert res.status_code == 400
    detail = res.json()["detail"].lower()
    assert "encrypted" in detail or "password" in detail
    assert list(upload_dir.iterdir()) == []


def test_reject_pdf_exceeding_20_pages(test_env):
    client, upload_dir, _ = test_env
    pdf_bytes = _make_text_pdf([f"Page {i}" for i in range(1, 22)])  # 21 pages
    res = client.post(
        "/api/documents/upload",
        files={"file": ("long.pdf", pdf_bytes, "application/pdf")},
    )
    assert res.status_code == 400
    assert "21 pages" in res.json()["detail"].lower()
    assert "20" in res.json()["detail"]
    assert list(upload_dir.iterdir()) == []


def test_reject_blank_textless_pdf(test_env):
    client, upload_dir, _ = test_env
    blank_bytes = _make_text_pdf([""])
    res = client.post(
        "/api/documents/upload",
        files={"file": ("blank.pdf", blank_bytes, "application/pdf")},
    )
    assert res.status_code == 422
    detail = res.json()["detail"].lower()
    assert "scanned" in detail or "no extractable text" in detail
    assert list(upload_dir.iterdir()) == []


def test_reject_scanned_image_only_pdf(test_env):
    client, upload_dir, _ = test_env
    scanned_bytes = _make_image_only_pdf()
    res = client.post(
        "/api/documents/upload",
        files={"file": ("scanned.pdf", scanned_bytes, "application/pdf")},
    )
    assert res.status_code == 422
    detail = res.json()["detail"].lower()
    assert "scanned" in detail or "no extractable text" in detail
    assert list(upload_dir.iterdir()) == []


def test_sanitize_path_traversal_filename(test_env):
    client, upload_dir, _ = test_env
    pdf_bytes = _make_text_pdf(["Safe content"])
    res = client.post(
        "/api/documents/upload",
        files={"file": ("../../etc/evil.pdf", pdf_bytes, "application/pdf")},
    )
    assert res.status_code == 201
    data = res.json()
    assert data["original_filename"] == "evil.pdf"
    assert ".." not in data["stored_filename"]
    assert (upload_dir / data["stored_filename"]).exists()


def _make_docx_bytes(paragraphs: list[str], rows: list[list[str]]) -> bytes:
    import io
    import zipfile

    p_xml = "".join(
        f'<w:p><w:r><w:t>{text}</w:t></w:r></w:p>' for text in paragraphs
    )
    tr_xml = ""
    for row in rows:
        tc_xml = "".join(
            f'<w:tc><w:p><w:r><w:t>{cell}</w:t></w:r></w:p></w:tc>' for cell in row
        )
        tr_xml += f"<w:tr>{tc_xml}</w:tr>"
    tbl_xml = f"<w:tbl>{tr_xml}</w:tbl>" if tr_xml else ""
    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{p_xml}{tbl_xml}</w:body></w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", document_xml)
    return buf.getvalue()


def test_upload_valid_docx_extracts_text_and_tables(test_env):
    client, upload_dir, _ = test_env
    docx_bytes = _make_docx_bytes(
        paragraphs=["Invoice INV-DOCX-01", "Supplier: Apex Pvt Ltd"],
        rows=[
            ["Item", "Qty", "Price"],
            ["Laptop stand", "10", "1200.00"],
        ],
    )
    res = client.post(
        "/api/documents/upload",
        files={
            "file": (
                "invoice.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["original_filename"] == "invoice.docx"
    assert data["stored_filename"].endswith(".docx")
    text = data["pages"][0]["text_content"]
    assert "Invoice INV-DOCX-01" in text
    assert "Supplier: Apex Pvt Ltd" in text
    assert "Laptop stand | 10 | 1200.00" in text
    assert (upload_dir / data["stored_filename"]).exists()


def test_reject_old_doc_with_clear_message(test_env):
    client, upload_dir, _ = test_env
    ole2_bytes = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64
    res = client.post(
        "/api/documents/upload",
        files={"file": ("legacy.doc", ole2_bytes, "application/msword")},
    )
    assert res.status_code == 400
    assert ".doc" in res.json()["detail"].lower()
    assert ".docx" in res.json()["detail"].lower()
    assert list(upload_dir.iterdir()) == []


def test_reject_spoofed_docx_and_zip_without_docx_content(test_env):
    import io
    import zipfile

    client, upload_dir, _ = test_env
    # Plain text renamed to .docx
    res1 = client.post(
        "/api/documents/upload",
        files={"file": ("fake.docx", b"not a real docx", "application/octet-stream")},
    )
    assert res1.status_code == 400

    # Generic ZIP without word/document.xml renamed to .docx
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("hello.txt", "just a zip")
    res2 = client.post(
        "/api/documents/upload",
        files={"file": ("zip.docx", buf.getvalue(), "application/octet-stream")},
    )
    assert res2.status_code == 400
    assert list(upload_dir.iterdir()) == []


def test_webp_upload_uses_magic_bytes_and_rejects_spoofed(test_env):
    from unittest.mock import patch

    client, upload_dir, _ = test_env
    # Spoofed WEBP (plain text with .webp extension)
    bad = client.post(
        "/api/documents/upload",
        files={"file": ("fake.webp", b"not a webp image", "image/webp")},
    )
    assert bad.status_code == 400

    # Real WEBP header (RIFF....WEBP)
    webp_bytes = b"RIFF\x24\x00\x00\x00WEBP" + b"\x00" * 32
    with patch(
        "app.main.extract_text_from_image_vision",
        return_value=("Invoice #WEBP-1\nTotal: 1500.00", "vision active (mock)"),
    ):
        ok = client.post(
            "/api/documents/upload",
            files={"file": ("receipt.webp", webp_bytes, "image/webp")},
        )
    assert ok.status_code == 201, ok.text
    assert ok.json()["stored_filename"].endswith(".webp")
    assert ok.json()["status"] == "vision_extracted"
    assert (upload_dir / ok.json()["stored_filename"]).exists()
