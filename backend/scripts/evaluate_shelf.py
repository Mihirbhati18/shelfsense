"""End-to-end shelf evaluation on composites built from real product photos.

References: each product's ``a_*`` image. Shelf items: its ``b_*`` image (a
different real photo), or an augmented view when only one photo exists.
Needs the vision extra (OWLv2 + CLIP).

    python scripts/evaluate_shelf.py ../data/images/eval --shelves 6 --per-shelf 10
"""

from __future__ import annotations

import argparse
import sys
import time
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from shelfsense.catalogue.io import load_catalogue  # noqa: E402
from shelfsense.catalogue.search import CatalogueIndex  # noqa: E402
from shelfsense.recognition.augment import shelf_augment  # noqa: E402
from shelfsense.recognition.clip_embedder import ClipEmbedder  # noqa: E402
from shelfsense.recognition.composite import compose_shelf, score_detection  # noqa: E402
from shelfsense.recognition.decision import Thresholds  # noqa: E402
from shelfsense.recognition.index import ReferenceIndex, RefStatus  # noqa: E402
from shelfsense.recognition.keypoints import KeypointVerifier  # noqa: E402
from shelfsense.recognition.ocr import RapidOcrReader, TextMatcher  # noqa: E402
from shelfsense.recognition.owl_detector import OwlDetector  # noqa: E402
from shelfsense.recognition.shelf import ShelfRecognizer  # noqa: E402


def read(path: Path) -> np.ndarray:
    return cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_COLOR)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset")
    parser.add_argument("--shelves", type=int, default=6)
    parser.add_argument("--per-shelf", type=int, default=10)
    parser.add_argument("--save", help="folder to save annotated shelves")
    parser.add_argument("--catalogue", help="CSV whose image_file is the folder; turns OCR on")
    args = parser.parse_args()

    reader = matcher = None
    if args.catalogue:
        products = load_catalogue(args.catalogue).products
        matcher = TextMatcher(CatalogueIndex(products), key_of=lambda p: p.image_file)
        reader = RapidOcrReader()

    refs, items = {}, {}
    for i, folder in enumerate(sorted(p for p in Path(args.dataset).iterdir() if p.is_dir())):
        files = sorted(folder.glob("*.jpg"))
        refs[folder.name] = read(files[0])
        spare = read(files[1]) if len(files) > 1 else shelf_augment(refs[folder.name], i)
        items[folder.name] = spare

    embedder = ClipEmbedder()
    index = ReferenceIndex(embedder.dim)
    for key, vector in zip(refs, embedder.embed(list(refs.values())), strict=True):
        index.add(key, vector, RefStatus.TRUSTED)
    recognizer = ShelfRecognizer(
        OwlDetector(),
        embedder,
        index,
        refs,
        KeypointVerifier("sift"),
        Thresholds(image_high=0.85, image_low=0.6),
        reader=reader,
        matcher=matcher,
    )

    rng = np.random.default_rng(0)
    keys = list(items)
    totals = Counter()
    levels = Counter()
    times = []
    for s in range(args.shelves):
        chosen = rng.choice(keys, size=min(args.per_shelf, len(keys)), replace=False)
        shelf = compose_shelf([(k, items[k]) for k in chosen], rng, per_row=5)
        recognizer.detector.detect(shelf.image) if s == 0 else None  # warm-up
        started = time.perf_counter()
        report = recognizer.recognize(shelf.image)
        times.append(time.perf_counter() - started)

        truth_boxes = [b for b, _ in shelf.truth]
        predicted = [i.box for i in report.items]
        strict, _ = score_detection(truth_boxes, predicted)
        score, matches = score_detection(truth_boxes, predicted, mode="inside")
        totals["truth"] += score.truth
        totals["detected"] += score.detected
        totals["found"] += score.matched
        totals["strict"] += strict.matched
        for ti, pi in matches:
            item = report.items[pi]
            correct = item.product_key == shelf.truth[ti][1]
            totals["correct"] += correct
            levels[(item.level.value, correct)] += 1
            # Red items keep their best guess as a one-tap "Is it ...?".
            right_guess = bool(item.options) and item.options[0] == shelf.truth[ti][1]
            totals["red_right_guess"] += item.level.value == "red" and right_guess

        if args.save:
            vis = shelf.image.copy()
            for item in report.items:
                b = item.box
                colour = {"green": (0, 200, 0), "yellow": (0, 200, 255), "red": (0, 0, 255)}
                cv2.rectangle(
                    vis, (int(b.x1), int(b.y1)), (int(b.x2), int(b.y2)), colour[item.level.value], 3
                )
                cv2.putText(
                    vis, (item.product_key or "?")[:16], (int(b.x1), int(b.y1) + 18),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2,
                )  # fmt: skip
            Path(args.save).mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(Path(args.save) / f"shelf_{s}.jpg"), vis)

    found, truth = totals["found"], totals["truth"]
    print(f"shelves {args.shelves}, packets {truth}")
    detected, strict = totals["detected"], totals["strict"]
    for name, hits in (("packet in tile", found), ("strict IoU 0.5", strict)):
        print(f"detection ({name}) recall {hits / truth:.1%}, precision {hits / detected:.1%}")
    print(f"recognised correctly (of all packets) {totals['correct'] / truth:.1%}")
    print(f"recognised correctly (of detected) {totals['correct'] / max(found, 1):.1%}")
    offered = totals["correct"] + totals["red_right_guess"]
    print(f"red, but the right guess offered as 'Is it ...?' {totals['red_right_guess']}")
    print(f"right product named or offered first (of all packets) {offered / truth:.1%}")
    for (level, correct), n in sorted(levels.items()):
        print(f"  {level:6} {'correct' if correct else 'wrong  '} {n}")
    print(f"time per shelf {np.mean(times):.2f} s (mean), {max(times):.2f} s (max)")


if __name__ == "__main__":
    main()
