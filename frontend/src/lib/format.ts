/**
 * Format a numeric/decimal string in Indian Rupee grouping (e.g. "36850.00" -> "₹36,850.00")
 * using pure string manipulation so backend Decimal precision is never lost to JS floats.
 */
function groupIndianInteger(digits: string): string {
  if (digits.length <= 3) return digits;
  const lastThree = digits.slice(-3);
  const rest = digits.slice(0, -3);
  const groupedRest = rest.replace(/\B(?=(\d{2})+(?!\d))/g, ",");
  return `${groupedRest},${lastThree}`;
}

export function formatINR(value: string | number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  const raw = String(value).trim();
  if (!raw) return "—";

  const match = raw.match(/^([+-])?(\d+)(?:\.(\d+))?$/);
  if (!match) return raw;

  const sign = match[1] ?? "";
  const intPart = match[2];
  const fracPart = (match[3] ?? "").padEnd(2, "0");
  return `${sign}₹${groupIndianInteger(intPart)}.${fracPart}`;
}

/**
 * Format a signed currency difference string such as "+2040.00" or "+2040.00 (+5.86%)"
 * or "+300.00 per unit" into Indian Rupee format without touching backend precision.
 */
export function formatINRDiff(value: string | null | undefined): string {
  if (value === null || value === undefined) return "—";
  const raw = String(value).trim();
  if (!raw) return "—";

  const match = raw.match(/^([+-])?(\d+\.\d{2})(.*)$/);
  if (!match) return raw;

  const sign = match[1] ?? "";
  const formatted = formatINR(match[2]);
  const suffix = match[3] ?? "";
  return `${sign}${formatted}${suffix}`;
}
