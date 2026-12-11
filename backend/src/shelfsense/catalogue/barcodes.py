"""GTIN (EAN/UPC) barcode validation.

Barcodes read by a camera or typed by a person are often wrong by one digit.
Every GTIN ends in a check digit computed from the others (GS1 mod-10), so a
single wrong digit is always caught before we look a product up.
"""

from __future__ import annotations

VALID_LENGTHS = (8, 12, 13, 14)

# GS1 prefixes 200-299 are reserved for in-store / restricted circulation use
# (loose items, weighed goods). They never identify a real branded product.
_IN_STORE_PREFIXES = range(200, 300)
_INDIA_PREFIX = "890"


def clean(code: str) -> str:
    """Strip spaces, dashes and other separators that scanners or OCR add."""
    return "".join(ch for ch in str(code) if ch.isdigit())


def check_digit(body: str) -> int:
    """Compute the GS1 check digit for the digits *before* the check digit.

    From the right, digits are weighted 3, 1, 3, 1, ...; the check digit
    brings the weighted sum up to the next multiple of 10.
    """
    if not body.isdigit():
        raise ValueError(f"barcode body must be digits, got {body!r}")
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body)))
    return (10 - total % 10) % 10


def is_valid(code: str) -> bool:
    """True if ``code`` is a GTIN-8/12/13/14 with a correct check digit."""
    digits = clean(code)
    if len(digits) not in VALID_LENGTHS:
        return False
    return check_digit(digits[:-1]) == int(digits[-1])


def normalize(code: str) -> str:
    """Return the GTIN as 13 digits (UPC-A gets a leading zero).

    GTIN-8 and GTIN-14 keep their own length: padding them would create a
    different number, not the same product.
    """
    digits = clean(code)
    if not is_valid(digits):
        raise ValueError(f"invalid barcode: {code!r}")
    if len(digits) == 12:
        return "0" + digits
    return digits


def with_check_digit(body: str) -> str:
    """Append the correct check digit to ``body`` (useful for test data)."""
    body = clean(body)
    return body + str(check_digit(body))


def is_indian(code: str) -> bool:
    """True for GTIN-13 codes issued by GS1 India (prefix 890)."""
    digits = clean(code)
    return len(digits) == 13 and digits.startswith(_INDIA_PREFIX)


def is_in_store(code: str) -> bool:
    """True for restricted-circulation codes (prefix 200-299)."""
    digits = clean(code)
    return len(digits) == 13 and int(digits[:3]) in _IN_STORE_PREFIXES
