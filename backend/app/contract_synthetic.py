import pymupdf


def generate_synthetic_vendor_agreement_pdf() -> bytes:
    """Generate a 2-page SYNTHETIC vendor agreement PDF containing 5 seeded risk clauses
    plus standard commercial clauses for keyword detection demos.
    """
    pages_content: list[tuple[str, list[str]]] = [
        (
            "VENDOR SERVICES AGREEMENT (SYNTHETIC)",
            [
                "Effective Date: 2026-12-01",
                "Vendor: Apex Peripherals Pvt Ltd (SYNTHETIC)",
                "Client: Bharat MSME Solutions (SYNTHETIC)",
                "Jurisdiction: Mumbai, Maharashtra (State Code 27)",
                "",
                "1. Payment Terms and Late Fee",
                "Client shall pay all undisputed invoices within 30 days of invoice date. "
                "Any overdue balance shall incur a late fee of 2.5% per month compounded "
                "until paid in full, in addition to recovery costs.",
                "",
                "2. Term and Auto-Renewal",
                "This Agreement has an initial term of 12 months. Upon expiration, this "
                "Agreement shall automatically renew for successive 12-month renewal terms "
                "unless either party provides timely written notice of non-renewal.",
                "",
                "3. Termination Notice",
                "Either party may terminate this Agreement for convenience only by giving at "
                "least 90 days prior written cancellation notice before the end of the "
                "then-current term. Early termination does not waive remaining fee commitments.",
                "",
                "4. Price Revision",
                "Vendor may unilaterally increase service fees and revise unit pricing upon "
                "15 days email notice without requiring Client's written consent or renewal "
                "approval.",
            ],
        ),
        (
            "VENDOR SERVICES AGREEMENT (SYNTHETIC) — CONTINUED",
            [
                "5. Indemnification",
                "Client shall indemnify, defend, and hold harmless Vendor, its affiliates, "
                "officers, and contractors from and against any and all claims, losses, "
                "damages, fines, and expenses arising out of or relating to the Agreement, "
                "whether caused by Client or third parties, with no monetary cap.",
                "",
                "6. Limitation of Liability",
                "Vendor's aggregate liability under this Agreement shall not exceed the fees "
                "paid in the preceding 3 months. Vendor shall not be liable for indirect or "
                "consequential damages.",
                "",
                "7. Confidentiality",
                "Both parties shall protect Confidential Information received under this "
                "Agreement and shall not disclose non-public business data to third parties "
                "for 3 years after termination.",
                "",
                "8. Intellectual Property",
                "All pre-existing software, templates, and intellectual property remain the "
                "sole property of Vendor. Client receives a limited, non-exclusive license "
                "to use deliverables during the active term.",
                "",
                "9. Dispute Resolution",
                "Any dispute arising out of this Agreement shall be referred to binding "
                "arbitration seated in Mumbai, India under the Arbitration and Conciliation "
                "Act, 1996, in the English language.",
            ],
        ),
    ]

    doc = pymupdf.open()
    try:
        for title, lines in pages_content:
            page = doc.new_page(width=595, height=842)  # A4
            banner_rect = pymupdf.Rect(40, 32, 555, 62)
            page.draw_rect(banner_rect, color=(0.75, 0.35, 0.0), fill=(1.0, 0.95, 0.85))
            page.insert_text(
                (52, 51),
                "SYNTHETIC DEMO CONTRACT - FOR EVALUATION TESTING ONLY (NOT LEGAL ADVICE)",
                fontsize=9.5,
                color=(0.6, 0.25, 0.0),
            )

            y = 92
            page.insert_text((40, y), title, fontsize=14, color=(0.08, 0.12, 0.22))
            y += 28

            for line in lines:
                if not line:
                    y += 10
                    continue
                rect = pymupdf.Rect(40, y, 555, y + 110)
                used = page.insert_textbox(
                    rect,
                    line,
                    fontsize=10.5,
                    color=(0.12, 0.14, 0.18),
                    lineheight=1.35,
                )
                # Advance y cleanly based on line count estimate
                est_lines = max(1, (len(line) // 82) + 1)
                if line[:2].isdigit() and ". " in line[:4]:
                    y += 18
                else:
                    y += max(20, est_lines * 16 + 8)
                _ = used

        return doc.tobytes()
    finally:
        doc.close()
