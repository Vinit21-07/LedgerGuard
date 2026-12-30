from decimal import Decimal

from app.audit_checks import (
    build_po_invoice_comparison,
    check_grand_total,
    check_po_variance,
    check_tax_amounts,
)
from app.audit_parser import parse_document_pages
from app.audit_schemas import ExtractedDocumentData, LineItem
from app.gstin import make_valid_gstin

SUPP = make_valid_gstin("27AABCS1234F1Z")
BUYER = make_valid_gstin("27AAACB5678G1Z")


def _base_doc(**overrides) -> ExtractedDocumentData:
    data = dict(
        doc_type="invoice",
        supplier_name="Apex Pvt Ltd",
        supplier_gstin=SUPP,
        buyer_name="Bharat MSME",
        buyer_gstin=BUYER,
        doc_number="INV-1",
        doc_date="2026-12-10",
        place_of_supply="27 - Maharashtra",
        gst_rate=Decimal("18"),
        line_items=[],
        subtotal=Decimal("100.00"),
        cgst=Decimal("0.20"),
        sgst=Decimal("0.20"),
        igst=Decimal("0.00"),
        grand_total=Decimal("100.00"),
    )
    data.update(overrides)
    return ExtractedDocumentData(**data)


def test_round_off_within_50_paise_whole_rupee_is_info():
    # Calculated = 100.40, printed = 100.00 (whole rupee, diff -0.40) -> low round-off
    doc_down = _base_doc(subtotal=Decimal("100.00"), cgst=Decimal("0.20"), sgst=Decimal("0.20"), grand_total=Decimal("100.00"))
    findings = check_grand_total(doc_down)
    assert len(findings) == 1
    assert findings[0].severity == "low"
    assert findings[0].code == "grand_total_round_off"
    assert "round-off" in findings[0].title.lower()

    # Exact boundary: calculated = 100.50, printed = 101.00 (diff +0.50) -> low round-off
    doc_up = _base_doc(subtotal=Decimal("100.00"), cgst=Decimal("0.25"), sgst=Decimal("0.25"), grand_total=Decimal("101.00"))
    f_up = check_grand_total(doc_up)
    assert len(f_up) == 1
    assert f_up[0].severity == "low"
    assert "round-off" in f_up[0].title.lower()


def test_round_off_larger_gap_or_non_whole_rupee_stays_critical():
    # Gap 0.51 > 0.50 -> MUST stay critical
    doc_big = _base_doc(subtotal=Decimal("100.00"), cgst=Decimal("0.51"), sgst=Decimal("0.00"), grand_total=Decimal("100.00"))
    f_big = check_grand_total(doc_big)
    assert len(f_big) == 1
    assert f_big[0].severity == "critical"
    assert f_big[0].code == "grand_total_mismatch"

    # Non-whole-rupee printed total (100.25 vs 100.40, diff -0.15) -> MUST stay critical
    doc_frac = _base_doc(subtotal=Decimal("100.00"), cgst=Decimal("0.20"), sgst=Decimal("0.20"), grand_total=Decimal("100.25"))
    f_frac = check_grand_total(doc_frac)
    assert len(f_frac) == 1
    assert f_frac[0].severity == "critical"
    assert f_frac[0].code == "grand_total_mismatch"


