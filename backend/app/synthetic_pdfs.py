import pymupdf

from app.gstin import make_valid_gstin

# Synthetic Maharashtra (state code 27) GSTINs with valid mod-36 checksums
SYNTH_SUPPLIER_GSTIN = make_valid_gstin("27AABCS1234F1Z")
SYNTH_BUYER_GSTIN = make_valid_gstin("27AAACB5678G1Z")


def _render_lines_pdf(title: str, lines: list[str]) -> bytes:
    """Render a clean single-page PDF clearly marked SYNTHETIC."""
    doc = pymupdf.open()
    try:
        page = doc.new_page(width=595, height=842)  # A4
        # Prominent SYNTHETIC banner
        banner_rect = pymupdf.Rect(40, 32, 555, 62)
        page.draw_rect(banner_rect, color=(0.75, 0.35, 0.0), fill=(1.0, 0.95, 0.85))
        page.insert_text(
            (52, 51),
            "SYNTHETIC DEMO DOCUMENT - FOR EVALUATION TESTING ONLY (NOT A REAL BILL)",
            fontsize=10,
            color=(0.6, 0.25, 0.0),
        )

        y = 92
        page.insert_text((40, y), title, fontsize=16, color=(0.08, 0.12, 0.22))
        y += 28

        for line in lines:
            if line == "":
                y += 10
                continue
            page.insert_text((40, y), line, fontsize=10.5, color=(0.1, 0.1, 0.1))
            y += 18

        return doc.tobytes()
    finally:
        doc.close()


def generate_synthetic_po_pdf() -> bytes:
    """Generate the synthetic Purchase Order PDF (state 27, GST 18%).

    PO:
      - Laptop stand: 10 x 1200 = 12000.00
      - USB-C dock:    5 x 3500 = 17500.00
      - Subtotal:                 29500.00
      - CGST (9%):                 2655.00
      - SGST (9%):                 2655.00
      - Grand Total:              34810.00
    """
    lines = [
        "PO Number: PO-SYNTH-2026-001",
        "Date: 2026-12-01",
        "Supplier Name: Apex Peripherals Pvt Ltd (SYNTHETIC)",
        f"Supplier GSTIN: {SYNTH_SUPPLIER_GSTIN}",
        "Buyer Name: Bharat MSME Solutions (SYNTHETIC)",
        f"Buyer GSTIN: {SYNTH_BUYER_GSTIN}",
        "Place of Supply: 27 - Maharashtra",
        "GST Rate: 18%",
        "",
        "Line Items (Description | Qty | Unit Price | Line Total)",
        "Laptop stand | 10 | 1200.00 | 12000.00",
        "USB-C dock | 5 | 3500.00 | 17500.00",
        "",
        "Subtotal: 29500.00",
        "CGST (9%): 2655.00",
        "SGST (9%): 2655.00",
        "IGST (0%): 0.00",
        "Grand Total: 34810.00",
    ]
    return _render_lines_pdf("PURCHASE ORDER (SYNTHETIC)", lines)


def generate_synthetic_invoice_pdf() -> bytes:
    """Generate the synthetic Tax Invoice PDF (state 27, GST 18%) with seeded discrepancies.

    Invoice:
      - Laptop stand: 10 x 1200 = 12000.00
      - USB-C dock:    5 x 3800 = 19000.00  (+300/unit vs PO)
      - Subtotal:                 31000.00
      - CGST (9%):                 2790.00
      - SGST (9%):                 2790.00
      - Printed Grand Total:      36850.00  (correct is 36580.00 -> +270.00 error!)
    """
    lines = [
        "Invoice Number: INV-SYNTH-2026-001",
        "Date: 2026-12-10",
        "Supplier Name: Apex Peripherals Pvt Ltd (SYNTHETIC)",
        f"Supplier GSTIN: {SYNTH_SUPPLIER_GSTIN}",
        "Buyer Name: Bharat MSME Solutions (SYNTHETIC)",
        f"Buyer GSTIN: {SYNTH_BUYER_GSTIN}",
        "Place of Supply: 27 - Maharashtra",
        "GST Rate: 18%",
        "",
        "Line Items (Description | Qty | Unit Price | Line Total)",
        "Laptop stand | 10 | 1200.00 | 12000.00",
        "USB-C dock | 5 | 3800.00 | 19000.00",
        "",
        "Subtotal: 31000.00",
        "CGST (9%): 2790.00",
        "SGST (9%): 2790.00",
        "IGST (0%): 0.00",
        "Grand Total: 36850.00",
    ]
    return _render_lines_pdf("TAX INVOICE (SYNTHETIC)", lines)
