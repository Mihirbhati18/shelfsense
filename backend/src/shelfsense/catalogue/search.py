"""Catalogue grounding: turn noisy OCR text into ranked catalogue products.

OCR on a packet returns fragments such as "MAGG1 ... ATTA 80g". This module
repairs common OCR character confusions, compares the words with every
product's brand/product/variant text using token-based fuzzy matching, and
re-ranks by pack size, which is what tells look-alike variants apart.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from rapidfuzz import fuzz

from .models import PackType, Product, normalize_text
from .units import Quantity, parse_size

# Characters OCR commonly reads as digits inside words.
_DIGIT_TO_LETTER = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "8": "b"})
_SIZE_TOKEN = re.compile(r"^\d+(?:[.,]\d+)?[a-z]*$")
_BULK_WORDS = {"carton", "case", "box", "outer"}

SIZE_MATCH_BONUS = 15.0
SIZE_MISMATCH_PENALTY = 25.0
PACK_MISMATCH_PENALTY = 10.0


@dataclass(frozen=True)
class Match:
    product: Product
    score: float  # 0-100
    size_match: bool | None  # None when the query or product has no size


def repair_ocr(text: str) -> str:
    """Fix digits misread inside words ('MAGG1' -> 'maggi'); keep real sizes ('80g')."""
    repaired = []
    for token in normalize_text(text).split():
        has_letters = any(c.isalpha() for c in token)
        has_digits = any(c.isdigit() for c in token)
        if has_letters and has_digits and not _SIZE_TOKEN.match(token):
            token = token.translate(_DIGIT_TO_LETTER)
        repaired.append(token)
    return " ".join(repaired)


def _strip_size(text: str) -> str:
    """Remove size and number tokens so they do not distort name matching."""
    return " ".join(t for t in text.split() if not any(c.isdigit() for c in t))


def _size_score(query: Quantity | None, product: Product) -> tuple[float, bool | None]:
    item = product.quantity
    if query is None or item is None:
        return 0.0, None
    if query.unit != item.unit:
        return 0.0, None
    # Compare per-unit size so "70 g" also finds a "4 x 70 g" multipack's unit.
    same = Quantity(query.value, query.unit).same_size(Quantity(item.value, item.unit))
    return (SIZE_MATCH_BONUS, True) if same else (-SIZE_MISMATCH_PENALTY, False)


class CatalogueIndex:
    """In-memory search index over a list of products."""

    def __init__(self, products: list[Product]):
        self.products = list(products)
        self._names = [p.search_text for p in self.products]
        self._brands = [normalize_text(p.brand) for p in self.products]
        self._by_barcode = {p.barcode: p for p in self.products if p.barcode}
        self._by_key = {p.key: p for p in self.products}

    def by_barcode(self, code: str) -> Product | None:
        """Exact lookup; the code must already be valid and normalised."""
        return self._by_barcode.get(code)

    def by_key(self, key: str) -> Product | None:
        return self._by_key.get(key)

    def search(self, text: str, top_k: int = 5, min_score: float = 55.0) -> list[Match]:
        repaired = repair_ocr(text)
        words = _strip_size(repaired)
        if not words:
            return []
        query_size = parse_size(repaired)
        wants_bulk = bool(_BULK_WORDS & set(words.split()))

        matches = []
        for product, name, brand in zip(self.products, self._names, self._brands, strict=True):
            name_score = fuzz.token_set_ratio(words, name)
            brand_score = fuzz.partial_ratio(brand, words) if brand else 0.0
            score = 0.75 * name_score + 0.25 * brand_score

            size_delta, size_match = _size_score(query_size, product)
            score += size_delta

            is_bulk = product.pack_type in (PackType.CARTON, PackType.MULTIPACK)
            if is_bulk != wants_bulk:
                score -= PACK_MISMATCH_PENALTY

            score = max(0.0, min(100.0, score))
            if score >= min_score:
                matches.append(Match(product, round(score, 1), size_match))

        matches.sort(key=lambda m: m.score, reverse=True)
        return matches[:top_k]
