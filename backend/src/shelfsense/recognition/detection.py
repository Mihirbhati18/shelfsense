"""Shelf detection: find each packet in a shelf photo.

``Detector`` is the interface; ``owl_detector.OwlDetector`` implements it with
an open-vocabulary model (optional extra). Detectors return raw boxes; the
functions here clean them up the same way for any detector:

- non-maximum suppression removes duplicate boxes on one packet
- size and shape filters drop specks and slivers
- container removal drops a box drawn around a whole row of packets
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import numpy as np


@dataclass(frozen=True)
class Box:
    x1: float
    y1: float
    x2: float
    y2: float
    score: float = 1.0
    label: str = "product"

    @property
    def width(self) -> float:
        return max(0.0, self.x2 - self.x1)

    @property
    def height(self) -> float:
        return max(0.0, self.y2 - self.y1)

    @property
    def area(self) -> float:
        return self.width * self.height


class Detector(Protocol):
    def detect(self, image: np.ndarray) -> list[Box]:
        """Return candidate product boxes in pixel coordinates."""
        ...


def iou(a: Box, b: Box) -> float:
    ix = max(0.0, min(a.x2, b.x2) - max(a.x1, b.x1))
    iy = max(0.0, min(a.y2, b.y2) - max(a.y1, b.y1))
    inter = ix * iy
    union = a.area + b.area - inter
    return inter / union if union > 0 else 0.0


def overlap_of(inner: Box, outer: Box) -> float:
    """Share of ``inner``'s area that lies inside ``outer``."""
    ix = max(0.0, min(inner.x2, outer.x2) - max(inner.x1, outer.x1))
    iy = max(0.0, min(inner.y2, outer.y2) - max(inner.y1, outer.y1))
    return ix * iy / inner.area if inner.area > 0 else 0.0


def nms(boxes: list[Box], threshold: float = 0.5) -> list[Box]:
    """Keep the highest-scoring box among heavily overlapping ones."""
    kept: list[Box] = []
    for box in sorted(boxes, key=lambda b: b.score, reverse=True):
        if all(iou(box, k) < threshold for k in kept):
            kept.append(box)
    return kept


def filter_boxes(
    boxes: list[Box],
    image_shape: tuple[int, ...],
    min_area: float = 0.002,
    max_area: float = 0.6,
    max_aspect: float = 6.0,
) -> list[Box]:
    """Drop boxes that are too small, too large or too thin to be one packet.

    Areas are fractions of the image area.
    """
    h, w = image_shape[:2]
    total = float(h * w)
    kept = []
    for box in boxes:
        if box.width <= 1 or box.height <= 1:
            continue
        share = box.area / total
        aspect = max(box.width / box.height, box.height / box.width)
        if min_area <= share <= max_area and aspect <= max_aspect:
            kept.append(box)
    return kept


def remove_containers(boxes: list[Box], min_children: int = 2, cover: float = 0.8) -> list[Box]:
    """Drop boxes that mostly contain two or more other boxes (a whole row)."""
    result = []
    for box in boxes:
        children = sum(1 for other in boxes if other is not box and overlap_of(other, box) >= cover)
        if children < min_children:
            result.append(box)
    return result


def clean(boxes: list[Box], image_shape: tuple[int, ...], nms_threshold: float = 0.5) -> list[Box]:
    """Standard clean-up applied to every detector's raw output."""
    boxes = filter_boxes(boxes, image_shape)
    boxes = remove_containers(boxes)
    boxes = nms(boxes, nms_threshold)
    return sorted(boxes, key=lambda b: (round(b.y1 / 50), b.x1))  # reading order


def crop(image: np.ndarray, box: Box, pad: float = 0.04) -> np.ndarray:
    """Cut a box out of the image with a small margin, clamped to the edges."""
    h, w = image.shape[:2]
    px, py = box.width * pad, box.height * pad
    x1, y1 = max(0, int(box.x1 - px)), max(0, int(box.y1 - py))
    x2, y2 = min(w, int(box.x2 + px)), min(h, int(box.y2 + py))
    return image[y1:y2, x1:x2].copy()
