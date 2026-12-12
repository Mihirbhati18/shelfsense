"""The product record every recognition result is grounded in."""

from __future__ import annotations

import re
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import barcodes
from .units import Quantity, parse_size


class PackType(str, Enum):
    SINGLE = "single"
    MULTIPACK = "multipack"
    CARTON = "carton"
    STRIP = "strip"
    LOOSE = "loose"


_NON_WORD = re.compile(r"[^a-z0-9]+")


def normalize_text(text: str | None) -> str:
    """Lowercase, drop punctuation, collapse spaces: 'Parle-G ' -> 'parle g'."""
    if not text:
        return ""
    return _NON_WORD.sub(" ", text.lower()).strip()


class Product(BaseModel):
    """One sellable item. Each pack type of a product is its own record."""

    model_config = ConfigDict(str_strip_whitespace=True, use_enum_values=False)

    barcode: str | None = None
    brand: str = Field(min_length=1)
    product: str = Field(min_length=1)
    variant: str | None = None
    size: str | None = None
    mrp: float | None = Field(default=None, ge=0)
    pack_type: PackType = PackType.SINGLE
    units_per_pack: int = Field(default=1, ge=1)
    category: str | None = None
    image_file: str | None = None
    image_url: str | None = None
    source: str | None = None

    @field_validator(
        "barcode",
        "variant",
        "size",
        "category",
        "image_file",
        "image_url",
        "source",
        mode="before",
    )
    @classmethod
    def _empty_to_none(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, float) and value != value:  # NaN from pandas
            return None
        text = str(value).strip()
        return text or None

    @field_validator("mrp", mode="before")
    @classmethod
    def _blank_mrp(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        if isinstance(value, float) and value != value:
            return None
        return value

    @field_validator("barcode")
    @classmethod
    def _valid_barcode(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not barcodes.is_valid(value):
            raise ValueError(f"invalid barcode check digit or length: {value}")
        return barcodes.normalize(value)

    @property
    def quantity(self) -> Quantity | None:
        return parse_size(self.size)

    @property
    def display_name(self) -> str:
        # "Parle" + "Parle-G Biscuits" reads "Parle-G Biscuits", not "Parle Parle-G Biscuits".
        repeats_brand = normalize_text(self.product).startswith(normalize_text(self.brand))
        parts = [self.product] if repeats_brand else [self.brand, self.product]
        if self.variant:
            parts.append(self.variant)
        quantity = self.quantity
        if quantity:
            parts.append(quantity.label())
        elif self.size:
            parts.append(self.size)
        if self.pack_type is not PackType.SINGLE:
            label = self.pack_type.value
            if self.units_per_pack > 1:
                label += f" of {self.units_per_pack}"
            parts.append(f"({label})")
        return " ".join(parts)

    @property
    def key(self) -> str:
        """Identity used to find duplicates that have no barcode."""
        quantity = self.quantity
        size = quantity.label() if quantity else normalize_text(self.size)
        return "|".join(
            [
                normalize_text(self.brand),
                normalize_text(self.product),
                normalize_text(self.variant),
                normalize_text(size),
                self.pack_type.value,
                str(self.units_per_pack),
            ]
        )

    @property
    def search_text(self) -> str:
        """Everything OCR might read on the pack, normalised."""
        return normalize_text(" ".join(filter(None, [self.brand, self.product, self.variant])))
