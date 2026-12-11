"""Shelf-style augmentation (domain randomisation).

Product images from the web are clean studio shots; phone photos on a shelf
are tilted, dim, yellow under tube lights, blurred and partly covered. These
transforms turn one clean image into many realistic "shelf views", used to
add extra references and to build evaluation queries when only one image of
a product exists.

Every transform is seeded, so the same seed always gives the same image.
"""

from __future__ import annotations

import cv2
import numpy as np


def _rotate_scale(img: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    h, w = img.shape[:2]
    angle = rng.uniform(-12, 12)
    scale = rng.uniform(0.8, 1.0)
    matrix = cv2.getRotationMatrix2D((w / 2, h / 2), angle, scale)
    border = tuple(int(c) for c in rng.integers(150, 230, 3))
    return cv2.warpAffine(img, matrix, (w, h), borderValue=border)


def _perspective(img: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    h, w = img.shape[:2]
    d = 0.08
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    jitter = rng.uniform(-d, d, (4, 2)) * [w, h]
    dst = np.float32(src + jitter)
    matrix = cv2.getPerspectiveTransform(src, dst)
    return cv2.warpPerspective(img, matrix, (w, h), borderMode=cv2.BORDER_REPLICATE)


def _lighting(img: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    out = img.astype(np.float32) * rng.uniform(0.55, 1.1)
    # Tube-light colour cast: warm (yellow) or cool (blue), in BGR order.
    cast = rng.choice([np.array([0.85, 1.0, 1.12]), np.array([1.12, 1.0, 0.9]), np.ones(3)])
    return np.clip(out * cast, 0, 255).astype(np.uint8)


def _blur(img: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    k = int(rng.choice([3, 5]))
    return cv2.GaussianBlur(img, (k, k), 0)


def _glare(img: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    h, w = img.shape[:2]
    mask = np.zeros((h, w), np.float32)
    centre = (int(rng.integers(0, w)), int(rng.integers(0, h)))
    cv2.circle(mask, centre, int(min(h, w) * rng.uniform(0.08, 0.2)), 1.0, -1)
    mask = cv2.GaussianBlur(mask, (0, 0), min(h, w) * 0.05)[..., None]
    return np.clip(img * (1 - mask) + 255 * mask, 0, 255).astype(np.uint8)


def _occlude(img: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    h, w = img.shape[:2]
    out = img.copy()
    cw, ch = int(w * rng.uniform(0.15, 0.3)), int(h * rng.uniform(0.15, 0.3))
    x = int(rng.choice([0, w - cw]))  # a neighbouring packet covers a side
    y = int(rng.integers(0, h - ch))
    out[y : y + ch, x : x + cw] = rng.integers(0, 255, 3)
    return out


_OPTIONAL = (_perspective, _blur, _glare, _occlude)


def shelf_augment(image: np.ndarray, seed: int) -> np.ndarray:
    """One realistic shelf view of ``image``; deterministic for a given seed."""
    rng = np.random.default_rng(seed)
    out = _rotate_scale(image, rng)
    out = _lighting(out, rng)
    for transform in _OPTIONAL:
        if rng.random() < 0.5:
            out = transform(out, rng)
    return out


def shelf_views(image: np.ndarray, n: int, seed: int = 0) -> list[np.ndarray]:
    return [shelf_augment(image, seed * 1000 + i) for i in range(n)]
