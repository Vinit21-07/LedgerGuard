from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.audit_checks import (
    GSTIN_CHECK_NOTE,
    build_po_invoice_comparison,
    check_duplicate_invoice,
    check_grand_total,
    check_gstins,
    check_line_totals,
    check_missing_fields,
    check_po_grand_total,
    check_po_variance,
    check_subtotal,
    check_tax_amounts,
    check_tax_regime,
    run_invoice_po_audit,
)
from app.audit_parser import parse_document_pages
from app.audit_schemas import ExtractedDocumentData, FieldProvenance, LineItem
from app.config import Settings, get_settings
from app.database import Base, get_db
from app.gstin import make_valid_gstin, validate_gstin
from app.main import create_app
from tests.csrf_helper import attach_csrf_header
from app.synthetic_pdfs import (
    SYNTH_BUYER_GSTIN,
    SYNTH_SUPPLIER_GSTIN,
    generate_synthetic_invoice_pdf,
    generate_synthetic_po_pdf,
)


def _valid_po() -> ExtractedDocumentData:
    return ExtractedDocumentData(
        doc_type="po",
        supplier_name="Apex Peripherals Pvt Ltd",
        supplier_gstin=SYNTH_SUPPLIER_GSTIN,
        buyer_name="Bharat MSME Solutions",
        buyer_gstin=SYNTH_BUYER_GSTIN,
        doc_number="PO-001",
        doc_date="2026-12-01",
        place_of_supply="27 - Maharashtra",
        gst_rate=Decimal("18"),
        line_items=[
            LineItem(
                description="Laptop stand",
                quantity=Decimal("10"),
                unit_price=Decimal("1200.00"),
                line_total=Decimal("12000.00"),
                page=1,
                source_text="Laptop stand | 10 | 1200.00 | 12000.00",
            ),
            LineItem(
                description="USB-C dock",
                quantity=Decimal("5"),
                unit_price=Decimal("3500.00"),
                line_total=Decimal("17500.00"),
                page=1,
                source_text="USB-C dock | 5 | 3500.00 | 17500.00",
            ),
        ],
        subtotal=Decimal("29500.00"),
        cgst=Decimal("2655.00"),
        sgst=Decimal("2655.00"),
        igst=Decimal("0.00"),
        grand_total=Decimal("34810.00"),
    )


def _clean_invoice() -> ExtractedDocumentData:
    return ExtractedDocumentData(
        doc_type="invoice",
        supplier_name="Apex Peripherals Pvt Ltd",
        supplier_gstin=SYNTH_SUPPLIER_GSTIN,
        buyer_name="Bharat MSME Solutions",
        buyer_gstin=SYNTH_BUYER_GSTIN,
        doc_number="INV-001",
        doc_date="2026-12-10",
        place_of_supply="27 - Maharashtra",
        gst_rate=Decimal("18"),
        line_items=[
            LineItem(
                description="Laptop stand",
                quantity=Decimal("10"),
                unit_price=Decimal("1200.00"),
                line_total=Decimal("12000.00"),
                page=1,
                source_text="Laptop stand | 10 | 1200.00 | 12000.00",
            ),
            LineItem(
                description="USB-C dock",
                quantity=Decimal("5"),
                unit_price=Decimal("3500.00"),
                line_total=Decimal("17500.00"),
                page=1,
                source_text="USB-C dock | 5 | 3500.00 | 17500.00",
            ),
        ],
        subtotal=Decimal("29500.00"),
        cgst=Decimal("2655.00"),
        sgst=Decimal("2655.00"),
        igst=Decimal("0.00"),
        grand_total=Decimal("34810.00"),
        provenance={
            "supplier_gstin": FieldProvenance(page=1, source_text=f"Supplier GSTIN: {SYNTH_SUPPLIER_GSTIN}"),
            "buyer_gstin": FieldProvenance(page=1, source_text=f"Buyer GSTIN: {SYNTH_BUYER_GSTIN}"),
            "doc_number": FieldProvenance(page=1, source_text="Invoice Number: INV-001"),
            "subtotal": FieldProvenance(page=1, source_text="Subtotal: 29500.00"),
            "cgst": FieldProvenance(page=1, source_text="CGST (9%): 2655.00"),
            "sgst": FieldProvenance(page=1, source_text="SGST (9%): 2655.00"),
            "igst": FieldProvenance(page=1, source_text="IGST (0%): 0.00"),
            "grand_total": FieldProvenance(page=1, source_text="Grand Total: 34810.00"),
        },
    )


