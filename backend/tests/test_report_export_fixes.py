from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import Settings, get_settings
from app.contract_synthetic import generate_synthetic_vendor_agreement_pdf
from app.database import Base, get_db
from app.main import create_app
from app.synthetic_pdfs import generate_synthetic_invoice_pdf, generate_synthetic_po_pdf
from tests.csrf_helper import attach_csrf_header


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        return "\n".join(page.get_text("text") for page in doc)


@pytest.fixture()
def report_env(tmp_path: Path):
    db_path = tmp_path / "report.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    cfg = Settings(DATABASE_URL=f"sqlite:///{db_path}", UPLOAD_DIR=str(upload_dir), STORAGE_BACKEND="local")
    app = create_app()

    def odb():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = odb
    app.dependency_overrides[get_settings] = lambda: cfg
    yield app
    app.dependency_overrides.clear()
    engine.dispose()


def test_server_built_report_groups_by_doc_separates_passed_includes_quotes_decisions_and_unicode(report_env):
    app = report_env
    with TestClient(app) as client:
        attach_csrf_header(client)
        assert client.post("/api/auth/demo").status_code == 200

        po = client.post(
            "/api/documents/upload",
            files={"file": ("SYNTHETIC_PO.pdf", generate_synthetic_po_pdf(), "application/pdf")},
        ).json()
        inv = client.post(
            "/api/documents/upload",
            files={"file": ("SYNTHETIC_INV.pdf", generate_synthetic_invoice_pdf(), "application/pdf")},
        ).json()
        con = client.post(
            "/api/documents/upload",
            files={"file": ("SYNTHETIC_AGREEMENT.pdf", generate_synthetic_vendor_agreement_pdf(), "application/pdf")},
        ).json()

        # Run contract review and save an explicit "dismissed" decision on the first finding
        cr = client.post(f"/api/contracts/{con['id']}/review?run_ai=false").json()
        assert len(cr["findings"]) >= 1
        first_cf = cr["findings"][0]
        dec_res = client.post(
            f"/api/contracts/{con['id']}/decision",
            json={
                "decision": "dismissed",
                "clause_type": first_cf["clause_type"],
                "title": first_cf["title"],
                "page": first_cf["page"],
            },
        )
        assert dec_res.status_code == 200

        # Request server-built report, passing a SPOOFED browser finding that MUST be ignored
        exp = client.post(
            "/api/reports/export-pdf",
            json={
                "report_title": "PayParakh — Consolidated Report (₹)",
                "use_server_data": True,
                "document_ids": [po["id"], inv["id"], con["id"]],
                "findings": [
                    {
                        "title": "FAKE_BROWSER_INJECTED_FINDING",
                        "category": "Spoofed",
                        "severity": "critical",
                    }
                ],
            },
        )
        assert exp.status_code == 200, exp.text
        text = _extract_pdf_text(exp.content)

        # 1. Server ignored spoofed browser finding
        assert "FAKE_BROWSER_INJECTED_FINDING" not in text

        # 2. Grouped by document
        assert "Document: SYNTHETIC_INV.pdf" in text
        assert "Document: SYNTHETIC_AGREEMENT.pdf" in text

        # 3. Expected, Observed, Difference in their own fields (not null / packed into Source text)
        assert "Expected: 36580.00" in text or "Expected: ₹36,580.00" in text
        assert "Observed: 36850.00" in text or "Observed: ₹36,850.00" in text
        assert "Difference: +270.00" in text or "Difference: +₹270.00" in text

        # 4. Contract finding shows verbatim quote as Source text AND explanation separately
        assert "Explanation:" in text
        assert first_cf["exact_quote"][:40] in text.replace("\n", " ")

        # 5. Saved user decision included
        assert "DISMISSED" in text

        # 6. Passed checks listed separately and excluded from "Total Findings"
        assert "Passed Checks" in text
        assert "Total Findings:" in text
        # Verify rupee symbol & em-dash rendered properly (not "?")
        assert "₹" in text
        assert "—" in text
