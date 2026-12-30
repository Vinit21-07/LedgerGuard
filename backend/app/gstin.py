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


GST_STATE_CODES: dict[str, str] = {
    "jammu and kashmir": "01",
    "jammu & kashmir": "01",
    "j&k": "01",
    "himachal pradesh": "02",
    "punjab": "03",
    "chandigarh": "04",
    "uttarakhand": "05",
    "uttaranchal": "05",
    "haryana": "06",
    "delhi": "07",
    "nct of delhi": "07",
    "new delhi": "07",
    "rajasthan": "08",
    "uttar pradesh": "09",
    "bihar": "10",
    "sikkim": "11",
    "arunachal pradesh": "12",
    "nagaland": "13",
    "manipur": "14",
    "mizoram": "15",
    "tripura": "16",
    "meghalaya": "17",
    "assam": "18",
    "west bengal": "19",
    "jharkhand": "20",
    "odisha": "21",
    "orissa": "21",
    "chhattisgarh": "22",
    "chattisgarh": "22",
    "madhya pradesh": "23",
    "gujarat": "24",
    "daman and diu": "25",
    "dadra and nagar haveli": "26",
    "dadra and nagar haveli and daman and diu": "26",
    "dadra & nagar haveli and daman & diu": "26",
    "maharashtra": "27",
    "andhra pradesh": "37",
    "karnataka": "29",
    "goa": "30",
    "lakshadweep": "31",
    "kerala": "32",
    "tamil nadu": "33",
    "tamilnadu": "33",
    "puducherry": "34",
    "pondicherry": "34",
    "andaman and nicobar islands": "35",
    "andaman and nicobar": "35",
    "andaman & nicobar islands": "35",
    "telangana": "36",
    "ladakh": "38",
    "other territory": "97",
    "centre jurisdiction": "99",
}


def extract_state_code(value: str | None) -> str | None:
    """Extract 2-digit Indian GST state code from a GSTIN, code, or state name."""
    if not value:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    match = re.search(r"\b([0-9]{2})\b", cleaned)
    if match:
        return match.group(1)
    # Handle GSTIN where digits are attached to letters (e.g. '27ABCDE...')
    gstin_match = re.match(r"^([0-9]{2})", cleaned)
    if gstin_match:
        return gstin_match.group(1)
    # Fall back to matching Indian state / UT names (case-insensitive)
    norm = re.sub(r"[^a-z& ]+", " ", cleaned.lower())
    norm = " ".join(norm.split())
    if norm in GST_STATE_CODES:
        return GST_STATE_CODES[norm]
    # Check if a known state name appears as a whole phrase (longest first)
    for state_name in sorted(GST_STATE_CODES, key=len, reverse=True):
        if re.search(rf"\b{re.escape(state_name)}\b", norm):
            return GST_STATE_CODES[state_name]
    return None
