"""Load, validate, deduplicate and save catalogue CSV files."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
from pydantic import ValidationError

from .models import Product

COLUMNS = [
    "barcode",
    "brand",
    "product",
    "variant",
    "size",
    "mrp",
    "pack_type",
    "units_per_pack",
    "category",
    "image_file",
    "image_url",
    "source",
]


@dataclass
class RowError:
    row: int  # 1-based data row, as a spreadsheet user would count it
    message: str


@dataclass
class Duplicate:
    row: int
    first_row: int
    reason: str  # "barcode" or "name"


@dataclass
class LoadReport:
    products: list[Product] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)
    duplicates: list[Duplicate] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors and not self.duplicates


def _describe(error: ValidationError) -> str:
    parts = []
    for item in error.errors():
        where = ".".join(str(p) for p in item["loc"]) or "row"
        parts.append(f"{where}: {item['msg']}")
    return "; ".join(parts)


def load_catalogue(path: str | Path) -> LoadReport:
    """Read a catalogue CSV. Invalid rows and duplicates are reported, not raised.

    The first occurrence of a duplicate is kept; later ones are skipped.
    """
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = {"brand", "product"} - set(frame.columns)
    if missing:
        raise ValueError(f"catalogue is missing required columns: {sorted(missing)}")

    report = LoadReport()
    seen_barcodes: dict[str, int] = {}
    seen_keys: dict[str, int] = {}

    for index, record in enumerate(frame.to_dict(orient="records"), start=1):
        data = {k: v for k, v in record.items() if k in COLUMNS and v != ""}
        try:
            item = Product(**data)
        except ValidationError as exc:
            report.errors.append(RowError(index, _describe(exc)))
            continue

        if item.barcode and item.barcode in seen_barcodes:
            report.duplicates.append(Duplicate(index, seen_barcodes[item.barcode], "barcode"))
            continue
        if item.key in seen_keys:
            report.duplicates.append(Duplicate(index, seen_keys[item.key], "name"))
            continue

        if item.barcode:
            seen_barcodes[item.barcode] = index
        seen_keys[item.key] = index
        report.products.append(item)

    return report


def save_catalogue(products: list[Product], path: str | Path) -> None:
    rows = []
    for item in products:
        row = item.model_dump()
        row["pack_type"] = item.pack_type.value
        rows.append(row)
    pd.DataFrame(rows, columns=COLUMNS).to_csv(path, index=False)
