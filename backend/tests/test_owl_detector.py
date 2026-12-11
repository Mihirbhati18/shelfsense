"""Runs only where the vision extra, OWLv2 weights and the local real-photo set exist.

Generated test cards are not used here: like CLIP, OWLv2 does not see flat
drawn cards as products (it returns no boxes for them), so only real product
photos make a meaningful check. CI skips this file.
"""

from pathlib import Path

import cv2
import numpy as np
import pytest

pytest.importorskip("transformers")
pytest.importorskip("torch")

from shelfsense.recognition.composite import compose_shelf, score_detection  # noqa: E402
from shelfsense.recognition.owl_detector import OwlDetector  # noqa: E402

EVAL = Path(__file__).resolve().parents[2] / "data" / "images" / "eval"


@pytest.fixture(scope="module")
def owl():
    try:
        return OwlDetector()
    except Exception as exc:  # weights not downloaded, offline, etc.
        pytest.skip(f"OWLv2 unavailable: {exc}")


@pytest.fixture(scope="module")
def real_photos():
    folders = sorted(p for p in EVAL.iterdir() if p.is_dir()) if EVAL.exists() else []
    if len(folders) < 10:
        pytest.skip("local real-photo set (data/images/eval) not present")
    photos = []
    for folder in folders[:10]:
        path = sorted(folder.glob("*.jpg"))[0]
        photos.append((folder.name, cv2.imdecode(np.fromfile(str(path), np.uint8), 1)))
    return photos


def test_finds_real_packets_on_a_shelf(owl, real_photos):
    shelf = compose_shelf(real_photos, np.random.default_rng(1), per_row=5)
    boxes = owl.detect(shelf.image)
    score, _ = score_detection([b for b, _ in shelf.truth], boxes, mode="inside")
    assert score.recall >= 0.9
    assert all(0 <= b.score <= 1 for b in boxes)


def test_empty_shelf_has_few_detections(owl):
    blank = np.full((400, 800, 3), (60, 90, 130), np.uint8)
    assert len(owl.detect(blank)) <= 1