def test_gstin_checksum_valid_and_invalid():
    ok_s, err_s = validate_gstin(SYNTH_SUPPLIER_GSTIN)
    ok_b, err_b = validate_gstin(SYNTH_BUYER_GSTIN)
    assert ok_s and err_s is None
    assert ok_b and err_b is None
    assert SYNTH_SUPPLIER_GSTIN.startswith("27")
    assert SYNTH_BUYER_GSTIN.startswith("27")

    # Wrong checksum digit
    bad_char = "0" if SYNTH_SUPPLIER_GSTIN[-1] != "0" else "1"
    bad_gstin = SYNTH_SUPPLIER_GSTIN[:-1] + bad_char
    ok, reason = validate_gstin(bad_gstin)
    assert not ok
    assert "checksum" in (reason or "").lower()

    # Invalid length
    ok, reason = validate_gstin("27AABCS123")
    assert not ok
    assert "15 characters" in (reason or "").lower()

    # Invalid regex format
    ok, reason = validate_gstin("271111111111111")
    assert not ok
    assert "format" in (reason or "").lower()


def test_check_gstins_includes_disclaimer_note():
    inv = _clean_invoice()
    findings = check_gstins(inv)
    assert len(findings) == 2
    assert all(f.code == "gstin_valid" and f.severity == "info" for f in findings)
    assert all(f.note == GSTIN_CHECK_NOTE for f in findings)

    inv_bad = inv.model_copy(update={"supplier_gstin": "27AABCS1234F1Z0"})
    bad_findings = check_gstins(inv_bad)
    invalid = [f for f in bad_findings if f.code == "gstin_invalid"]
    assert len(invalid) == 1
    assert invalid[0].severity == "high"
    assert invalid[0].note == GSTIN_CHECK_NOTE


def test_check_missing_fields():
    empty_inv = ExtractedDocumentData(doc_type="invoice")
    findings = check_missing_fields(empty_inv)
    codes = [f.code for f in findings]
    assert codes.count("missing_field") >= 9
    assert any("line items" in f.title.lower() for f in findings)

    assert check_missing_fields(_clean_invoice()) == []


def test_check_line_totals():
    inv = _clean_invoice()
    assert check_line_totals(inv) == []

    bad_item = inv.line_items[0].model_copy(update={"line_total": Decimal("12500.00")})
    inv_bad = inv.model_copy(update={"line_items": [bad_item, inv.line_items[1]]})
    findings = check_line_totals(inv_bad)
    assert len(findings) == 1
    assert findings[0].code == "line_total_mismatch"
    assert findings[0].expected_value == "12000.00"
    assert findings[0].observed_value == "12500.00"
    assert findings[0].difference == "+500.00"
    assert findings[0].page == 1


def test_check_subtotal():
    inv = _clean_invoice()
    assert check_subtotal(inv) == []

    inv_bad = inv.model_copy(update={"subtotal": Decimal("29000.00")})
    findings = check_subtotal(inv_bad)
    assert len(findings) == 1
    assert findings[0].code == "subtotal_mismatch"
    assert findings[0].expected_value == "29500.00"
    assert findings[0].observed_value == "29000.00"
    assert findings[0].difference == "-500.00"


def test_check_tax_regime_intra_and_inter_state():
    inv = _clean_invoice()
    assert check_tax_regime(inv) == []

    # Intra-state with IGST charged -> mismatch
    inv_intra_igst = inv.model_copy(update={"igst": Decimal("5310.00")})
    findings = check_tax_regime(inv_intra_igst)
    assert len(findings) == 1
    assert findings[0].code == "tax_regime_mismatch"
    assert "intra-state" in findings[0].title.lower()

    # Inter-state (state 27 -> 29) with CGST/SGST -> mismatch
    inv_inter_cgst = inv.model_copy(update={"place_of_supply": "29 - Karnataka"})
    findings = check_tax_regime(inv_inter_cgst)
    assert len(findings) == 1
    assert findings[0].code == "tax_regime_mismatch"
    assert "inter-state" in findings[0].title.lower()

    # Inter-state with IGST only -> valid
    inv_inter_ok = inv.model_copy(
        update={
            "place_of_supply": "29 - Karnataka",
            "cgst": Decimal("0.00"),
            "sgst": Decimal("0.00"),
            "igst": Decimal("5310.00"),
        }
    )
    assert check_tax_regime(inv_inter_ok) == []


