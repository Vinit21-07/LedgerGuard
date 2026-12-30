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
from tests.csrf_helper import attach_csrf_header

GSTIN_A = make_valid_gstin("27AABCA1234F1Z")
GSTIN_B = make_valid_gstin("29AABCB5678G1Z")
BUYER_GSTIN = make_valid_gstin("27BBBCB9999K1Z")


def _make_invoice_pdf(
    doc_number: str,
    doc_date: str,
    supplier_name: str,
    supplier_gstin: str,
    item_desc: str,
    qty: str,
    unit_price: str,
    line_total: str,
    subtotal: str,
    cgst: str,
    sgst: str,
    grand_total: str,
) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    text = (
        f"Invoice Number: {doc_number}\n"
        f"Invoice Date: {doc_date}\n"
        f"Supplier Name: {supplier_name}\n"
        f"Supplier GSTIN: {supplier_gstin}\n"
        f"Buyer Name: Bharat MSME Solutions\n"
        f"Buyer GSTIN: {BUYER_GSTIN}\n"
        f"Place of Supply: 27 - Maharashtra\n"
        f"GST Rate: 18%\n"
        f"{item_desc} | {qty} | {unit_price} | {line_total}\n"
        f"Subtotal: {subtotal}\n"
        f"CGST (9%): {cgst}\n"
        f"SGST (9%): {sgst}\n"
        f"IGST (0%): 0.00\n"
        f"Grand Total: {grand_total}\n"
    )
    page.insert_text((40, 60), text)
    out = doc.tobytes()
    doc.close()
    return out


@pytest.fixture()
def vendors_env(tmp_path: Path):
    db_path = tmp_path / "vendors.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    cfg = Settings(DATABASE_URL=f"sqlite:///{db_path}", UPLOAD_DIR=str(upload_dir))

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


def test_vendors_grouping_price_alert_and_org_isolation(vendors_env):
    app = vendors_env

    # Org A uploads two invoices from the same supplier GSTIN with a unit price increase
    with TestClient(app) as client_a:
        attach_csrf_header(client_a)
        reg_a = client_a.post(
            "/api/auth/register",
            json={
                "email": "a@org-a.in",
                "password": "StrongPassword!1",
                "full_name": "Alice",
                "organization_name": "Org A",
            },
        )
        assert reg_a.status_code == 201

        inv1 = _make_invoice_pdf(
            "INV-101", "2026-11-01", "Apex Supplies", GSTIN_A,
            "USB-C dock", "5", "3000.00", "15000.00", "15000.00", "1350.00", "1350.00", "17700.00"
        )
        inv2 = _make_invoice_pdf(
            "INV-102", "2026-12-01", "Apex Supplies", GSTIN_A,
            "USB-C dock", "5", "3500.00", "17500.00", "17500.00", "1575.00", "1575.00", "20650.00"
        )
        assert client_a.post(
            "/api/documents/upload",
            files={"file": ("inv_101.pdf", inv1, "application/pdf")},
        ).status_code == 201
        assert client_a.post(
            "/api/documents/upload",
            files={"file": ("inv_102.pdf", inv2, "application/pdf")},
        ).status_code == 201

        res_a = client_a.get("/api/vendors")
        assert res_a.status_code == 200
        vendors_a = res_a.json()
        assert len(vendors_a) == 1
        v = vendors_a[0]
        assert v["supplier_gstin"] == GSTIN_A
        assert v["invoice_count"] == 2
        assert v["total_billed"] == "38350.00"
        assert v["price_alert_count"] == 1
        alert = v["price_alerts"][0]
        assert alert["description"] == "USB-C dock"
        assert alert["previous_unit_price"] == "3000.00"
        assert alert["current_unit_price"] == "3500.00"
        assert alert["difference"] == "+500.00"

    # Org B registers and uploads its own vendor -> cannot see Org A's vendor
    with TestClient(app) as client_b:
        attach_csrf_header(client_b)
        reg_b = client_b.post(
            "/api/auth/register",
            json={
                "email": "b@org-b.in",
                "password": "StrongPassword!1",
                "full_name": "Bob",
                "organization_name": "Org B",
            },
        )
        assert reg_b.status_code == 201

        inv_b = _make_invoice_pdf(
            "INV-B1", "2026-12-05", "Beta Traders", GSTIN_B,
            "Keyboard", "2", "1000.00", "2000.00", "2000.00", "180.00", "180.00", "2360.00"
        )
        assert client_b.post(
            "/api/documents/upload",
            files={"file": ("inv_b1.pdf", inv_b, "application/pdf")},
        ).status_code == 201

        vendors_b = client_b.get("/api/vendors").json()
        assert len(vendors_b) == 1
        assert vendors_b[0]["supplier_gstin"] == GSTIN_B
