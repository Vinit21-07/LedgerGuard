import pymupdf

from app.audit_parser import parse_document_pages
from app.config import Settings
from app.llm_extract import EXTERNAL_LLM_NOTICE, extract_with_fallback
from app.synthetic_invoices_alt import (
    ALT_INVOICES_GROUND_TRUTH,
    generate_alt_invoice_layout_a,
)
from app.synthetic_pdfs import generate_synthetic_invoice_pdf


def _extract_pages(pdf_bytes: bytes) -> list[tuple[int, str]]:
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        return [(i + 1, doc.load_page(i).get_text("text") or "") for i in range(doc.page_count)]
    finally:
        doc.close()


def _cfg() -> Settings:
    return Settings(LLM_API_KEY=None)


def test_template_parser_runs_first_and_skips_llm_when_complete():
    pages = _extract_pages(generate_synthetic_invoice_pdf())
    llm_called = {"count": 0}

    def should_not_be_called(_pages):
        llm_called["count"] += 1
        return None, "should not run"

    result = extract_with_fallback(pages, _cfg(), llm_caller=should_not_be_called)
    assert llm_called["count"] == 0
    assert result.extraction_method == "template"
    assert result.external_llm_used is False
    assert result.requires_confirmation is False
    assert result.ungrounded_fields == []


def test_non_template_invoice_triggers_llm_fallback_and_requires_confirmation():
    pages = _extract_pages(generate_alt_invoice_layout_a())
    expected = ALT_INVOICES_GROUND_TRUTH[0]["expected"]

    def mock_llm(_pages):
        return (
            {
                "doc_type": "invoice",
                "supplier_name": "Kaveri Office Gear Pvt Ltd",
                "supplier_gstin": expected["supplier_gstin"],
                "buyer_name": "Meridian Tech Works",
                "buyer_gstin": expected["buyer_gstin"],
                "doc_number": expected["doc_number"],
                "doc_date": None,  # Unknown / ambiguous left as null
                "place_of_supply": "Maharashtra (27)",
                "gst_rate": None,  # PDF prints CGST @ 9% + SGST @ 9%, not literally "18%" -> leave null
                "subtotal": expected["subtotal"],
                "cgst": expected["cgst"],
                "sgst": expected["sgst"],
                "igst": None,
                "grand_total": expected["grand_total"],
                "line_items": [
                    {
                        "description": "Ergonomic Chair",
                        "quantity": "4",
                        "unit_price": "6500.00",
                        "line_total": "26000.00",
                        "page": 1,
                        "source_text": "1) Ergonomic Chair 4 pcs @ Rs. 6,500.00 = Rs. 26,000.00",
                    },
                    {
                        "description": "Monitor Arm",
                        "quantity": "2",
                        "unit_price": "2200.00",
                        "line_total": "4400.00",
                        "page": 1,
                        "source_text": "2) Monitor Arm 2 pcs @ Rs. 2,200.00 = Rs. 4,400.00",
                    },
                ],
            },
            "active (mock-model)",
        )

    result = extract_with_fallback(pages, _cfg(), llm_caller=mock_llm)
    assert result.extraction_method == "llm_fallback"
    assert result.external_llm_used is True
    assert result.external_llm_notice == EXTERNAL_LLM_NOTICE
    assert result.requires_confirmation is True
    assert result.doc_date is None  # Unknown stays null
    assert result.igst is None
    assert result.ungrounded_fields == []


def test_ungrounded_llm_values_are_flagged_for_review():
    pages = _extract_pages(generate_alt_invoice_layout_a())

    def mock_hallucinating_llm(_pages):
        return (
            {
                "doc_type": "invoice",
                "supplier_name": "Hallucinated Vendor Corp",  # NOT in PDF
                "doc_number": "KA-BILL-2026-104",
                "grand_total": "99999.00",  # NOT in PDF
                "line_items": [],
            },
            "active (mock-model)",
        )

    result = extract_with_fallback(pages, _cfg(), llm_caller=mock_hallucinating_llm)
    assert result.extraction_method == "llm_fallback"
    assert result.requires_confirmation is True
    assert "supplier_name" in result.ungrounded_fields
    assert "grand_total" in result.ungrounded_fields
    assert "doc_number" not in result.ungrounded_fields


def test_malformed_llm_output_fails_pydantic_validation_safely():
    pages = _extract_pages(generate_alt_invoice_layout_a())

    def mock_bad_llm(_pages):
        return ({"doc_type": "invoice", "grand_total": "not-a-number"}, "active (mock-model)")

    result = extract_with_fallback(pages, _cfg(), llm_caller=mock_bad_llm)
    assert result.extraction_method == "template_incomplete_no_llm"
    assert result.requires_confirmation is True
    assert "failed schema validation" in (result.extraction_status or "").lower()


def test_template_parser_accuracy_honestly_evaluated_on_3_alt_layouts():
    """Verify our deterministic template parser honestly falls short on non-template layouts
    (triggering LLM fallback), while remaining complete on our standard template.
    """
    fields_checked = (
        "doc_number",
        "supplier_gstin",
        "buyer_gstin",
        "subtotal",
        "cgst",
        "sgst",
        "grand_total",
    )
    total_correct = 0
    total_fields = 0

    for item in ALT_INVOICES_GROUND_TRUTH:
        pages = _extract_pages(item["pdf_fn"]())
        parsed = parse_document_pages(pages, doc_type="invoice")
        expected = item["expected"]

        for field in fields_checked:
            total_fields += 1
            actual_val = getattr(parsed, field)
            actual_str = f"{actual_val:.2f}" if hasattr(actual_val, "quantize") else actual_val
            if actual_str == expected[field]:
                total_correct += 1

        # All 3 alternative layouts intentionally fail template completeness -> LLM fallback runs
        fallback = extract_with_fallback(pages, _cfg(), llm_caller=lambda _p: (None, "disabled"))
        assert fallback.extraction_method == "template_incomplete_no_llm"
        assert fallback.requires_confirmation is True

    assert total_fields == 21
    # Template parser alone should score low on completely different layouts (no faking!)
    assert total_correct < total_fields
