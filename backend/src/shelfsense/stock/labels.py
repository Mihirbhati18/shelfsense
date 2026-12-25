"""What a customer is told about stock: a word, never a number.

Stock is an estimate, so the label looks at the low end of the range. A customer who
walks over for something marked available should nearly always find it.
"""

from __future__ import annotations

from enum import Enum

from .engine import StockEstimate

PLENTY = 5  # pieces at the low end of the range


class Label(str, Enum):
    AVAILABLE = "available"
    FEW = "few"
    ASK = "ask"


def label_for(estimate: StockEstimate) -> Label:
    if estimate.stale or estimate.low is None or estimate.low < 1:
        return Label.ASK  # an old count, never counted, or possibly sold out
    return Label.AVAILABLE if estimate.low >= PLENTY else Label.FEW
