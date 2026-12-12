import numpy as np
import pytest

from shelfsense.recognition.composite import compose_shelf, match_boxes, score_detection
from shelfsense.recognition.decision import Level, Thresholds
from shelfsense.recognition.detection import Box
from shelfsense.recognition.embeddings import ClassicalEmbedder
from shelfsense.recognition.index import ReferenceIndex, RefStatus
from shelfsense.recognition.keypoints import KeypointVerifier
from shelfsense.recognition.shelf import ShelfRecognizer

from .imaging import PRODUCTS, product_image, shelf_view


class TruthDetector:
    """Stands in for a model: returns the composite's true boxes."""

    def __init__(self, boxes):
        self.boxes = boxes

    def detect(self, image):
        return list(self.boxes)


@pytest.fixture()
def composite():
    rng = np.random.default_rng(3)
    items = [(name, shelf_view(product_image(name), angle=4)) for name in PRODUCTS]
    items += [("surf", shelf_view(product_image("surf"), angle=-4))]
    return compose_shelf(items, rng, per_row=3)


def test_composite_layout(composite):
    assert len(composite.truth) == 6
    h, w = composite.image.shape[:2]
    for box, _ in composite.truth:
        assert 0 <= box.x1 < box.x2 <= w and 0 <= box.y1 < box.y2 <= h
    rows = {round(b.y2) for b, _ in composite.truth}
    assert len(rows) == 2  # items stand on two shelf planks


def test_box_matching_and_scores():
    truth = [Box(0, 0, 10, 10), Box(20, 0, 30, 10)]
    predicted = [Box(1, 1, 10, 10), Box(50, 50, 60, 60)]
    assert match_boxes(truth, predicted) == [(0, 0)]
    score, _ = score_detection(truth, predicted)
    assert (score.recall, score.precision) == (0.5, 0.5)
    empty, _ = score_detection([], [])
    assert (empty.recall, empty.precision) == (0.0, 0.0)


@pytest.fixture()
def recognizer_factory():
    embedder = ClassicalEmbedder()

    def make(boxes, with_keypoints=True):
        index = ReferenceIndex(embedder.dim)
        refs = {}
        for name in PRODUCTS:
            refs[name] = product_image(name)
            index.add(name, embedder.embed([refs[name]])[0], RefStatus.TRUSTED)
        return ShelfRecognizer(
            TruthDetector(boxes),
            embedder,
            index,
            refs,
            KeypointVerifier() if with_keypoints else None,
            Thresholds(image_high=0.8, image_low=0.5),
        )

    return make


def test_end_to_end_recognises_and_counts(composite, recognizer_factory):
    truth_boxes = [b for b, _ in composite.truth]
    report = recognizer_factory(truth_boxes).recognize(composite.image)
    predicted = [i.product_key for i in report.items]
    expected = [k for _, k in composite.truth]
    assert predicted == expected
    assert report.counts()["surf"] == 2
    assert sum(report.by_level().values()) == 6
    assert all(i.level is not Level.RED for i in report.items)


def test_without_keypoints_sizes_need_confirmation(composite, recognizer_factory):
    report = recognizer_factory([b for b, _ in composite.truth], False).recognize(composite.image)
    # Picture alone is never enough for green.
    assert all(i.level is not Level.GREEN for i in report.items)


def test_no_detections_and_empty_index(composite):
    embedder = ClassicalEmbedder()
    empty = ShelfRecognizer(TruthDetector([]), embedder, ReferenceIndex(embedder.dim), {})
    assert empty.recognize(composite.image).items == []
    no_refs = ShelfRecognizer(
        TruthDetector([composite.truth[0][0]]), embedder, ReferenceIndex(embedder.dim), {}
    )
    report = no_refs.recognize(composite.image)
    assert report.items[0].level is Level.RED
    assert report.counts() == {}


def test_wide_items_with_random_gaps_always_fit():
    wide = np.full((100, 180, 3), 200, np.uint8)  # wider than tall, like a biscuit pack
    for seed in range(20):
        shelf = compose_shelf([(str(i), wide) for i in range(10)], np.random.default_rng(seed))
        assert len(shelf.truth) == 10
        w = shelf.image.shape[1]
        assert all(box.x2 <= w for box, _ in shelf.truth)


def test_packet_in_tile_matching():
    tile = Box(0, 0, 200, 300)
    packet = Box(40, 60, 160, 290)  # tight box on the packet inside the photo tile
    logo = Box(80, 100, 100, 120)  # too small to count as the packet
    outside = Box(150, 0, 400, 300)  # mostly outside the tile
    strict, _ = score_detection([tile], [packet])
    assert strict.matched == 0  # IoU 0.46: a strict scorer calls a good box a miss
    inside, matches = score_detection([tile], [logo, packet, outside], mode="inside")
    assert matches == [(0, 1)]
    assert (inside.recall, inside.precision) == (1.0, 1 / 3)
    with pytest.raises(ValueError):
        score_detection([tile], [packet], mode="area")


def test_questions_offer_real_choices(composite, recognizer_factory):
    report = recognizer_factory([b for b, _ in composite.truth]).recognize(composite.image)
    questions = [i for i in report.items if i.level is Level.YELLOW]
    assert questions
    for item in questions:
        assert item.options[0] == item.product_key  # the best guess comes first
        assert 2 <= len(item.options) <= 3
        assert len(set(item.options)) == len(item.options)


def test_without_keypoints_weak_matches_are_not_guessed(composite, recognizer_factory):
    report = recognizer_factory([b for b, _ in composite.truth], False).recognize(composite.image)
    for item in report.items:
        if item.level is Level.RED:
            assert item.product_key is None
            assert len(item.options) <= 1  # the guess, kept for teaching
