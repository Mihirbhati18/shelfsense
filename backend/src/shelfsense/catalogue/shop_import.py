"""Read a product or stock list exported from billing software.

Every program names its columns differently, so headings are matched against common
names. Medical shops export one row per batch: rows of the same product are joined
and their stock is added up.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field

from pydantic import ValidationError

from . import barcodes
from .io import RowError
from .models import Product, normalize_text

MAX_ROWS = 20_000

# Our field -> headings that mean it, after normalising. The first heading found wins.
HEADINGS = {
    "barcode": ["barcode", "bar code", "ean", "ean code", "gtin", "upc"],
    "brand": ["brand", "brand name", "company", "company name", "manufacturer", "mfr", "mfg"],
    "product": [
        "product", "product name", "item", "item name", "name", "medicine", "medicine name",
        "description", "item description", "particulars",
    ],
    "variant": ["variant", "flavour", "flavor"],
    "size": ["size", "packing", "pack", "pack size", "weight", "unit size"],
    "mrp": ["mrp", "m r p", "price"],
    "stock": [
        "stock", "qty", "quantity", "current stock", "closing stock", "stock qty",
        "balance", "available", "closing qty",
    ],
}  # fmt: skip


@dataclass
class ShopImport:
    products: list[Product] = field(default_factory=list)
    stock: dict[str, float] = field(default_factory=dict)  # product key -> pieces
    errors: list[RowError] = field(default_factory=list)
    columns: dict[str, str] = field(default_factory=dict)  # our field -> heading in the file


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")  # older Windows programs


def _number(text: str) -> float:
    return float(text.replace(",", "").replace("₹", "").strip())


def find_columns(headings: list[str]) -> dict[str, str]:
    by_name = {normalize_text(h): h for h in reversed(headings) if h}
    found = {}
    for name, options in HEADINGS.items():
        match = next((by_name[o] for o in options if o in by_name), None)
        if match is not None:
            found[name] = match
    return found


def _product(cells: dict[str, str]) -> Product:
    name = cells.get("product", "")
    if not name:
        raise ValueError("no product name")
    # Many exports have no brand; medicines and groceries start with it ("Dolo 650").
    brand = cells.get("brand") or name.split()[0]
    code = barcodes.clean(cells.get("barcode", ""))
    # Programs put their own item codes in the barcode column: not worth losing the row.
    code = code if barcodes.is_valid(code) and not barcodes.is_in_store(code) else None
    mrp = cells.get("mrp")
    try:
        price = _number(mrp) if mrp else None
    except ValueError:
        price = None
    return Product(
        barcode=code,
        brand=brand,
        product=name,
        variant=cells.get("variant"),
        size=cells.get("size"),
        mrp=price if price and price > 0 else None,
        source="shop import",
    )


def read_shop_list(data: bytes) -> ShopImport:
    """Products and stock from a CSV file. Raises ValueError when it cannot be read at all."""
    text = _decode(data)
    if "\x00" in text or text.startswith("PK"):
        raise ValueError("this is not a CSV file; in Excel choose Save as, then CSV")
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) < 2:
        raise ValueError("the file has no rows")
    delimiter = max(",;\t|", key=lines[0].count)
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    result = ShopImport(columns=find_columns([h or "" for h in reader.fieldnames or []]))
    if "product" not in result.columns:
        raise ValueError("no column with product names; name one column Product or Item name")

    first: dict[str, Product] = {}  # by barcode or key
    for number, row in enumerate(reader, start=1):
        if number > MAX_ROWS:
            raise ValueError(f"the file has more than {MAX_ROWS} rows; split it into parts")
        cells = {k: (row.get(h) or "").strip() for k, h in result.columns.items()}
        if not any(cells.values()):
            continue
        try:
            item = _product(cells)
            stock = _number(cells["stock"]) if cells.get("stock") else None
        except ValidationError as exc:
            result.errors.append(RowError(number, exc.errors()[0]["msg"]))
            continue
        except ValueError as exc:
            reason = "no product name" if "product name" in str(exc) else "stock is not a number"
            result.errors.append(RowError(number, reason))
            continue
        known = first.get(item.barcode or "") or first.get(item.key)
        if known is None:
            known = item
            result.products.append(item)
        for name in (item.barcode, item.key):
            if name:
                first.setdefault(name, known)
        if stock is not None:
            result.stock[known.key] = result.stock.get(known.key, 0.0) + max(stock, 0.0)
    return result
