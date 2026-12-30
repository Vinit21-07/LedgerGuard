from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import Settings, get_settings
from app.database import Base, get_db
from app.gstin import make_valid_gstin
from app.main import create_app
from app.synthetic_pdfs import generate_synthetic_invoice_pdf, generate_synthetic_po_pdf
from tests.csrf_helper import attach_csrf_header

OTHER_SUPPLIER_GSTIN = make_valid_gstin("29BBBCD5678H1Z")
BUYER_GSTIN = make_valid_gstin("27AAACB5678G1Z")


def _make_pdf(text: str) -> bytes:
    doc = pymupdf.open()
    try:
        page = doc.new_page()
        page.insert_text((40, 60), text)
        return doc.tobytes()
    finally:
        doc.close()


def _other_po_pdf() -> bytes:
    return _make_pdf(
        "PURCHASE ORDER\n"
        "PO Number: PO-OTHER-2026-999\n"
        "Date: 2026-12-01\n"
        "Supplier Name: Beta Hardware Ltd\n"
        f"Supplier GSTIN: {OTHER_SUPPLIER_GSTIN}\n"
        "Buyer Name: Bharat MSME Solutions\n"
        f"Buyer GSTIN: {BUYER_GSTIN}\n"
        "Place of Supply: 27 - Maharashtra\n"
        "GST Rate: 18%\n"
        "Industrial Valve | 2 | 5000.00 | 10000.00\n"
        "Subtotal: 10000.00\n"
        "CGST (9%): 900.00\n"
        "SGST (9%): 900.00\n"
        "IGST (0%): 0.00\n"
        "Grand Total: 11800.00\n"
    )


@pytest.fixture()
def pairing_env(tmp_path: Path):
    db_path = tmp_path / "pairing.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    cfg = Settings(DATABASE_URL=f"sqlite:///{db_path}", UPLOAD_DIR=str(upload_dir), STORAGE_BACKEND="local")
    app = create_app()

    def override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: cfg
    yield app
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.mark.parametrize("upload_other_first", [True, False])
def test_synthetic_invoice_pairs_with_synthetic_po_regardless_of_order(pairing_env, upload_other_first: bool):
    app = pairing_env
    with TestClient(app) as client:
        attach_csrf_header(client)
        assert client.post("/api/auth/demo").status_code == 200

        if upload_other_first:
            po_other = client.post(
                "/api/documents/upload",
                files={"file": ("po_other.pdf", _other_po_pdf(), "application/pdf")},
            ).json()
            po_synth = client.post(
                "/api/documents/upload",
                files={"file": ("po_synth.pdf", generate_synthetic_po_pdf(), "application/pdf")},
            ).json()
        else:
            po_synth = client.post(
                "/api/documents/upload",
                files={"file": ("po_synth.pdf", generate_synthetic_po_pdf(), "application/pdf")},
            ).json()
            po_other = client.post(
                "/api/documents/upload",
                files={"file": ("po_other.pdf", _other_po_pdf(), "application/pdf")},
            ).json()

        inv_synth = client.post(
            "/api/documents/upload",
            files={"file": ("inv_synth.pdf", generate_synthetic_invoice_pdf(), "application/pdf")},
        ).json()

        assert po_other["doc_type"] == "po"
        assert po_synth["doc_type"] == "po"
        assert inv_synth["doc_type"] == "invoice"

        matches_res = client.get("/api/audit/matches")
        assert matches_res.status_code == 200
        matches = matches_res.json()["invoices"]
        inv_match = next(m for m in matches if m["invoice_document_id"] == inv_synth["id"])
        assert inv_match["status"] == "matched"
        assert inv_match["paired_po_document_id"] == po_synth["id"]
        assert inv_match["paired_po_filename"] == "po_synth.pdf"


def test_generic_filename_scan123_is_classified_from_content_and_reviewed(pairing_env):
    app = pairing_env
    with TestClient(app) as client:
        attach_csrf_header(client)
        assert client.post("/api/auth/demo").status_code == 200

        # Upload a synthetic invoice disguised as "scan123.pdf"
        scan = client.post(
            "/api/documents/upload",
            files={"file": ("scan123.pdf", generate_synthetic_invoice_pdf(), "application/pdf")},
        )
        assert scan.status_code == 201
        scan_doc = scan.json()
        assert scan_doc["doc_type"] == "invoice"

        # User can correct document type via PATCH and persist it
        patch_res = client.patch(
            f"/api/documents/{scan_doc['id']}",
            json={"doc_type": "po"},
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["doc_type"] == "po"
        assert client.get(f"/api/documents/{scan_doc['id']}").json()["doc_type"] == "po"


def test_ambiguous_pos_never_guess_and_store_user_choice(pairing_env):
    app = pairing_env
    with TestClient(app) as client:
        attach_csrf_header(client)
        assert client.post("/api/auth/demo").status_code == 200

        # Two POs with the SAME supplier GSTIN (ambiguous match for invoice with no PO ref)
        po1 = client.post(
            "/api/documents/upload",
            files={"file": ("po_a.pdf", generate_synthetic_po_pdf(), "application/pdf")},
        ).json()
        po2 = client.post(
            "/api/documents/upload",
            files={"file": ("po_b.pdf", generate_synthetic_po_pdf(), "application/pdf")},
        ).json()
        inv = client.post(
            "/api/documents/upload",
            files={"file": ("inv.pdf", generate_synthetic_invoice_pdf(), "application/pdf")},
        ).json()

        matches = client.get("/api/audit/matches").json()["invoices"]
        m = next(x for x in matches if x["invoice_document_id"] == inv["id"])
        assert m["status"] == "ambiguous"
        assert m["paired_po_document_id"] is None
        assert {c["id"] for c in m["candidates"]} == {po1["id"], po2["id"]}

        # User explicitly picks po2 -> choice is stored
        chosen = client.patch(
            f"/api/documents/{inv['id']}",
            json={"paired_po_document_id": po2["id"]},
        )
        assert chosen.status_code == 200
        assert chosen.json()["paired_po_document_id"] == po2["id"]

        matches_after = client.get("/api/audit/matches").json()["invoices"]
        m_after = next(x for x in matches_after if x["invoice_document_id"] == inv["id"])
        assert m_after["status"] == "matched"
        assert m_after["match_reason"] == "user_selected"
        assert m_after["paired_po_document_id"] == po2["id"]