def test_check_tax_amounts():
    inv = _clean_invoice()
    assert check_tax_amounts(inv) == []

    # Intra-state CGST wrong
    inv_bad_tax = inv.model_copy(update={"cgst": Decimal("2700.00")})
    findings = check_tax_amounts(inv_bad_tax)
    assert len(findings) == 1
    assert findings[0].code == "tax_mismatch"
    assert findings[0].expected_value == "2655.00"
    assert findings[0].observed_value == "2700.00"
    assert findings[0].difference == "+45.00"

    # Inter-state IGST wrong
    inv_inter_bad = inv.model_copy(
        update={
            "place_of_supply": "29 - Karnataka",
            "cgst": Decimal("0.00"),
            "sgst": Decimal("0.00"),
            "igst": Decimal("5000.00"),
        }
    )
    findings = check_tax_amounts(inv_inter_bad)
    assert len(findings) == 1
    assert findings[0].code == "tax_mismatch"
    assert findings[0].expected_value == "5310.00"
    assert findings[0].observed_value == "5000.00"
    assert findings[0].difference == "-310.00"


def test_check_grand_total():
    inv = _clean_invoice()
    assert check_grand_total(inv) == []

    # Demo total error: 36850 vs 36580 (+270.00)
    inv_bad = inv.model_copy(
        update={
            "subtotal": Decimal("31000.00"),
            "cgst": Decimal("2790.00"),
            "sgst": Decimal("2790.00"),
            "grand_total": Decimal("36850.00"),
        }
    )
    findings = check_grand_total(inv_bad)
    assert len(findings) == 1
    assert findings[0].code == "grand_total_mismatch"
    assert findings[0].severity == "critical"
    assert findings[0].expected_value == "36580.00"
    assert findings[0].observed_value == "36850.00"
    assert findings[0].difference == "+270.00"


def test_check_duplicate_invoice():
    inv = _clean_invoice()
    assert check_duplicate_invoice(inv, []) == []
    assert (
        check_duplicate_invoice(
            inv, [{"id": "other-1", "doc_number": "INV-999", "supplier_gstin": SYNTH_SUPPLIER_GSTIN}]
        )
        == []
    )
    dup = check_duplicate_invoice(
        inv,
        [{"id": "prev-1", "doc_number": "inv-001", "supplier_gstin": SYNTH_SUPPLIER_GSTIN.lower()}],
    )
    assert len(dup) == 1
    assert dup[0].code == "duplicate_invoice"
    assert dup[0].severity == "critical"


def test_check_po_variance_price_qty_and_unmatched():
    po = _valid_po()
    inv = _clean_invoice()
    assert check_po_variance(po, inv) == []

    # Price increase (+300), qty variance (+2), unmatched item
    items = [
        inv.line_items[0].model_copy(update={"quantity": Decimal("12")}),
        inv.line_items[1].model_copy(update={"unit_price": Decimal("3800.00")}),
        LineItem(
            description="Wireless mouse",
            quantity=Decimal("1"),
            unit_price=Decimal("500.00"),
            line_total=Decimal("500.00"),
            page=1,
            source_text="Wireless mouse | 1 | 500.00 | 500.00",
        ),
    ]
    inv_var = inv.model_copy(update={"line_items": items})
    findings = check_po_variance(po, inv_var)
    codes = {f.code for f in findings}
    assert "po_quantity_variance" in codes
    assert "po_price_variance" in codes
    assert "po_unmatched_item" in codes

    price_f = next(f for f in findings if f.code == "po_price_variance")
    assert price_f.expected_value == "3500.00"
    assert price_f.observed_value == "3800.00"
    assert price_f.difference == "+300.00 per unit"

    qty_f = next(f for f in findings if f.code == "po_quantity_variance")
    assert qty_f.expected_value == "10"
    assert qty_f.observed_value == "12"
    assert qty_f.difference == "+2 units"