def test_mixed_gst_rates_per_line_item_and_unknown_needs_confirmation():
    # Mixed rates: 1000 @ 5% = 50, 1000 @ 18% = 180 -> total tax 230 -> CGST 115, SGST 115
    items = [
        LineItem(description="Rice", quantity=Decimal("1"), unit_price=Decimal("1000.00"), line_total=Decimal("1000.00"), gst_rate=Decimal("5")),
        LineItem(description="Dock", quantity=Decimal("1"), unit_price=Decimal("1000.00"), line_total=Decimal("1000.00"), gst_rate=Decimal("18")),
    ]
    doc_ok = _base_doc(
        gst_rate=None,
        line_items=items,
        subtotal=Decimal("2000.00"),
        cgst=Decimal("115.00"),
        sgst=Decimal("115.00"),
        igst=Decimal("0.00"),
        grand_total=Decimal("2230.00"),
    )
    assert check_tax_amounts(doc_ok) == []

    # Wrong CGST on mixed-rate invoice -> MUST still be flagged high
    doc_bad = doc_ok.model_copy(update={"cgst": Decimal("180.00"), "sgst": Decimal("180.00")})
    bad_findings = check_tax_amounts(doc_bad)
    assert len(bad_findings) == 2
    assert all(f.severity == "high" and f.code == "tax_mismatch" for f in bad_findings)

    # Unknown rate on a line item with no document gst_rate -> "needs confirmation", never guess
    items_unknown = [
        LineItem(description="Rice", quantity=Decimal("1"), unit_price=Decimal("1000.00"), line_total=Decimal("1000.00"), gst_rate=Decimal("5")),
        LineItem(description="Mystery", quantity=Decimal("1"), unit_price=Decimal("500.00"), line_total=Decimal("500.00"), gst_rate=None),
    ]
    doc_unknown = doc_ok.model_copy(update={"gst_rate": None, "line_items": items_unknown})
    unk_findings = check_tax_amounts(doc_unknown)
    assert len(unk_findings) == 1
    assert "needs confirmation" in unk_findings[0].title.lower() or "needs confirmation" in (unk_findings[0].note or "").lower()


def test_parse_optional_per_line_gst_rate():
    pages = [
        (
            1,
            "TAX INVOICE\n"
            "Rice | 10 | 100.00 | 1000.00 | 5%\n"
            "Dock | 1 | 1000.00 | 1000.00 | 18%\n",
        )
    ]
    parsed = parse_document_pages(pages)
    assert len(parsed.line_items) == 2
    assert parsed.line_items[0].gst_rate == Decimal("5")
    assert parsed.line_items[1].gst_rate == Decimal("18")


def test_repeated_line_items_match_one_to_one():
    po_items = [
        LineItem(description="Widget", quantity=Decimal("2"), unit_price=Decimal("100.00"), line_total=Decimal("200.00")),
        LineItem(description="Widget", quantity=Decimal("5"), unit_price=Decimal("150.00"), line_total=Decimal("750.00")),
    ]
    inv_items_identical = [
        LineItem(description="Widget", quantity=Decimal("2"), unit_price=Decimal("100.00"), line_total=Decimal("200.00")),
        LineItem(description="Widget", quantity=Decimal("5"), unit_price=Decimal("150.00"), line_total=Decimal("750.00")),
    ]
    po = _base_doc(doc_type="po", line_items=po_items, subtotal=Decimal("950.00"))
    inv = _base_doc(doc_type="invoice", line_items=inv_items_identical, subtotal=Decimal("950.00"))

    # Identical repeated lines -> ZERO variance!
    assert check_po_variance(po, inv) == []
    comp = build_po_invoice_comparison(po, inv)
    assert len(comp.rows) == 2
    assert all(r.status == "match" for r in comp.rows)

    # Extra 3rd repeated line on invoice -> flagged as po_unmatched_item
    inv_extra = inv.model_copy(
        update={
            "line_items": [
                *inv_items_identical,
                LineItem(description="Widget", quantity=Decimal("1"), unit_price=Decimal("100.00"), line_total=Decimal("100.00")),
            ]
        }
    )
    extra_findings = check_po_variance(po, inv_extra)
    assert any(f.code == "po_unmatched_item" for f in extra_findings)
    assert len([f for f in extra_findings if f.code == "po_unmatched_item"]) == 1


