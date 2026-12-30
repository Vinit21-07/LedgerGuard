import { ExtractedDocumentData } from "@/lib/api";

interface ScaledDecimal {
  value: bigint; // represents value / 10^scale
  scale: number;
}

const NON_NEGATIVE_DECIMAL_RE = /^\d+(?:\.\d+)?$/;

export function isValidNonNegativeDecimal(raw: string | null | undefined): boolean {
  if (raw === null || raw === undefined) return false;
  return NON_NEGATIVE_DECIMAL_RE.test(raw.trim());
}

export function validateNonNegativeField(
  raw: string | null | undefined,
  label: string
): string | null {
  const trimmed = (raw ?? "").trim();
  if (!trimmed) return `${label} is required.`;
  if (trimmed.startsWith("-")) return `${label} cannot be negative.`;
  if (!NON_NEGATIVE_DECIMAL_RE.test(trimmed)) {
    return `${label} must be a valid non-negative number.`;
  }
  return null;
}

function parseScaled(raw: string | null | undefined): ScaledDecimal | null {
  const trimmed = (raw ?? "").trim();
  if (!NON_NEGATIVE_DECIMAL_RE.test(trimmed)) return null;
  const parts = trimmed.split(".");
  const intPart = parts[0];
  const fracPart = parts[1] ?? "";
  return {
    value: BigInt(intPart + fracPart),
    scale: fracPart.length,
  };
}

function pow10(n: number): bigint {
  let out = BigInt(1);
  for (let i = 0; i < n; i++) out *= BigInt(10);
  return out;
}

/**
 * Round a non-negative ScaledDecimal to 2 decimal places using ROUND_HALF_UP,
 * matching Python's Decimal.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP).
 */
function roundHalfUp2(dec: ScaledDecimal): bigint {
  // Returns integer paise (value / 100)
  if (dec.scale <= 2) {
    return dec.value * pow10(2 - dec.scale);
  }
  const factor = pow10(dec.scale - 2);
  const quotient = dec.value / factor;
  const remainder = dec.value % factor;
  const half = factor / BigInt(2);
  return remainder >= half ? quotient + BigInt(1) : quotient;
}

function multiplyScaled(a: ScaledDecimal, b: ScaledDecimal): ScaledDecimal {
  return { value: a.value * b.value, scale: a.scale + b.scale };
}

function addScaled(a: ScaledDecimal, b: ScaledDecimal): ScaledDecimal {
  if (a.scale === b.scale) {
    return { value: a.value + b.value, scale: a.scale };
  }
  if (a.scale > b.scale) {
    return { value: a.value + b.value * pow10(a.scale - b.scale), scale: a.scale };
  }
  return { value: a.value * pow10(b.scale - a.scale) + b.value, scale: b.scale };
}

function divByIntRoundHalfUp2(dec: ScaledDecimal, divisor: bigint): bigint {
  // Compute roundHalfUp2(dec / divisor) with exact BigInt math.
  // Scale numerator so that target scale is 2 (multiply by 10^(2-scale) if needed).
  let num = dec.value;
  let den = divisor;
  if (dec.scale < 2) {
    num *= pow10(2 - dec.scale);
  } else if (dec.scale > 2) {
    den *= pow10(dec.scale - 2);
  }
  const q = num / den;
  const r = num % den;
  return r * BigInt(2) >= den ? q + BigInt(1) : q;
}

function paiseToString(paise: bigint): string {
  const abs = paise < BigInt(0) ? -paise : paise;
  const sign = paise < BigInt(0) ? "-" : "";
  const whole = abs / BigInt(100);
  const frac = (abs % BigInt(100)).toString().padStart(2, "0");
  return `${sign}${whole.toString()}.${frac}`;
}

function extractStateCode(raw: string | null | undefined): string | null {
  if (!raw) return null;
  const match = raw.trim().match(/^(\d{2})\b/);
  if (match) return match[1];
  const digits = raw.trim().match(/^(\d{2})/);
  return digits ? digits[1] : null;
}

function parsePrintedPaise(raw: string | null | undefined): bigint | null {
  const s = parseScaled(raw);
  if (s === null) return null;
  return roundHalfUp2(s);
}

export interface PreviewAmountRow {
  label: string;
  calculated: string;
  printed: string | null;
  diff: string | null;
  differs: boolean;
}

export interface PreviewLineItem {
  calculatedLineTotal: string | null;
  printedLineTotal: string | null;
  diff: string | null;
  differs: boolean;
  qtyError: string | null;
  priceError: string | null;
}

export interface DocumentCalcPreview {
  lines: PreviewLineItem[];
  gstRateError: string | null;
  hasErrors: boolean;
  isIntraState: boolean;
  totals: {
    subtotal: PreviewAmountRow;
    cgst: PreviewAmountRow;
    sgst: PreviewAmountRow;
    igst: PreviewAmountRow;
    grandTotal: PreviewAmountRow;
  };
}

function buildAmountRow(
  label: string,
  calcPaise: bigint,
  printedRaw: string | null | undefined
): PreviewAmountRow {
  const printedPaise = parsePrintedPaise(printedRaw);
  const calculated = paiseToString(calcPaise);
  if (printedPaise === null) {
    return {
      label,
      calculated,
      printed: printedRaw ?? null,
      diff: null,
      differs: false,
    };
  }
  const diffPaise = calcPaise - printedPaise;
  return {
    label,
    calculated,
    printed: paiseToString(printedPaise),
    diff: diffPaise === BigInt(0) ? "0.00" : `${diffPaise > BigInt(0) ? "+" : ""}${paiseToString(diffPaise)}`,
    differs: diffPaise !== BigInt(0),
  };
}

