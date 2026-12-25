"""End-to-end shelf recognition: photo in, recognised and counted products out.

detect packets -> crop -> embed -> nearest references
-> exact-print re-rank (keypoints) -> read the label (OCR, optional)
-> decide green / yellow / red -> count
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

import numpy as np

from .decision import Level, Signals, Thresholds, _unique, decide
from .detection import Box, Detector, crop
from .embeddings import Embedder
from .index import Hit, ReferenceIndex, RefStatus
from .keypoints import KeypointVerifier
from .ocr import TextMatch, TextMatcher, TextReader, label_text, words_by_box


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
        reader: TextReader | None = None,
        matcher: TextMatcher | None = None,
    ):
        self.detector = detector
        self.embedder = embedder
        self.index = index
        self.reference_images = reference_images
        self.verifier = verifier
        self.thresholds = thresholds or Thresholds()
        self.rerank_top = rerank_top
        self.max_options = max_options
        self.reader = reader
        self.matcher = matcher

    def _read_labels(
        self, image: np.ndarray, boxes: list[Box]
    ) -> list[tuple[TextMatch | None, list[str]]]:
        """For each box: the product its label names, or products it may be."""
        if self.reader is None or self.matcher is None:
            return [(None, [])] * len(boxes)
        read = []
        for words in words_by_box(self.reader.read(image), boxes):
            text = label_text(words)
            match = self.matcher.match(text) if text else None
            read.append((match, self.matcher.suggest(text) if text and match is None else []))
        return read

    def _standing(self, hit: Hit) -> RefStatus:
        """A newer reference on probation must not hide a trusted one that also matches."""
        if hit.trusted_similarity >= self.thresholds.image_high:
            return RefStatus.TRUSTED
        return hit.status

    def recognize(self, image: np.ndarray) -> ShelfReport:
        boxes = self.detector.detect(image)
        if not boxes:
            return ShelfReport()
        crops = [crop(image, b) for b in boxes]
        vectors = self.embedder.embed(crops)
        labels = self._read_labels(image, boxes)

        report = ShelfReport()
        for box, piece, vector, (label, maybe) in zip(boxes, crops, vectors, labels, strict=True):
            hits = self.index.search(vector, top_k=self.rerank_top)
            if not hits and label is None:
                why = ["label fits several products"] if maybe else ["no references"]
                report.items.append(ShelfItem(box, None, Level.RED, 0.0, maybe, why))
                continue
            top = hits[0] if hits else None
            keypoint_key, print_seen = None, False
            if self.verifier is not None and hits:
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
                    image_key=top.product_key if top else None,
                    image_similarity=top.similarity if top else 0.0,
                    reference_status=self._standing(top) if top else None,
                    keypoint_key=keypoint_key,
                    print_seen=print_seen,
                    text_key=label.key if label and label.via == "name" else None,
                    text_score=label.score if label else 0.0,
                    barcode_key=label.key if label and label.via == "barcode" else None,
                ),
                self.thresholds,
            )
            options = verdict.options
            if verdict.level is Level.YELLOW:
                # A question needs real choices: add the next closest products.
                options = _unique([*options, *(h.product_key for h in hits)])[: self.max_options]
            elif verdict.level is Level.RED:
                # Words on the pack say more than a weak likeness.
                options = maybe or options
            report.items.append(
                ShelfItem(
                    box,
                    verdict.product_key,
                    verdict.level,
                    round(top.similarity, 3) if top else 0.0,
                    options,
                    verdict.reasons,
                )
            )
        return report