def test_real_pdf_parser_reads_per_line_gst_rates_from_rendered_pdf():
    import pymupdf

    doc = pymupdf.open()
    try:
        page = doc.new_page()
        page.insert_text(
            (40, 60),
            "TAX INVOICE\n"
            "Invoice Number: INV-MIX-1\n"
            f"Supplier GSTIN: {SUPP}\n"
            f"Buyer GSTIN: {BUYER}\n"
            "Place of Supply: 27 - Maharashtra\n"
            "Rice | 10 | 100.00 | 1000.00 | 5%\n"
            "Dock | 1 | 1000.00 | 1000.00 | 18%\n"
            "Subtotal: 2000.00\n"
            "CGST: 115.00\n"
            "SGST: 115.00\n"
            "IGST: 0.00\n"
            "Grand Total: 2230.00\n",
        )
        pdf_bytes = doc.tobytes()
    finally:
        doc.close()

    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf:
        pages = [(i + 1, p.get_text("text")) for i, p in enumerate(pdf)]
    parsed = parse_document_pages(pages)
    assert len(parsed.line_items) == 2
    assert parsed.line_items[0].gst_rate == Decimal("5")
    assert parsed.line_items[1].gst_rate == Decimal("18")
    assert check_tax_amounts(parsed) == []


def test_corrected_line_gst_rate_is_used_in_audit_endpoint(tmp_path):
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.config import Settings, get_settings
    from app.database import Base, get_db
    from app.main import create_app
    from tests.csrf_helper import attach_csrf_header

    db_path = tmp_path / "line_gst.db"
    up_dir = tmp_path / "uploads"
    up_dir.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    SL = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    cfg = Settings(DATABASE_URL=f"sqlite:///{db_path}", UPLOAD_DIR=str(up_dir), STORAGE_BACKEND="local")
    app = create_app()

    def odb():
        d = SL()
        try:
            yield d
        finally:
            d.close()

    app.dependency_overrides[get_db] = odb
    app.dependency_overrides[get_settings] = lambda: cfg
    try:
        with TestClient(app) as client:
            attach_csrf_header(client)
            assert client.post("/api/auth/demo").status_code == 200

            # Printed tax is 115 + 115 = 230 (5% on 1000 + 18% on 1000)
            payload_base = {
                "doc_type": "invoice",
                "supplier_name": "Apex Pvt Ltd",
                "supplier_gstin": SUPP,
                "buyer_name": "Bharat MSME",
                "buyer_gstin": BUYER,
                "doc_number": "INV-MIX-2",
                "doc_date": "2026-12-10",
                "place_of_supply": "27 - Maharashtra",
                "gst_rate": None,
                "subtotal": "2000.00",
                "cgst": "115.00",
                "sgst": "115.00",
                "igst": "0.00",
                "grand_total": "2230.00",
            }
            # Before correction: both lines at 18% -> tax mismatch (expected 180 each, observed 115)
            inv_wrong = {
                **payload_base,
                "line_items": [
                    {"description": "Rice", "quantity": "1", "unit_price": "1000.00", "line_total": "1000.00", "gst_rate": "18"},
                    {"description": "Dock", "quantity": "1", "unit_price": "1000.00", "line_total": "1000.00", "gst_rate": "18"},
                ],
            }
            po = {**inv_wrong, "doc_type": "po", "doc_number": "PO-MIX-2"}
            r_wrong = client.post("/api/audit/run", json={"po_data": po, "invoice_data": inv_wrong})
            assert r_wrong.status_code == 200
            assert any(f["code"] == "tax_mismatch" for f in r_wrong.json()["findings"])

            # User corrects Rice line rate from 18% -> 5% -> audit clears tax_mismatch
            inv_fixed = {
                **payload_base,
                "line_items": [
                    {"description": "Rice", "quantity": "1", "unit_price": "1000.00", "line_total": "1000.00", "gst_rate": "5"},
                    {"description": "Dock", "quantity": "1", "unit_price": "1000.00", "line_total": "1000.00", "gst_rate": "18"},
                ],
            }
            r_fixed = client.post("/api/audit/run", json={"po_data": po, "invoice_data": inv_fixed})
            assert r_fixed.status_code == 200
            assert not any(f["code"] == "tax_mismatch" for f in r_fixed.json()["findings"])
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