def test_check_po_grand_total_higher_lower_equal_missing():
    po = _valid_po()  # grand_total = 34810.00
    inv = _clean_invoice()  # grand_total = 34810.00

    # Equal -> no finding
    assert check_po_grand_total(po, inv) == []

    # Higher -> high severity with PO total, invoice total, diff, %, and evidence
    inv_higher = inv.model_copy(update={"grand_total": Decimal("36850.00")})
    higher_findings = check_po_grand_total(po, inv_higher)
    assert len(higher_findings) == 1
    hf = higher_findings[0]
    assert hf.code == "po_total_mismatch"
    assert hf.title == "Invoice total differs from matched PO"
    assert hf.severity == "high"
    assert hf.expected_value == "34810.00"
    assert hf.observed_value == "36850.00"
    assert hf.difference == "+2040.00 (+5.86%)"
    assert hf.page == 1
    assert hf.source_text == "Grand Total: 34810.00"

    # Lower -> medium severity with PO total, invoice total, diff, %, and evidence
    inv_lower = inv.model_copy(update={"grand_total": Decimal("33810.00")})
    lower_findings = check_po_grand_total(po, inv_lower)
    assert len(lower_findings) == 1
    lf = lower_findings[0]
    assert lf.code == "po_total_mismatch"
    assert lf.title == "Invoice total differs from matched PO"
    assert lf.severity == "medium"
    assert lf.expected_value == "34810.00"
    assert lf.observed_value == "33810.00"
    assert lf.difference == "-1000.00 (-2.87%)"
    assert lf.page == 1
    assert lf.source_text == "Grand Total: 34810.00"

    # Missing PO total or invoice total -> skipped
    assert check_po_grand_total(po.model_copy(update={"grand_total": None}), inv_higher) == []
    assert check_po_grand_total(po, inv.model_copy(update={"grand_total": None})) == []
    assert (
        check_po_grand_total(
            po.model_copy(update={"grand_total": None}),
            inv.model_copy(update={"grand_total": None}),
        )
        == []
    )

    # Wired into run_invoice_po_audit
    audit_res = run_invoice_po_audit(po, inv_higher)
    assert any(f.code == "po_total_mismatch" for f in audit_res.findings)
    assert audit_res.comparison is not None
    assert audit_res.comparison.totals.grand_total_diff == "+2040.00"
    assert audit_res.comparison.totals.grand_total_pct == "+5.86%"
    assert audit_res.comparison.totals.difference_direction == "higher"


def test_build_po_invoice_comparison_rows_and_totals():
    po = _valid_po()  # Laptop stand (10 x 1200 = 12000), USB-C dock (5 x 3500 = 17500), grand_total 34810.00
    inv = _clean_invoice().model_copy(
        update={
            "line_items": [
                LineItem(
                    description="USB-C dock",
                    quantity=Decimal("6"),
                    unit_price=Decimal("3800.00"),
                    line_total=Decimal("22800.00"),
                    page=1,
                ),
                LineItem(
                    description="Wireless mouse",
                    quantity=Decimal("1"),
                    unit_price=Decimal("500.00"),
                    line_total=Decimal("500.00"),
                    page=1,
                ),
            ],
            "subtotal": Decimal("23300.00"),
            "cgst": Decimal("2097.00"),
            "sgst": Decimal("2097.00"),
            "igst": Decimal("0.00"),
            "grand_total": Decimal("27494.00"),
        }
    )

    comp = build_po_invoice_comparison(po, inv)
    by_desc = {r.description: r for r in comp.rows}

    # Mismatched row
    dock = by_desc["USB-C dock"]
    assert dock.status == "mismatch"
    assert dock.qty_mismatch is True and dock.qty_diff == "+1"
    assert dock.unit_price_mismatch is True and dock.unit_price_diff == "+300.00"
    assert dock.line_total_mismatch is True and dock.line_total_diff == "+5300.00"

    # Invoice-only row
    mouse = by_desc["Wireless mouse"]
    assert mouse.status == "invoice_only"
    assert mouse.po_quantity is None
    assert mouse.inv_line_total == "500.00"

    # PO-only row
    stand = by_desc["Laptop stand"]
    assert stand.status == "po_only"
    assert stand.inv_quantity is None
    assert stand.po_line_total == "12000.00"

    # Totals comparison (Decimal)
    t = comp.totals
    assert t.po_subtotal == "29500.00"
    assert t.inv_subtotal == "23300.00"
    assert t.subtotal_diff == "-6200.00"
    assert t.subtotal_mismatch is True
    assert t.po_tax_total == "5310.00"
    assert t.inv_tax_total == "4194.00"
    assert t.tax_total_diff == "-1116.00"
    assert t.tax_total_mismatch is True
    assert t.po_grand_total == "34810.00"
    assert t.inv_grand_total == "27494.00"
    assert t.grand_total_diff == "-7316.00"
    assert t.grand_total_pct == "-21.02%"
    assert t.difference_direction == "lower"


