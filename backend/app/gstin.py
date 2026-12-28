import re

GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN_REGEX = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")


def compute_gstin_check_char(prefix14: str) -> str:
    """Compute the 15th mod-36 checksum character for a 14-char GSTIN prefix."""
    prefix = prefix14.strip().upper()
    if len(prefix) != 14:
        raise ValueError("GSTIN prefix must be exactly 14 characters.")

    total = 0
    for i, ch in enumerate(prefix):
        if ch not in GSTIN_CHARS:
            raise ValueError(f"Invalid GSTIN character: {ch!r}")
        code_point = GSTIN_CHARS.index(ch)
        factor = 2 if i % 2 == 1 else 1
        product = factor * code_point
        total += (product // 36) + (product % 36)

    check_code = (36 - (total % 36)) % 36
    return GSTIN_CHARS[check_code]


def make_valid_gstin(prefix14: str) -> str:
    """Build a syntactically and checksum-valid 15-character GSTIN."""
    prefix = prefix14.strip().upper()
    return prefix + compute_gstin_check_char(prefix)


def validate_gstin(gstin: str | None) -> tuple[bool, str | None]:
    """Validate GSTIN format and mod-36 checksum.

    Returns (is_valid, reason_if_invalid).
    Note: This is a format/checksum check only — NOT government verified.
    """
    if not gstin or not gstin.strip():
        return False, "GSTIN is missing."

    normalized = gstin.strip().upper()
    if len(normalized) != 15:
        return False, f"Expected 15 characters, got {len(normalized)}."

    if not GSTIN_REGEX.match(normalized):
        return False, "Does not match Indian GSTIN format (2-digit state + PAN + entity + Z + check digit)."

    expected_check = compute_gstin_check_char(normalized[:14])
    if normalized[14] != expected_check:
        return (
            False,
            f"Checksum mismatch: expected check digit '{expected_check}', observed '{normalized[14]}'.",
        )

    return True, None


def extract_state_code(value: str | None) -> str | None:
    """Extract leading 2-digit Indian GST state code from a GSTIN or place of supply string."""
    if not value:
        return None
    match = re.search(r"\b([0-9]{2})\b", value.strip())
    if match:
        return match.group(1)
    # Handle GSTIN where digits are attached to letters (e.g. '27ABCDE...')
    gstin_match = re.match(r"^([0-9]{2})", value.strip())
    return gstin_match.group(1) if gstin_match else None
