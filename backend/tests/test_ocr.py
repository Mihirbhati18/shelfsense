import sys

import numpy as np
import pytest

from shelfsense.catalogue.models import Product
from shelfsense.catalogue.search import CatalogueIndex
from shelfsense.recognition.decision import Level
from shelfsense.recognition.detection import Box
from shelfsense.recognition.embeddings import ClassicalEmbedder
from shelfsense.recognition.index import ReferenceIndex, RefStatus
from shelfsense.recognition.ocr import (
    MAX_SIDE,
    RapidOcrReader,
    TextMatcher,
    Word,
    label_text,
    reading_scale,
    words_by_box,
)
from shelfsense.recognition.shelf import ShelfRecognizer

from .imaging import product_image

BARCODE = "8901764032905"
PRODUCTS = [
    Product(brand="Robin", product="Starch", size="200 g"),
    Product(brand="Robin", product="Stysel", size="200 g"),
    Product(brand="Sprite", product="Sprite", size="250 ml"),
    Product(brand="Sprite", product="Sprite", size="600 ml"),
    Product(brand="Thums Up", product="Thums Up", size="250 ml", barcode=BARCODE),
]


def word(text, x=0.0, y=0.0, confidence=0.9):
    return Word(text, confidence, x, y, x + 20, y + 10)


@pytest.fixture()
def matcher():
    return TextMatcher(CatalogueIndex(PRODUCTS), key_of=lambda p: f"{p.product} {p.size}")


class FakeReader:
    def __init__(self, words):
        self.words = words
        self.calls = 0

    def read(self, image):
        self.calls += 1
        return self.words


def test_label_text_reads_in_order_and_drops_noise():
    words = [
        word("200 g", 0, 40),
        word("Stysel", 30, 1),
        word("Robin", 0, 0),
        word("blur", 0, 80, confidence=0.1),
        word("\u5e97\u94fa", 60, 0),  # characters some models emit for decorative type
    ]
    assert label_text(words) == "Robin Stysel 200 g"
    assert label_text([]) == ""


def test_reading_scale_enlarges_small_and_shrinks_large_photos():
    assert reading_scale(600, 1000) == 1.5
    assert reading_scale(3000, 4000) == MAX_SIDE / 4000
    assert reading_scale(1000, MAX_SIDE) == 1.0


def test_words_go_to_the_smallest_box_around_them():
    boxes = [Box(0, 0, 100, 100), Box(0, 0, 50, 50), Box(200, 0, 300, 100)]
    shared = words_by_box([word("a", 10, 10), word("b", 70, 70), word("c", 150, 10)], boxes)
    assert [[w.text for w in ws] for ws in shared] == [["b"], ["a"], []]


def test_words_tell_look_alike_variants_apart(matcher):
    match = matcher.match("Robin Stysel 200 g")
    assert (match.key, match.via) == ("Stysel 200 g", "name")


def test_text_that_fits_several_sizes_decides_nothing(matcher):
    assert matcher.match("Sprite") is None
    assert matcher.match("Sprite 600 ml").key == "Sprite 600 ml"
    assert matcher.match("something else entirely") is None


def test_printed_barcode_number_is_exact(matcher):
    match = matcher.match("8 901764 032905")
    assert (match.key, match.score, match.via) == ("Thums Up 250 ml", 100.0, "barcode")
    assert matcher.match("8901764032906") is None  # wrong check digit


def make_recognizer(reader, matcher, taught=True):
    embedder = ClassicalEmbedder()
    index, refs = ReferenceIndex(embedder.dim), {}
    if taught:
        refs["Starch 200 g"] = product_image("surf")
        index.add("Starch 200 g", embedder.embed([refs["Starch 200 g"]])[0], RefStatus.TRUSTED)

    class Whole:
        def detect(self, image):
            h, w = image.shape[:2]
            return [Box(0, 0, w / 2, h), Box(w / 2, 0, w, h)]

    return ShelfRecognizer(Whole(), embedder, index, refs, reader=reader, matcher=matcher)


def test_different_words_stop_a_confident_look_alike(matcher):
    pack = product_image("surf")
    shelf = np.hstack([pack, pack])
    right = pack.shape[1]
    reader = FakeReader(
        [word("Robin Starch 200 g", 5, 5), word("Robin Stysel 200 g", right + 5, 5)]
    )
    same, other = make_recognizer(reader, matcher).recognize(shelf).items
    assert (same.level, same.product_key) == (Level.GREEN, "Starch 200 g")
    assert (other.level, other.product_key) == (Level.YELLOW, "Stysel 200 g")
    assert "Starch 200 g" in other.options
    assert reader.calls == 1  # the shelf is read once, not once per packet


def test_label_suggests_a_product_in_a_shop_with_nothing_taught(matcher):
    pack = product_image("surf")
    reader = FakeReader([word("Robin Stysel 200 g", 5, 5)])
    recognizer = make_recognizer(reader, matcher, taught=False)
    first, second = recognizer.recognize(np.hstack([pack, pack])).items
    assert (first.level, first.product_key) == (Level.YELLOW, "Stysel 200 g")
    assert (second.level, second.reasons) == (Level.RED, ["no references"])


def test_rapidocr_words_are_scaled_back_to_the_photo(monkeypatch):
    class Engine:
        def __call__(self, image, use_cls):
            assert image.shape[:2] == (150, 300)  # enlarged 1.5x
            assert use_cls is False
            return [[[[15, 30], [45, 30], [45, 60], [15, 60]], "Maggi", 0.9]], None

    monkeypatch.setitem(
        sys.modules, "rapidocr_onnxruntime", type("M", (), {"RapidOCR": lambda: Engine()})
    )
    found = RapidOcrReader().read(np.zeros((100, 200, 3), np.uint8))
    assert found == [Word("Maggi", 0.9, 10, 20, 30, 40)]


LONG_LIST = [
    Product(brand="Britannia", product="Marie Gold", size="64 g"),
    Product(brand="Britannia", product="Vita Marie Gold", size="150 g"),
    Product(brand="Sprite", product="Sprite", size="250 ml"),
    Product(brand="Sprite", product="Sprite", size="600 ml"),
    Product(brand="Bikaji", product="Aloo Bhujia", size="200 g"),
    Product(brand="Bikaji", product="Aloo Bhujia Sev", size="42 g"),
]


def long_matcher(*own):
    return TextMatcher(
        CatalogueIndex(LONG_LIST), key_of=lambda p: p.display_name, own=frozenset(own)
    )


def test_the_name_that_explains_more_of_the_words_wins():
    assert (
        long_matcher().match("BRITANNIA VITA MARIE GOLD").key == "Britannia Vita Marie Gold 150 g"
    )
    assert long_matcher().match("BRITANNIA MARIE GOLD 64 g").key == "Britannia Marie Gold 64 g"


def test_a_product_the_shop_has_wins_a_close_call():
    text = "Bikaji Bhujia Aloo"
    assert long_matcher().match(text) is None
    assert long_matcher("Bikaji Aloo Bhujia 200 g").match(text).key == "Bikaji Aloo Bhujia 200 g"


def test_having_one_size_does_not_prove_the_size():
    matcher = long_matcher("Sprite 600 ml")
    assert matcher.match("Sprite") is None
    assert matcher.suggest("Sprite") == ["Sprite 600 ml", "Sprite 250 ml"]  # its own first
    assert matcher.suggest("nothing like it") == []
