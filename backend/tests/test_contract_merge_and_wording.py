from app.contract_review import run_contract_review, sanitize_legal_language


def test_merge_same_clause_keeps_higher_severity_and_both_sources():
    page_text = (
        "2. Term and Auto-Renewal\n"
        "This Agreement shall automatically renew for successive 12-month renewal terms "
        "unless either party gives written notice of non-renewal prior to expiry.\n\n"
        "5. Indemnification\n"
        "Client shall indemnify and defend Vendor against any and all third-party claims "
        "with no monetary cap.\n"
    )
    pages = [(1, page_text)]

    def mock_llm(_pages):
        return (
            [
                # Overlapping renewal quote with CRITICAL severity (higher than rule's HIGH)
                {
                    "clause_type": "renewal",
                    "title": "Auto-renewal lock-in",
                    "exact_quote": (
                        "This Agreement shall automatically renew for successive 12-month "
                        "renewal terms unless either party gives written notice of non-renewal"
                    ),
                    "page": 1,
                    "severity": "critical",
                    "explanation": "Auto-renewal requires review required before signing.",
                    "lawyer_question": "Is this clause illegal?",
                },
                # Genuinely separate clause on same page (different clause_type: termination)
                {
                    "clause_type": "termination",
                    "title": "Notice period termination",
                    "exact_quote": "gives written notice of non-renewal prior to expiry.",
                    "page": 1,
                    "severity": "medium",
                    "explanation": "Notice window meaning review required.",
                    "lawyer_question": "How early must we send notice?",
                },
            ],
            "active (mock)",
        )

    review = run_contract_review(
        document_id="merge-doc-1",
        filename="contract.pdf",
        pages=pages,
        llm_caller=mock_llm,
    )

    # Renewal finding MUST be merged (only 1 renewal finding, NOT 2)
    renewal_findings = [f for f in review.findings if f.clause_type == "renewal"]
    assert len(renewal_findings) == 1
    rf = renewal_findings[0]
    assert rf.severity == "critical"  # higher of high vs critical
    assert rf.source == "rule+llm"  # both sources preserved
    assert "automatically renew" in rf.exact_quote.lower()

    # Separate termination clause MUST remain separate
    term_findings = [f for f in review.findings if f.clause_type == "termination"]
    assert len(term_findings) == 1
    assert term_findings[0].source == "llm"

    # Never states "illegal", no awkward duplicated phrasing
    for f in review.findings:
        assert "illegal" not in f.explanation.lower()
        assert "illegal" not in f.lawyer_question.lower()
        assert "requires review required" not in f.explanation.lower()
        assert "meaning review required" not in f.explanation.lower()


def test_sanitize_legal_language_avoids_broken_phrasing():
    s1 = sanitize_legal_language("This clause requires illegal terms.")
    assert "illegal" not in s1.lower()
    assert "requires review required" not in s1.lower()

    s2 = sanitize_legal_language("Broad waiver, meaning unenforceable rights.")
    assert "unenforceable" not in s2.lower()
    assert "meaning review required" not in s2.lower()

    s3 = sanitize_legal_language("This term is illegal and unenforceable.")
    assert "illegal" not in s3.lower()
    assert "unenforceable" not in s3.lower()
    assert s3.lower().count("review required") == 1
