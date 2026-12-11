"""Image embeddings: turn a product crop into a unit-length vector.

Two crops of the same product should produce vectors with high cosine
similarity. ``Embedder`` is the interface; the recognition pipeline does not
care which model sits behind it.

``ClassicalEmbedder`` is a fast, dependency-light baseline (colour histogram
plus a small edge map). It runs in CI and gives the learned model (CLIP, added
as an optional extra) something to be measured against.
"""

from __future__ import annotations

from typing import Protocol

import cv2
import numpy as np


class Embedder(Protocol):
    dim: int

    def embed(self, images: list[np.ndarray]) -> np.ndarray:
        """Return an (n, dim) float32 array of L2-normalised vectors."""
        ...


def l2_normalize(vectors: np.ndarray) -> np.ndarray:
    vectors = np.asarray(vectors, dtype=np.float32)
    norms = np.linalg.norm(vectors, axis=-1, keepdims=True)
    return vectors / np.maximum(norms, 1e-12)


class ClassicalEmbedder:
    """HSV colour histogram + downsampled edge map, concatenated and normalised.

    Colour separates most brands (yellow Maggi vs red Yippee); the edge map adds
    coarse layout. Lighting changes mostly move V (brightness), so it gets few
    bins.
    """

    def __init__(self, hue_bins: int = 24, sat_bins: int = 8, val_bins: int = 4, grid: int = 8):
        self.bins = (hue_bins, sat_bins, val_bins)
        self.grid = grid
        self.dim = hue_bins * sat_bins * val_bins + grid * grid

    def _one(self, image: np.ndarray) -> np.ndarray:
        if image.ndim == 2:
            image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
        resized = cv2.resize(image, (128, 128), interpolation=cv2.INTER_AREA)
        hsv = cv2.cvtColor(resized, cv2.COLOR_BGR2HSV)
        hist = cv2.calcHist([hsv], [0, 1, 2], None, list(self.bins), [0, 180, 0, 256, 0, 256])
        hist = np.sqrt(hist.flatten())  # Hellinger: tames dominant colours
        hist /= max(np.linalg.norm(hist), 1e-12)

        gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, 50, 150).astype(np.float32)
        layout = cv2.resize(edges, (self.grid, self.grid), interpolation=cv2.INTER_AREA).flatten()
        layout /= max(np.linalg.norm(layout), 1e-12)

        return np.concatenate([hist, 0.5 * layout])

    def embed(self, images: list[np.ndarray]) -> np.ndarray:
        if not images:
            return np.zeros((0, self.dim), dtype=np.float32)
        return l2_normalize(np.stack([self._one(img) for img in images]))


class FusionEmbedder:
    """Late feature fusion: weighted concatenation of two embedders.

    Cosine similarity of the fused vector is a weighted blend of the two
    similarities, so colour cues (classical) and learned cues (CLIP) can both
    vote. ``weight`` is the share given to the first embedder.
    """

    def __init__(self, first: Embedder, second: Embedder, weight: float = 0.5):
        if not 0.0 <= weight <= 1.0:
            raise ValueError("weight must be between 0 and 1")
        self.first, self.second, self.weight = first, second, weight
        self.dim = first.dim + second.dim

    def embed(self, images: list[np.ndarray]) -> np.ndarray:
        if not images:
            return np.zeros((0, self.dim), dtype=np.float32)
        a = np.sqrt(self.weight) * self.first.embed(images)
        b = np.sqrt(1.0 - self.weight) * self.second.embed(images)
        return l2_normalize(np.hstack([a, b]))
