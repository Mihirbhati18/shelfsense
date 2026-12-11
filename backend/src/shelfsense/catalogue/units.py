"""Parse pack sizes from free text into normalised quantities.

Sizes arrive as "70g", "1.5 L", "4 x 70 g", "Pack of 6", "500 ML" from OCR,
distributor lists and Open Food Facts. Comparing "1 kg" with "1000 g" needs
one base unit per dimension: grams for weight, millilitres for volume,
pieces for counts.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# unit text -> (base unit, multiplier to base)
_UNITS: dict[str, tuple[str, float]] = {
    "mg": ("g", 0.001),
    "g": ("g", 1.0),
    "gm": ("g", 1.0),
    "gms": ("g", 1.0),
    "gram": ("g", 1.0),
    "grams": ("g", 1.0),
    "kg": ("g", 1000.0),
    "kgs": ("g", 1000.0),
    "ml": ("ml", 1.0),
    "cl": ("ml", 10.0),
    "l": ("ml", 1000.0),
    "ltr": ("ml", 1000.0),
    "litre": ("ml", 1000.0),
    "liter": ("ml", 1000.0),
    "pc": ("pcs", 1.0),
    "pcs": ("pcs", 1.0),
    "piece": ("pcs", 1.0),
    "pieces": ("pcs", 1.0),
    "n": ("pcs", 1.0),
    "tab": ("pcs", 1.0),
    "tabs": ("pcs", 1.0),
    "tablets": ("pcs", 1.0),
    "caps": ("pcs", 1.0),
    "capsules": ("pcs", 1.0),
}

_UNIT_PATTERN = "|".join(sorted(_UNITS, key=len, reverse=True))
_NUMBER = r"\d+(?:[.,]\d+)?"

# "4 x 70 g", "4x70g", "6 * 1 L"
_MULTI = re.compile(
    rf"(?P<count>\d+)\s*[x×*]\s*(?P<value>{_NUMBER})\s*(?P<unit>{_UNIT_PATTERN})\b",
    re.IGNORECASE,
)
# "70 g", "1.5L", "500ml"
_SINGLE = re.compile(rf"(?P<value>{_NUMBER})\s*(?P<unit>{_UNIT_PATTERN})\b", re.IGNORECASE)
# "pack of 6", "set of 4"
_PACK_OF = re.compile(r"(?:pack|set|box)\s+of\s+(?P<count>\d+)", re.IGNORECASE)


@dataclass(frozen=True)
class Quantity:
    """A pack size: ``count`` units of ``value`` ``unit`` each (base units)."""

    value: float
    unit: str
    count: int = 1

    @property
    def total(self) -> float:
        return self.value * self.count

    def label(self) -> str:
        """Human-readable form, e.g. '70 g' or '4 x 70 g'."""
        value = _format_number(self.value)
        if self.unit == "g" and self.value >= 1000:
            value, unit = _format_number(self.value / 1000), "kg"
        elif self.unit == "ml" and self.value >= 1000:
            value, unit = _format_number(self.value / 1000), "L"
        else:
            unit = self.unit
        single = f"{value} {unit}"
        return f"{self.count} x {single}" if self.count > 1 else single

    def same_size(self, other: Quantity, tolerance: float = 0.02) -> bool:
        """True if both describe the same total amount in the same dimension."""
        if self.unit != other.unit:
            return False
        bigger = max(self.total, other.total)
        return bigger == 0 or abs(self.total - other.total) / bigger <= tolerance


def _format_number(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else f"{x:g}"


def _to_float(text: str) -> float:
    return float(text.replace(",", "."))


def parse_size(text: str | None) -> Quantity | None:
    """Parse the first pack size found in ``text``; None if there is none."""
    if not text:
        return None
    match = _MULTI.search(text)
    if match:
        base, factor = _UNITS[match["unit"].lower()]
        return Quantity(_to_float(match["value"]) * factor, base, int(match["count"]))
    match = _SINGLE.search(text)
    if match:
        base, factor = _UNITS[match["unit"].lower()]
        quantity = Quantity(_to_float(match["value"]) * factor, base)
        pack = _PACK_OF.search(text)
        if pack:
            return Quantity(quantity.value, quantity.unit, int(pack["count"]))
        return quantity
    pack = _PACK_OF.search(text)
    if pack:
        return Quantity(1.0, "pcs", int(pack["count"]))
    return None
