"""Generate a synthetic evaluation set: 15 brands x 2 sizes = 30 look-alike packets.

Each size pair shares colour and brand text and differs only in size text
and fine print pattern, which is the hard case for recognition. Real photos
replace this once collected; results on this set are labelled synthetic.

    python scripts/make_synthetic_eval.py ../data/processed/synthetic_eval
"""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.imaging import packet  # noqa: E402

BRANDS = [
    "MAGGI", "YIPPEE", "PARLE", "SURF", "DETTOL", "AMUL", "TATA", "AASHIRVAAD",
    "BRITANNIA", "HALDIRAM", "LIZOL", "COLGATE", "VIM", "LAYS", "KISSAN",
]  # fmt: skip
SIZES = [("70g", "140g"), ("200ml", "500ml"), ("1kg", "500g")]


def main(out: str) -> None:
    root = Path(out)
    rng = np.random.default_rng(42)
    for i, brand in enumerate(BRANDS):
        colour = tuple(int(c) for c in rng.integers(30, 230, 3))
        small, large = SIZES[i % len(SIZES)]
        for j, size in enumerate((small, large)):
            folder = root / f"{brand.lower()}-{size}"
            folder.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(folder / "front.png"), packet(colour, brand, size, seed=100 * i + j))
    print(f"wrote {len(BRANDS) * 2} products to {root}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "../data/processed/synthetic_eval")
