"""Synthetic product images for tests.

Each "packet" is a coloured card with a brand word, a size word and a seeded
pattern of shapes, so different products have different colours and
different fine detail, like real packaging.
"""

from __future__ import annotations

import cv2
import numpy as np


def packet(
    colour: tuple[int, int, int], brand: str, size: str, seed: int, shape=(240, 160)
) -> np.ndarray:
    h, w = shape
    rng = np.random.default_rng(seed)
    img = np.full((h, w, 3), colour, dtype=np.uint8)
    for _ in range(14):
        centre = (int(rng.integers(10, w - 10)), int(rng.integers(60, h - 50)))
        radius = int(rng.integers(5, 22))
        tone = tuple(int(c) for c in rng.integers(0, 255, 3))
        if rng.random() < 0.5:
            cv2.circle(img, centre, radius, tone, -1)
        else:
            cv2.rectangle(img, centre, (centre[0] + radius, centre[1] + radius // 2), tone, -1)
    cv2.putText(img, brand, (8, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (20, 20, 200), 3)
    cv2.putText(img, size, (8, h - 15), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (30, 30, 30), 2)
    return img


def shelf_view(image: np.ndarray, angle: float = 8, scale: float = 0.9, light: float = 0.8):
    """Same packet as a phone would see it on a shelf: rotated, smaller, dimmer."""
    h, w = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((w / 2, h / 2), angle, scale)
    warped = cv2.warpAffine(image, matrix, (w, h), borderValue=(200, 200, 200))
    return np.clip(warped.astype(np.float32) * light, 0, 255).astype(np.uint8)


# Five catalogue products; the two Maggi Masala sizes share colour and brand.
PRODUCTS = {
    "maggi-masala-70": ((0, 200, 255), "MAGGI", "70g", 1),
    "maggi-masala-140": ((0, 200, 255), "MAGGI", "140g", 2),
    "yippee": ((40, 40, 220), "YIPPEE", "70g", 3),
    "surf": ((220, 120, 30), "SURF", "1kg", 4),
    "dettol": ((60, 160, 60), "DETTOL", "125ml", 5),
}


def product_image(name: str) -> np.ndarray:
    colour, brand, size, seed = PRODUCTS[name]
    return packet(colour, brand, size, seed)