def test_reject_negative_and_non_numeric_line_item_and_gst_rate():
    from pydantic import ValidationError

    # Negative quantity
    with pytest.raises(ValidationError):
        LineItem(
            description="Bad qty",
            quantity=Decimal("-1"),
            unit_price=Decimal("100.00"),
            line_total=Decimal("100.00"),
        )

    # Negative unit price
    with pytest.raises(ValidationError):
        LineItem(
            description="Bad price",
            quantity=Decimal("1"),
            unit_price=Decimal("-50.00"),
            line_total=Decimal("50.00"),
        )

    # Non-numeric quantity
    with pytest.raises(ValidationError):
        LineItem(
            description="Text qty",
            quantity="abc",  # type: ignore[arg-type]
            unit_price=Decimal("100.00"),
            line_total=Decimal("100.00"),
        )

    # Negative GST rate
    with pytest.raises(ValidationError):
        ExtractedDocumentData(doc_type="invoice", gst_rate=Decimal("-18"))

    # Non-numeric GST rate
    with pytest.raises(ValidationError):
        ExtractedDocumentData(doc_type="invoice", gst_rate="eighteen")  # type: ignore[arg-type]


def test_round_half_up_tax_calculation_matches_preview():
    # Subtotal = 100.05, GST rate = 5% -> 100.05 * 5 / 100 = 5.0025 -> 5.00
    # Subtotal = 1.00, GST rate = 0.5% -> 0.005 -> ROUND_HALF_UP -> 0.01
    inv = _clean_invoice().model_copy(
        update={
            "place_of_supply": "29 - Karnataka",  # inter-state (IGST only)
            "subtotal": Decimal("1.00"),
            "gst_rate": Decimal("0.5"),
            "cgst": Decimal("0.00"),
            "sgst": Decimal("0.00"),
            "igst": Decimal("0.01"),
            "grand_total": Decimal("1.01"),
        }
    )
    assert check_tax_amounts(inv) == []
    assert check_grand_total(inv) == []


def test_synthetic_pdf_bytes_marked_synthetic():
    po_bytes = generate_synthetic_po_pdf()
    inv_bytes = generate_synthetic_invoice_pdf()
    assert po_bytes.startswith(b"%PDF-")
    assert inv_bytes.startswith(b"%PDF-")

    import pymupdf

    for pdf_bytes in (po_bytes, inv_bytes):
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf:
            text = "\\n".join(page.get_text() for page in pdf)
        assert "SYNTHETIC" in text
        assert "GST Rate: 18%" in text
        assert "Place of Supply: 27" in text


