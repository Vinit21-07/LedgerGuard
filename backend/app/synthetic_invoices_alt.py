import pymupdf

from app.gstin import make_valid_gstin

ALT_SUPPLIER_GSTIN = make_valid_gstin("27AABCK1234L1Z")
ALT_BUYER_GSTIN = make_valid_gstin("27AAACM9876P1Z")


def _pdf_from_text(title: str, body: str) -> bytes:
    doc = pymupdf.open()
    try:
        page = doc.new_page(width=595, height=842)
        banner = pymupdf.Rect(40, 28, 555, 54)
        page.draw_rect(banner, color=(0.75, 0.4, 0.0), fill=(1.0, 0.96, 0.88))
        page.insert_text(
            (52, 45),
            "SYNTHETIC NON-TEMPLATE INVOICE — LAYOUT EVALUATION ONLY",
            fontsize=9,
            color=(0.55, 0.25, 0.0),
        )
        page.insert_text((40, 82), title, fontsize=14, color=(0.08, 0.12, 0.22))
        page.insert_textbox(
            pymupdf.Rect(40, 102, 555, 780),
            body,
            fontsize=10.5,
            color=(0.12, 0.14, 0.18),
            lineheight=1.45,
        )
        return doc.tobytes()
    finally:
        doc.close()


def generate_alt_invoice_layout_a() -> bytes:
    """Layout A: Compact commercial bill with different labels and space-aligned rows."""
    body = (
        "Tax Inv # : KA-BILL-2026-104        Issued On: 14-Dec-2026\n"
        f"Bill From : Kaveri Office Gear Pvt Ltd (GST No {ALT_SUPPLIER_GSTIN})\n"
        f"Bill To   : Meridian Tech Works (GST No {ALT_BUYER_GSTIN})\n"
        "POS       : Maharashtra (27)\n"
        "\n"
        "ITEMS SUMMARY\n"
        "1) Ergonomic Chair       4 pcs  @ Rs. 6,500.00   = Rs. 26,000.00\n"
        "2) Monitor Arm           2 pcs  @ Rs. 2,200.00   = Rs. 4,400.00\n"
        "\n"
        "Taxable Value: 30,400.00\n"
        "CGST @ 9%: 2,736.00\n"
        "SGST @ 9%: 2,736.00\n"
        "Invoice Total (Rounded): Rs. 35,872.00\n"
    )
    return _pdf_from_text("COMMERCIAL BILL — LAYOUT A (SYNTHETIC)", body)


def generate_alt_invoice_layout_b() -> bytes:
    """Layout B: Narrative / prose-style service invoice with bullet items."""
    body = (
        "Reference INV-PROSE-2026-88, dated 18 December 2026.\n"
        f"Issued by Sahyadri Cloud Consulting LLP ({ALT_SUPPLIER_GSTIN}) "
        f"to Deccan Logistics Pvt Ltd ({ALT_BUYER_GSTIN}).\n"
        "Service delivered within State Code 27 - Maharashtra.\n"
        "\n"
        "Summary of charges:\n"
        "- Security Audit Workshop: 2 sessions at INR 15000.00 each (INR 30000.00)\n"
        "- Compliance Checklist Review: 1 lot at INR 10000.00 each (INR 10000.00)\n"
        "\n"
        "Total before GST comes to INR 40000.00.\n"
        "Central GST 9% is INR 3600.00 and State GST 9% is INR 3600.00.\n"
        "Net Payable Amount: INR 47200.00.\n"
    )
    return _pdf_from_text("SERVICE STATEMENT — LAYOUT B (SYNTHETIC)", body)


def generate_alt_invoice_layout_c() -> bytes:
    """Layout C: Indian currency formatting, reversed labels, and shorthand GST."""
    body = (
        "BILL NO. MTC/26-27/052 | 22/12/2026\n"
        "FROM: Metro Cables & Hardware\n"
        f"GSTIN/UIN: {ALT_SUPPLIER_GSTIN}\n"
        "CUSTOMER: Orion Manufacturing India\n"
        f"CUSTOMER GSTIN/UIN: {ALT_BUYER_GSTIN}\n"
        "State/POS: 27 (Maharashtra)\n"
        "\n"
        "Particulars / Qty / Rate / Amt\n"
        "CAT6 Ethernet Drum  x  3  @  4,500.00  -->  13,500.00\n"
        "Patch Panel 24-Port x  2  @  2,800.00  -->  5,600.00\n"
        "\n"
        "Sub-Total (Excl. Tax) = INR 19,100.00\n"
        "C-GST (9%) = INR 1,719.00\n"
        "S-GST (9%) = INR 1,719.00\n"
        "Amount Due = INR 22,538.00\n"
    )
    return _pdf_from_text("TAX BILL — LAYOUT C (SYNTHETIC)", body)


# Ground-truth values used by automated accuracy tests (NOT used in production code).
ALT_INVOICES_GROUND_TRUTH = [
    {
        "name": "Layout A (Compact commercial bill)",
        "pdf_fn": generate_alt_invoice_layout_a,
        "expected": {
            "doc_number": "KA-BILL-2026-104",
            "supplier_gstin": ALT_SUPPLIER_GSTIN,
            "buyer_gstin": ALT_BUYER_GSTIN,
            "subtotal": "30400.00",
            "cgst": "2736.00",
            "sgst": "2736.00",
            "grand_total": "35872.00",
            "line_item_count": 2,
        },
    },
    {
        "name": "Layout B (Prose / narrative invoice)",
        "pdf_fn": generate_alt_invoice_layout_b,
        "expected": {
            "doc_number": "INV-PROSE-2026-88",
            "supplier_gstin": ALT_SUPPLIER_GSTIN,
            "buyer_gstin": ALT_BUYER_GSTIN,
            "subtotal": "40000.00",
            "cgst": "3600.00",
            "sgst": "3600.00",
            "grand_total": "47200.00",
            "line_item_count": 2,
        },
    },
    {
        "name": "Layout C (Reversed labels & Indian format)",
        "pdf_fn": generate_alt_invoice_layout_c,
        "expected": {
            "doc_number": "MTC/26-27/052",
            "supplier_gstin": ALT_SUPPLIER_GSTIN,
            "buyer_gstin": ALT_BUYER_GSTIN,
            "subtotal": "19100.00",
            "cgst": "1719.00",
            "sgst": "1719.00",
            "grand_total": "22538.00",
            "line_item_count": 2,
        },
    },
]
