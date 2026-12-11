"""Shelf composites: real product photos placed on a generated shelf.

Real shelf photos come without labels, so detection and end-to-end accuracy
cannot be measured on them directly. A composite pastes real product photos
in rows with known positions, which gives exact ground truth. It measures
detection on real packaging; it does not reproduce real shelf clutter, and
results are reported as composite results.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .detection import Box, iou, overlap_of


@dataclass
class Composite:
    image: np.ndarray
    truth: list[tuple[Box, str]]  # (where, which product)


def compose_shelf(
    products: list[tuple[str, np.ndarray]],
    rng: np.random.Generator,
    per_row: int = 5,
    item_height: int = 260,
    gap: int = 24,
) -> Composite:
    """Lay products out in rows on a wooden-coloured shelf with plank lines."""
    rows = [products[i : i + per_row] for i in range(0, len(products), per_row)]
    row_h = item_height + 2 * gap
    # Plan every item's size and x position first, then size the shelf to fit.
    placed_rows = []
    for row in rows:
        placed, x = [], gap
        for key, img in row:
            scale = item_height * rng.uniform(0.8, 1.0) / img.shape[0]
            size = (max(1, int(img.shape[1] * scale)), max(1, int(img.shape[0] * scale)))
            resized = cv2.resize(img, size)
            placed.append((key, resized, x))
            x += resized.shape[1] + gap + int(rng.integers(0, gap))
        placed_rows.append(placed)
    width = max(x + img.shape[1] for row in placed_rows for _, img, x in row) + gap
    shelf = np.zeros((row_h * len(rows), width, 3), np.uint8)
    shelf[:] = (int(rng.integers(40, 70)), int(rng.integers(80, 110)), int(rng.integers(120, 160)))
    truth: list[tuple[Box, str]] = []
    for r, placed in enumerate(placed_rows):
        base = (r + 1) * row_h - gap  # items stand on the plank
        cv2.rectangle(shelf, (0, base), (width, base + gap // 2), (30, 50, 80), -1)
        for key, img, x in placed:
            h, w = img.shape[:2]
            y = base - h
            shelf[y : y + h, x : x + w] = img
            truth.append((Box(x, y, x + w, y + h), key))
    return Composite(shelf, truth)


@dataclass
class DetectionScore:
    truth: int
    detected: int
    matched: int

    @property
    def recall(self) -> float:
        return self.matched / self.truth if self.truth else 0.0

    @property
    def precision(self) -> float:
        return self.matched / self.detected if self.detected else 0.0


def match_boxes(
    truth: list[Box], predicted: list[Box], threshold: float = 0.5
) -> list[tuple[int, int]]:
    """Greedy one-to-one matching by IoU: pairs of (truth index, predicted index)."""
    pairs = sorted(
        ((iou(t, p), ti, pi) for ti, t in enumerate(truth) for pi, p in enumerate(predicted)),
        reverse=True,
    )
    used_t, used_p, matches = set(), set(), []
    for score, ti, pi in pairs:
        if score < threshold:
            break
        if ti not in used_t and pi not in used_p:
            used_t.add(ti)
            used_p.add(pi)
            matches.append((ti, pi))
    return matches


def match_inside(
    truth: list[Box], predicted: list[Box], min_inside: float = 0.7, min_cover: float = 0.15
) -> list[tuple[int, int]]:
    """Packet-in-tile matching for composites.

    A composite's true box is the whole photo tile, background included, while
    a good detector boxes only the packet inside it. A prediction matches a tile
    when its centre is in the tile, at least ``min_inside`` of it lies in the
    tile, and it covers at least ``min_cover`` of the tile. One-to-one, largest
    prediction first.
    """
    used, matches = set(), []
    for ti, t in enumerate(truth):
        order = sorted(range(len(predicted)), key=lambda i: predicted[i].area, reverse=True)
        for pi in order:
            p = predicted[pi]
            cx, cy = (p.x1 + p.x2) / 2, (p.y1 + p.y2) / 2
            if (
                pi not in used
                and t.x1 <= cx <= t.x2
                and t.y1 <= cy <= t.y2
                and overlap_of(p, t) >= min_inside
                and p.area >= min_cover * t.area
            ):
                used.add(pi)
                matches.append((ti, pi))
                break
    return matches


def score_detection(
    truth: list[Box], predicted: list[Box], threshold: float = 0.5, mode: str = "iou"
):
    """Score with strict IoU matching (``"iou"``) or packet-in-tile (``"inside"``)."""
    if mode == "inside":
        matches = match_inside(truth, predicted)
    elif mode == "iou":
        matches = match_boxes(truth, predicted, threshold)
    else:
        raise ValueError(f"unknown mode {mode!r}")
    return DetectionScore(len(truth), len(predicted), len(matches)), matches
