export type ExplanationLang = "en" | "hinglish";

const INVOICE_EXPLANATIONS: Record<string, { en: string; hinglish: string }> = {
  missing_field: {
    en: "A required invoice detail is missing. Confirm it on the original document before paying.",
    hinglish: "Invoice mein ek zaroori detail missing hai. Payment se pehle original document check karein.",
  },
  gstin_invalid: {
    en: "The GSTIN did not pass format and checksum verification. Ask the vendor to confirm it.",
    hinglish: "GSTIN ka format ya checksum match nahi hua. Vendor se sahi GSTIN confirm karein.",
  },
  line_total_mismatch: {
    en: "Quantity multiplied by unit price does not match the printed line total.",
    hinglish: "Quantity aur unit price ka guna (multiply) printed line total se match nahi kar raha.",
  },
  subtotal_mismatch: {
    en: "The printed subtotal does not match the sum of all line items.",
    hinglish: "Printed subtotal sabhi line items ke total se match nahi kar raha.",
  },
  tax_regime_mismatch: {
    en: "The GST type (CGST/SGST vs IGST) does not match the supplier and place of supply states.",
    hinglish: "Lagaya gaya GST type (CGST/SGST ya IGST) supplier aur place of supply state se match nahi karta.",
  },
  tax_mismatch: {
    en: "The tax amount charged does not match the expected GST calculation on the subtotal.",
    hinglish: "Lagaya gaya tax amount subtotal ke expected GST calculation se alag hai.",
  },
  grand_total_mismatch: {
    en: "Subtotal plus taxes does not equal the printed grand total on the invoice.",
    hinglish: "Subtotal aur tax jodkar printed grand total se match nahi kar raha.",
  },
  grand_total_round_off: {
    en: "Minor whole-rupee round-off (up to ₹0.50) between calculated and printed grand total.",
    hinglish: "Calculated aur printed grand total mein ₹0.50 tak ka chhota round-off hai.",
  },
  tax_rate_unknown: {
    en: "One or more line items are missing a GST rate. Confirm the rates before finalizing tax checks.",
    hinglish: "Ek ya zyada items ka GST rate missing hai. Tax check se pehle rate confirm karein.",
  },
  duplicate_invoice: {
    en: "An invoice with the same supplier GSTIN and invoice number already exists in your workspace.",
    hinglish: "Same supplier GSTIN aur invoice number wala invoice pehle se aapke workspace mein hai.",
  },
  po_price_variance: {
    en: "The invoiced unit price differs from the agreed Purchase Order unit price.",
    hinglish: "Invoice ka unit price Purchase Order (PO) ke agreed price se alag hai.",
  },
  po_quantity_variance: {
    en: "The billed quantity differs from the quantity listed on the Purchase Order.",
    hinglish: "Invoice mein bill ki gayi quantity PO mein di gayi quantity se alag hai.",
  },
  po_unmatched_item: {
    en: "This invoice line item could not be found on the matched Purchase Order.",
    hinglish: "Yeh invoice item matched Purchase Order (PO) mein nahi mila.",
  },
  po_fuzzy_match_pending: {
    en: "This item name looks similar to a PO item. Confirm whether they are the same before comparing.",
    hinglish: "Is item ka naam PO item se milta-julta hai. Compare karne se pehle confirm karein ki dono same hain.",
  },
  po_total_mismatch: {
    en: "The invoice grand total differs from the matched Purchase Order grand total.",
    hinglish: "Invoice ka grand total matched Purchase Order (PO) ke grand total se alag hai.",
  },
};

const CONTRACT_EXPLANATIONS: Record<string, string> = {
  payment:
    "Payment terms ko dhyan se check karein — payment deadline, late fee ya withholding clauses aapke cash flow par asar daal sakte hain.",
  renewal:
    "Auto-renewal ya lock-in period clause hai. Notice date miss hone par contract apne aap renew ho sakta hai.",
  termination:
    "Contract khatam karne (exit) ke rules aur notice period check karein, taaki zaroorat par aasani se bahar nikal sakein.",
  price_change:
    "Vendor ko price badhane ka adhikar mil raha hai. Confirm karein ki kitni notice ya cap zaroori hai.",
  liability:
    "Liability ya damage limit aapke risk ko kaafi badha ya ghata sakti hai. Lawyer se verify karwayein.",
  indemnity:
    "Indemnity clause mein aapko ya vendor ko dusre ke nuksaan ki zimmedari leni pad sakti hai.",
  confidentiality:
    "Confidentiality aur data use ke rules check karein ki aapki company ki jankari safe rahe.",
  ip:
    "IP (ownership) clause dekhein ki kaam ke baad rights kis ke paas rahenge — aapke ya vendor ke.",
  dispute:
    "Dispute aur court location (jurisdiction) check karein, kyunki jhagda hone par wahin case ladna hoga.",
};

export function getInvoiceExplanation(
  code: string,
  lang: ExplanationLang
): string | null {
  const entry = INVOICE_EXPLANATIONS[code];
  if (!entry) return null;
  return lang === "hinglish" ? entry.hinglish : entry.en;
}

export function getContractExplanation(
  clauseType: string,
  lang: ExplanationLang,
  originalExplanation: string
): string {
  if (lang === "hinglish") {
    return CONTRACT_EXPLANATIONS[clauseType] ?? originalExplanation;
  }
  return originalExplanation;
}
