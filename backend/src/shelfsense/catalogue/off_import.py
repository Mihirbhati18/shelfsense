"""Import Indian products from the Open Food Facts JSONL data dump.

The full dump is several gigabytes, so it is streamed line by line and never
loaded into memory. Only products tagged as sold in the chosen country are
kept. Data: Open Food Facts (ODbL), images CC BY-SA.
"""

from __future__ import annotations

import gzip
import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from pydantic import ValidationError

from . import barcodes
from .models import Product

SOURCE = "openfoodfacts"
INDIA = "en:india"


@dataclass
class ImportStats:
    read: int = 0
    other_country: int = 0
    missing_fields: int = 0
    invalid_barcode: int = 0
    duplicates: int = 0
    kept: int = 0


def _open(path: Path) -> TextIO:
    if path.suffix == ".gz":
        return gzip.open(path, "rt", encoding="utf-8")
    return path.open("r", encoding="utf-8")


def _category(tags: list[str] | None) -> str | None:
    """Most specific English category: 'en:instant-noodles' -> 'instant noodles'."""
    english = [t for t in tags or [] if t.startswith("en:")]
    if not english:
        return None
    return english[-1][3:].replace("-", " ")


def _first_brand(brands: str | None) -> str | None:
    if not brands:
        return None
    first = brands.split(",")[0].strip()
    return first or None


def to_product(record: dict) -> Product | None:
    """Map one Open Food Facts record to a Product; None if unusable."""
    name = record.get("product_name_en") or record.get("product_name")
    brand = _first_brand(record.get("brands"))
    if not name or not brand:
        return None
    code = barcodes.clean(record.get("code", ""))
    return Product(
        barcode=code if barcodes.is_valid(code) else None,
        brand=brand,
        product=name,
        size=record.get("quantity"),
        category=_category(record.get("categories_tags")),
        image_url=record.get("image_front_url") or record.get("image_url"),
        source=SOURCE,
    )


def iter_products(
    lines: Iterable[str], country: str = INDIA, stats: ImportStats | None = None
) -> Iterator[Product]:
    """Yield unique, valid products for ``country`` from JSONL lines."""
    stats = stats if stats is not None else ImportStats()
    seen_barcodes: set[str] = set()
    seen_keys: set[str] = set()

    for line in lines:
        if not line.strip():
            continue
        stats.read += 1
        record = json.loads(line)
        if country not in (record.get("countries_tags") or []):
            stats.other_country += 1
            continue
        code = barcodes.clean(record.get("code", ""))
        if code and not barcodes.is_valid(code):
            stats.invalid_barcode += 1
            continue
        try:
            product = to_product(record)
        except ValidationError:
            product = None
        if product is None:
            stats.missing_fields += 1
            continue
        if (product.barcode and product.barcode in seen_barcodes) or product.key in seen_keys:
            stats.duplicates += 1
            continue
        if product.barcode:
            seen_barcodes.add(product.barcode)
        seen_keys.add(product.key)
        stats.kept += 1
        yield product


def import_dump(path: str | Path, country: str = INDIA) -> tuple[list[Product], ImportStats]:
    stats = ImportStats()
    with _open(Path(path)) as handle:
        products = list(iter_products(handle, country, stats))
    return products, stats
