"""How well does reading the label find the right product?

For every product folder, read the text on its photos with RapidOCR and
search the catalogue with it. Reports how often any text was read, top-1 and
top-3 accuracy, and time per photo.

    python scripts/evaluate_ocr.py ../data/images/eval ../data/eval_catalogue.csv
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from shelfsense.catalogue.io import load_catalogue  # noqa: E402
from shelfsense.catalogue.search import CatalogueIndex  # noqa: E402
from shelfsense.recognition.ocr import (  # noqa: E402
    RapidOcrReader,
    TextMatcher,
    label_text,
)


def read(path: Path) -> np.ndarray:
    return cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_COLOR)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset")
    parser.add_argument("catalogue")
    parser.add_argument("--show", action="store_true", help="print what was read")
    args = parser.parse_args()

    products = load_catalogue(args.catalogue).products
    index = CatalogueIndex(products)
    folder_of = {p.key: p.image_file for p in products}
    matcher = TextMatcher(index, key_of=lambda p: p.image_file)
    reader = RapidOcrReader()

    photos = [
        (folder.name, photo)
        for folder in sorted(p for p in Path(args.dataset).iterdir() if p.is_dir())
        for photo in sorted(folder.glob("*.jpg"))
    ]
    reader.read(read(photos[0][1]))  # warm-up: first call is slow

    any_text = top1 = top3 = decided = decided_right = 0
    times = []
    for truth, photo in photos:
        started = time.perf_counter()
        text = label_text(reader.read(read(photo)))
        times.append(time.perf_counter() - started)
        hits = [folder_of[m.product.key] for m in index.search(text, top_k=3)] if text else []
        any_text += bool(text)
        top1 += bool(hits) and hits[0] == truth
        top3 += truth in hits
        answer = matcher.match(text) if text else None
        decided += answer is not None
        decided_right += answer is not None and answer.key == truth
        if args.show:
            mark = "ok " if hits and hits[0] == truth else "-- "
            said = f"{answer.key} ({answer.via})" if answer else "undecided"
            print(f"{mark}{truth:22} {photo.name:11} -> {said} | {text[:70]}")

    n = len(photos)
    print(f"photos {n}")
    print(f"some text read {any_text / n:.1%}")
    print(f"right product first {top1 / n:.1%} ({top1}/{n}), in top 3 {top3 / n:.1%}")
    print(
        f"decided {decided / n:.1%} ({decided}/{n}); right when decided "
        f"{decided_right / max(decided, 1):.1%} ({decided_right}/{decided})"
    )
    print(f"time per photo {np.median(times) * 1000:.0f} ms median, {max(times) * 1000:.0f} ms max")


if __name__ == "__main__":
    main()
