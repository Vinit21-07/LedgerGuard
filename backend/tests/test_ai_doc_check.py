from app.ai_doc_check import AI_CHECK_DISCLAIMER, run_ai_document_check
from app.config import Settings


def _cfg(api_key: str | None = "test-key") -> Settings:
    return Settings(LLM_API_KEY=api_key, LLM_MODEL="mock-model")


def test_ai_doc_check_marks_matched_needs_review_and_not_found():
    pages = [
        (
            1,
            "Invoice Number: INV-9001\n"
            "Supplier: Apex Pvt Ltd\n"
            "Subtotal: 1000.00\n"
            "CGST: 90.00\n"
            "SGST: 90.00\n"
            "Grand Total: 1200.00\n",
        )
    ]

    def fake_llm(prompt: str):
        # Verify document text is wrapped as untrusted data
        assert "<untrusted_document>" in prompt
        assert "</untrusted_document>" in prompt
        return (
            {
                "fields": {
                    "doc_number": {
                        "value": "INV-9001",
                        "source_text": "Invoice Number: INV-9001",
                        "page": 1,
                    },
                    "supplier_name": {
                        "value": "Fake Invented Corp",
                        "source_text": "Supplier: Fake Invented Corp",
                        "page": 1,
                    },
                    "buyer_gstin": {"value": None, "source_text": None, "page": None},
                    "subtotal": {"value": "1000.00", "source_text": "Subtotal: 1000.00", "page": 1},
                    "cgst": {"value": "90.00", "source_text": "CGST: 90.00", "page": 1},
                    "sgst": {"value": "90.00", "source_text": "SGST: 90.00", "page": 1},
                    "grand_total": {"value": "1200.00", "source_text": "Grand Total: 1200.00", "page": 1},
                }
            },
            None,
        )

    res = run_ai_document_check("doc-1", "inv.pdf", pages, _cfg(), llm_caller=fake_llm)
    assert res.status == "completed"
    assert res.disclaimer == AI_CHECK_DISCLAIMER
    by_key = {f.field: f for f in res.fields}

    assert by_key["doc_number"].status == "matched"
    assert by_key["doc_number"].source_text == "Invoice Number: INV-9001"
    assert by_key["supplier_name"].status == "needs_review"
    assert by_key["buyer_gstin"].status == "not_found"

    # Arithmetic done strictly in Python Decimal (1000 + 90 + 90 = 1180 vs printed 1200 -> +20.00)
    assert res.arithmetic_check.checked is True
    assert res.arithmetic_check.matches is False
    assert res.arithmetic_check.calculated_total == "1180.00"
    assert res.arithmetic_check.printed_total == "1200.00"
    assert res.arithmetic_check.difference == "+20.00"


def test_ai_doc_check_handles_missing_key_and_failure_without_inventing_values():
    pages = [(1, "Invoice Number: INV-100")]

    unavail = run_ai_document_check("doc-2", "inv.pdf", pages, _cfg(api_key=None))
    assert unavail.status == "unavailable"
    assert unavail.error_message
    assert all(f.value is None and f.status == "not_found" for f in unavail.fields)

    failed = run_ai_document_check(
        "doc-3",
        "inv.pdf",
        pages,
        _cfg(),
        llm_caller=lambda _: (None, "AI reading is busy right now."),
    )
    assert failed.status == "failed"
    assert "busy" in (failed.error_message or "").lower()
    assert all(f.value is None and f.status == "not_found" for f in failed.fields)
