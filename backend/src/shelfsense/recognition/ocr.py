"""Read the words printed on a packet (optional: needs RapidOCR).

Pictures alone cannot tell look-alike variants apart (Robin *Starch* and Robin
*Stysel* share one design). The words can. A reader returns the words it finds;
:func:`label_text` joins them in reading order for catalogue search
(``catalogue.search.CatalogueIndex``), which repairs OCR typos and uses pack
sizes to choose between variants.

The engine is RapidOCR (PaddleOCR models on ONNX Runtime, Apache-2.0). It runs
on the CPU, so it does not compete with the detector for GPU memory. Decision
D-019 records why, and ``scripts/evaluate_ocr.py`` measures it.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

import cv2
import numpy as np

from ..catalogue import barcodes
from ..catalogue.models import Product
from ..catalogue.search import CatalogueIndex, Match, repair_ocr
from .detection import Box

# Catalogue names are in Latin letters; other scripts (and the Chinese
# characters some OCR models emit for decorative type) only add noise.
_NOT_LATIN = re.compile(r"[^0-9A-Za-z.,%&'+/ -]+")
_DIGIT_RUN = re.compile(r"\d{8,14}")
MAX_SIDE = 2000


@dataclass(frozen=True)
class Word:
    text: str
    confidence: float  # 0-1
    x1: float
    y1: float
    x2: float
    y2: float


class TextReader(Protocol):
    def read(self, image: np.ndarray) -> list[Word]:
        """Words on the image, with boxes in the image's own pixels."""
        ...


def reading_scale(height: int, width: int) -> float:
    """How much to resize a photo before reading it.

    Small photos are enlarged (at most 1.5x) so letters are big enough to read;
    very large ones are shrunk to keep the reading time bounded.
    """
    longest = max(height, width, 1)
    if longest > MAX_SIDE:
        return MAX_SIDE / longest
    return min(1.5, MAX_SIDE / longest)


def words_by_box(words: list[Word], boxes: list[Box]) -> list[list[Word]]:
    """Give each word to the smallest box that contains its centre.

    The shelf is read once and shared out, instead of reading every packet
    separately, so the time does not grow with the number of packets.
    """
    shared: list[list[Word]] = [[] for _ in boxes]
    for word in words:
        x, y = (word.x1 + word.x2) / 2, (word.y1 + word.y2) / 2
        inside = [i for i, b in enumerate(boxes) if b.x1 <= x <= b.x2 and b.y1 <= y <= b.y2]
        if inside:
            shared[min(inside, key=lambda i: boxes[i].area)].append(word)
    return shared


def label_text(words: list[Word], min_confidence: float = 0.3) -> str:
    """Join confident words top to bottom, left to right."""
    kept = [w for w in words if w.confidence >= min_confidence and w.text.strip()]
    if not kept:
        return ""
    line_height = np.median([w.y2 - w.y1 for w in kept]) or 1.0
    kept.sort(key=lambda w: (round(w.y1 / line_height), w.x1))
    text = " ".join(_NOT_LATIN.sub(" ", w.text) for w in kept)
    return " ".join(text.split())


def _box(points) -> tuple[float, float, float, float]:
    pts = np.asarray(points, dtype=float).reshape(-1, 2)
    return (
        float(pts[:, 0].min()),
        float(pts[:, 1].min()),
        float(pts[:, 0].max()),
        float(pts[:, 1].max()),
    )


class RapidOcrReader:
    def __init__(self):
        try:
            from rapidocr_onnxruntime import RapidOCR
        except ImportError as exc:  # pragma: no cover - only without the package
            raise ImportError("Label reading needs RapidOCR; see the README quick start") from exc
        self._engine = RapidOCR()

    def read(self, image: np.ndarray) -> list[Word]:
        scale = reading_scale(*image.shape[:2])
        if scale != 1.0:
            image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        # Shelf labels are upright, so the upside-down text check is skipped.
        found, _ = self._engine(image, use_cls=False)
        return [
            Word(text, float(conf), *(v / scale for v in _box(points)))
            for points, text, conf in found or []
        ]


@dataclass(frozen=True)
class TextMatch:
    key: str
    score: float  # 0-100; 100 for a printed barcode
    via: str  # "barcode" or "name"


class TextMatcher:
    """Turn label text into one product, or nothing when the text cannot decide.

    A printed barcode number (with a valid check digit) is an exact match. Name
    matches must be strong and clearly ahead of the runner-up: a pack that only
    says "Sprite" fits every Sprite size equally, so it decides nothing.

    ``own`` holds the keys of products this shop has. Against a long product list many
    names come close to each other, and one the shop has is far more likely than one it
    never had. It wins such a tie, unless only the size is in doubt.
    """

    def __init__(
        self,
        index: CatalogueIndex,
        key_of: Callable[[Product], str],
        min_score: float = 80.0,
        min_lead: float = 5.0,
        own: frozenset[str] = frozenset(),
    ):
        self.index = index
        self.key_of = key_of
        self.min_score = min_score
        self.min_lead = min_lead
        self.own = own

    def _close(self, text: str) -> list[Match]:
        """The best name matches that the text cannot tell apart, best first."""
        found = self.index.search(text, top_k=50, min_score=self.min_score - self.min_lead)
        if not found or found[0].score < self.min_score:
            return []
        near = [m for m in found if found[0].score - m.score < self.min_lead]
        # "Marie Gold" fits a pack that says "Vita Marie Gold" just as well; the name
        # that explains more of the words is the right one.
        read = set(repair_ocr(text).split())
        names = [set(m.product.search_text.split()) for m in near]
        whole = [name for name in names if name <= read]
        return [m for m, name in zip(near, names, strict=True) if not any(name < w for w in whole)]

    def match(self, text: str) -> TextMatch | None:
        for run in _DIGIT_RUN.findall(text.replace(" ", "")):
            if barcodes.is_valid(run):
                product = self.index.by_barcode(barcodes.normalize(run))
                if product is not None:
                    return TextMatch(self.key_of(product), 100.0, "barcode")
        near = self._close(text)
        if len(near) > 1:
            mine = [m for m in near if self.key_of(m.product) in self.own]
            if len(mine) != 1:
                return None
            name = mine[0].product.search_text
            if any(m is not mine[0] and m.product.search_text == name for m in near):
                return None  # the same product in another size
            near = mine
        if not near:
            return None
        return TextMatch(self.key_of(near[0].product), near[0].score, "name")

    def suggest(self, text: str, limit: int = 5) -> list[str]:
        """Products to offer when the text narrows it down but cannot decide."""
        near = [(self.key_of(m.product), m.product) for m in self._close(text)]

        def order(item: tuple[str, Product]) -> tuple[bool, float]:
            key, product = item
            size = product.quantity
            return key not in self.own, size.total if size else 0.0

        return [key for key, _ in sorted(near, key=order)[:limit]]
