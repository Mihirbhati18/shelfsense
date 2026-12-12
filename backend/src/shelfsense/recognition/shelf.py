"""End-to-end shelf recognition: photo in, recognised and counted products out.

detect packets -> crop -> embed -> nearest references
-> exact-print re-rank (keypoints) -> decide green / yellow / red -> count
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

import numpy as np

from .decision import Level, Signals, Thresholds, _unique, decide
from .detection import Box, Detector, crop
from .embeddings import Embedder
from .index import ReferenceIndex
from .keypoints import KeypointVerifier


@dataclass
class ShelfItem:
    box: Box
    product_key: str | None
    level: Level
    similarity: float
    options: list[str]
    reasons: list[str]


@dataclass
class ShelfReport:
    items: list[ShelfItem] = field(default_factory=list)

    def counts(self, levels: tuple[Level, ...] = (Level.GREEN, Level.YELLOW)) -> dict[str, int]:
        """Visible packets per product, for items at the given levels."""
        return dict(
            Counter(i.product_key for i in self.items if i.product_key and i.level in levels)
        )

    def by_level(self) -> dict[str, int]:
        return dict(Counter(i.level.value for i in self.items))


class ShelfRecognizer:
    def __init__(
        self,
        detector: Detector,
        embedder: Embedder,
        index: ReferenceIndex,
        reference_images: dict[str, np.ndarray],
        verifier: KeypointVerifier | None = None,
        thresholds: Thresholds | None = None,
        rerank_top: int = 5,
        max_options: int = 3,
    ):
        self.detector = detector
        self.embedder = embedder
        self.index = index
        self.reference_images = reference_images
        self.verifier = verifier
        self.thresholds = thresholds or Thresholds()
        self.rerank_top = rerank_top
        self.max_options = max_options

    def recognize(self, image: np.ndarray) -> ShelfReport:
        boxes = self.detector.detect(image)
        if not boxes:
            return ShelfReport()
        crops = [crop(image, b) for b in boxes]
        vectors = self.embedder.embed(crops)

        report = ShelfReport()
        for box, piece, vector in zip(boxes, crops, vectors, strict=True):
            hits = self.index.search(vector, top_k=self.rerank_top)
            if not hits:
                report.items.append(ShelfItem(box, None, Level.RED, 0.0, [], ["no references"]))
                continue
            top = hits[0]
            keypoint_key, print_seen = None, False
            if self.verifier is not None:
                candidates = {
                    h.product_key: self.reference_images[h.product_key]
                    for h in hits
                    if h.product_key in self.reference_images
                }
                match = self.verifier.best_match(piece, candidates)
                keypoint_key = match.key
                print_seen = match.inliers >= self.verifier.min_inliers
            verdict = decide(
                Signals(
                    image_key=top.product_key,
                    image_similarity=top.similarity,
                    reference_status=top.status,
                    keypoint_key=keypoint_key,
                    print_seen=print_seen,
                ),
                self.thresholds,
            )
            options = verdict.options
            if verdict.level is Level.YELLOW:
                # A question needs real choices: add the next closest products.
                options = _unique([*options, *(h.product_key for h in hits)])[: self.max_options]
            report.items.append(
                ShelfItem(
                    box,
                    verdict.product_key,
                    verdict.level,
                    round(top.similarity, 3),
                    options,
                    verdict.reasons,
                )
            )
        return report