def test_template_parser_extracts_synthetic_pdfs_into_pydantic_models():
    import pymupdf

    po_bytes = generate_synthetic_po_pdf()
    invoice_bytes = generate_synthetic_invoice_pdf()

    def parse_pdf(raw: bytes, doc_type: str):
        with pymupdf.open(stream=raw, filetype="pdf") as pdf:
            pages = [(idx + 1, page.get_text()) for idx, page in enumerate(pdf)]
        return parse_document_pages(pages, doc_type=doc_type)

    po = parse_pdf(po_bytes, "po")
    invoice = parse_pdf(invoice_bytes, "invoice")
    assert po.supplier_gstin == SYNTH_SUPPLIER_GSTIN
    assert po.buyer_gstin == SYNTH_BUYER_GSTIN
    assert po.place_of_supply.startswith("27")
    assert po.gst_rate == Decimal("18")
    assert [(item.description, item.quantity, item.unit_price) for item in po.line_items] == [
        ("Laptop stand", Decimal("10"), Decimal("1200.00")),
        ("USB-C dock", Decimal("5"), Decimal("3500.00")),
    ]
    assert invoice.doc_number == "INV-SYNTH-2026-001"
    assert invoice.cgst == Decimal("2790.00")
    assert invoice.sgst == Decimal("2790.00")
    assert invoice.grand_total == Decimal("36850.00")
    assert invoice.provenance["grand_total"].page == 1
    assert "36850" in invoice.provenance["grand_total"].source_text


def test_findings_include_source_page_expected_observed_and_difference():
    inv = _clean_invoice()
    bad_total = inv.model_copy(update={"grand_total": Decimal("35000.00")})
    finding = check_grand_total(bad_total)[0]
    assert finding.expected_value == "34810.00"
    assert finding.observed_value == "35000.00"
    assert finding.difference == "+190.00"
    assert finding.page == 1


@pytest.fixture()
def audit_client(tmp_path: Path):
    db_path = tmp_path / "audit_test.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    test_settings = Settings(
        DATABASE_URL=f"sqlite:///{db_path}",
        UPLOAD_DIR=str(upload_dir),
        DEMO_WORKSPACE_ID="audit-demo-workspace",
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
        yield client

    app.dependency_overrides.clear()
    engine.dispose()


def test_demo_pair_flags_270_total_error_and_300_price_increase(audit_client: TestClient):
    res = audit_client.post("/api/audit/demo-pair")
    assert res.status_code == 201, res.text
    data = res.json()

    assert data["label"] == "SYNTHETIC"
    assert data["po_data"]["supplier_gstin"] == SYNTH_SUPPLIER_GSTIN
    assert data["invoice_data"]["supplier_gstin"] == SYNTH_SUPPLIER_GSTIN
    assert "SYNTHETIC" in data["invoice_data"]["supplier_name"]

    findings = data["audit"]["findings"]

    # 1. Must flag 270.00 grand total error
    total_err = [f for f in findings if f["code"] == "grand_total_mismatch"]
    assert len(total_err) == 1
    assert total_err[0]["expected_value"] == "36580.00"
    assert total_err[0]["observed_value"] == "36850.00"
    assert total_err[0]["difference"] == "+270.00"
    assert total_err[0]["page"] == 1
    assert "36850" in (total_err[0]["source_text"] or "")

    # 2. Must flag 300.00 per-unit price increase on USB-C dock
    price_err = [f for f in findings if f["code"] == "po_price_variance"]
    assert len(price_err) == 1
    assert "USB-C dock" in price_err[0]["title"]
    assert price_err[0]["expected_value"] == "3500.00"
    assert price_err[0]["observed_value"] == "3800.00"
    assert price_err[0]["difference"] == "+300.00 per unit"
    assert price_err[0]["page"] == 1
    assert "USB-C dock" in (price_err[0]["source_text"] or "")

    # 3. GSTIN checks must carry format-only disclaimer
    gstin_checks = [f for f in findings if f["code"] == "gstin_valid"]
    assert len(gstin_checks) == 2
    assert all(f["note"] == GSTIN_CHECK_NOTE for f in gstin_checks)

    # 4. User corrects grand_total to 36580.00 and re-runs -> total error disappears
    corrected_inv = dict(data["invoice_data"])
    corrected_inv["grand_total"] = "36580.00"
    rerun = audit_client.post(
        "/api/audit/run",
        json={
            "po_document_id": data["po_document_id"],
            "invoice_document_id": data["invoice_document_id"],
            "po_data": data["po_data"],
            "invoice_data": corrected_inv,
        },
    )
    assert rerun.status_code == 200, rerun.text
    rerun_codes = [f["code"] for f in rerun.json()["findings"]]
    assert "grand_total_mismatch" not in rerun_codes
    assert "po_price_variance" in rerun_codes