/**
 * Compute instant invoice/PO preview using exact BigInt ROUND_HALF_UP arithmetic
 * matching backend Decimal checks. Never mutates or overwrites printed document values.
 */
export function computeDocumentPreview(
  doc: ExtractedDocumentData,
  printedSnapshot?: ExtractedDocumentData | null
): DocumentCalcPreview {
  const printed = printedSnapshot ?? doc;
  const gstRateError =
    doc.gst_rate === null || doc.gst_rate === ""
      ? null
      : validateNonNegativeField(doc.gst_rate, "GST rate");
  const gstRate = gstRateError ? null : parseScaled(doc.gst_rate);

  let exactSubtotal: ScaledDecimal = { value: BigInt(0), scale: 2 };
  let hasLineErrors = false;

  const lines: PreviewLineItem[] = doc.line_items.map((item, idx) => {
    const qtyError = validateNonNegativeField(String(item.quantity ?? ""), "Quantity");
    const priceError = validateNonNegativeField(String(item.unit_price ?? ""), "Unit price");
    if (qtyError || priceError) hasLineErrors = true;

    const printedItem = printed.line_items[idx];
    const printedRaw = printedItem?.line_total ?? item.line_total ?? null;
    const printedPaise = parsePrintedPaise(printedRaw);

    if (qtyError || priceError) {
      return {
        calculatedLineTotal: null,
        printedLineTotal: printedPaise !== null ? paiseToString(printedPaise) : printedRaw,
        diff: null,
        differs: false,
        qtyError,
        priceError,
      };
    }

    const qty = parseScaled(String(item.quantity))!;
    const price = parseScaled(String(item.unit_price))!;
    const prod = multiplyScaled(qty, price);
    exactSubtotal = addScaled(exactSubtotal, prod);
    const calcPaise = roundHalfUp2(prod);

    const differs = printedPaise !== null && calcPaise !== printedPaise;
    const diffPaise = printedPaise !== null ? calcPaise - printedPaise : null;

    return {
      calculatedLineTotal: paiseToString(calcPaise),
      printedLineTotal: printedPaise !== null ? paiseToString(printedPaise) : printedRaw,
      diff:
        diffPaise !== null && diffPaise !== BigInt(0)
          ? `${diffPaise > BigInt(0) ? "+" : ""}${paiseToString(diffPaise)}`
          : "0.00",
      differs,
      qtyError: null,
      priceError: null,
    };
  });

  const subtotalPaise = roundHalfUp2(exactSubtotal);
  const subtotalScaled: ScaledDecimal = { value: subtotalPaise, scale: 2 };

  const supplierState = extractStateCode(doc.supplier_gstin);
  const posState = extractStateCode(doc.place_of_supply);
  const isIntraState = Boolean(supplierState && posState && supplierState === posState);

  const hasPerLineRates = doc.line_items.some(
    (item) => item.gst_rate !== null && item.gst_rate !== undefined && item.gst_rate !== ""
  );
  let totalTaxPaise = BigInt(0);
  if (hasPerLineRates) {
    let exactTax: ScaledDecimal = { value: BigInt(0), scale: 2 };
    let allKnown = true;
    for (const item of doc.line_items) {
      const qty = parseScaled(String(item.quantity));
      const price = parseScaled(String(item.unit_price));
      const lineRateRaw =
        item.gst_rate !== null && item.gst_rate !== undefined && item.gst_rate !== ""
          ? item.gst_rate
          : doc.gst_rate;
      const lineRate = parseScaled(lineRateRaw);
      if (!qty || !price || !lineRate) {
        allKnown = false;
        break;
      }
      const lineAmt = multiplyScaled(qty, price);
      const lineTax = multiplyScaled(lineAmt, lineRate);
      exactTax = addScaled(exactTax, lineTax);
    }
    if (allKnown) {
      totalTaxPaise = divByIntRoundHalfUp2(exactTax, BigInt(100));
    }
  } else if (gstRate !== null) {
    totalTaxPaise = divByIntRoundHalfUp2(
      multiplyScaled(subtotalScaled, gstRate),
      BigInt(100)
    );
  }

  let cgstPaise = BigInt(0);
  let sgstPaise = BigInt(0);
  let igstPaise = BigInt(0);

  if (isIntraState) {
    const halfPaise = divByIntRoundHalfUp2(
      { value: totalTaxPaise, scale: 2 },
      BigInt(2)
    );
    cgstPaise = halfPaise;
    sgstPaise = halfPaise;
  } else {
    igstPaise = totalTaxPaise;
  }

  const grandTotalPaise = subtotalPaise + cgstPaise + sgstPaise + igstPaise;

  return {
    lines,
    gstRateError,
    hasErrors: hasLineErrors || Boolean(gstRateError),
    isIntraState,
    totals: {
      subtotal: buildAmountRow("Subtotal", subtotalPaise, printed.subtotal),
      cgst: buildAmountRow("CGST", cgstPaise, printed.cgst),
      sgst: buildAmountRow("SGST", sgstPaise, printed.sgst),
      igst: buildAmountRow("IGST", igstPaise, printed.igst),
      grandTotal: buildAmountRow("Grand Total", grandTotalPaise, printed.grand_total),
    },
  };
}
