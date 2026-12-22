"""Request and response bodies."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ShopIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class ShopOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    created_at: datetime


class ProductIn(BaseModel):
    barcode: str | None = None
    brand: str = Field(min_length=1)
    product: str = Field(min_length=1)
    variant: str | None = None
    size: str | None = None
    mrp: float | None = Field(default=None, ge=0)
    pack_type: str = "single"
    units_per_pack: int = Field(default=1, ge=1)
    category: str | None = None


class ProductOut(BaseModel):
    id: int
    barcode: str | None
    brand: str
    product: str
    variant: str | None
    size: str | None
    mrp: float | None
    pack_type: str
    units_per_pack: int
    category: str | None
    display_name: str


class ProductMatch(BaseModel):
    product: ProductOut
    score: float
    size_match: bool | None


class ImportResult(BaseModel):
    added: int
    skipped_existing: int
    invalid_rows: int
    duplicate_rows: int


class ReferenceOut(BaseModel):
    id: int
    product: ProductOut
    status: str
    confirmations: int
    source: str


class BoxOut(BaseModel):
    x1: float
    y1: float
    x2: float
    y2: float


class ScanItemOut(BaseModel):
    id: int
    box: BoxOut
    level: str
    product: ProductOut | None
    similarity: float
    options: list[ProductOut]
    reasons: list[str]
    confirmed_product_id: int | None
    confirmed_product: ProductOut | None


class ScanOut(BaseModel):
    id: int
    shop_id: int
    width: int
    height: int
    duration_ms: float
    created_at: datetime
    items: list[ScanItemOut]
    counts: dict[int, int]  # product id -> visible packets (green + yellow)
    levels: dict[str, int]


class ConfirmIn(BaseModel):
    product_id: int
    # Given when the shopkeeper scanned this product's barcode: the crop is trusted at once.
    barcode: str | None = None


class UndoIn(BaseModel):
    item_ids: list[int] = Field(min_length=1)


class BarcodeOut(BaseModel):
    barcode: str
