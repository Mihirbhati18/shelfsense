import cv2
import numpy as np
import pytest

from shelfsense.cli import main
from shelfsense.recognition.augment import shelf_augment, shelf_views
from shelfsense.recognition.embeddings import ClassicalEmbedder
from shelfsense.recognition.evaluate import evaluate, load_dataset
from shelfsense.recognition.keypoints import KeypointVerifier

from .imaging import PRODUCTS, product_image, shelf_view


def test_augment_is_deterministic_and_keeps_shape():
    img = product_image("surf")
    a, b = shelf_augment(img, 7), shelf_augment(img, 7)
    assert a.shape == img.shape and a.dtype == np.uint8
    assert np.array_equal(a, b)
    assert not np.array_equal(a, shelf_augment(img, 8))
    assert len(shelf_views(img, 4)) == 4


@pytest.fixture()
def dataset_dir(tmp_path):
    """Two products with a real second image, three with only one image."""
    for i, name in enumerate(PRODUCTS):
        folder = tmp_path / name
        folder.mkdir()
        cv2.imwrite(str(folder / "a_front.png"), product_image(name))
        if i < 2:
            cv2.imwrite(str(folder / "b_shelf.png"), shelf_view(product_image(name)))
    (tmp_path / "empty-product").mkdir()
    (tmp_path / "notes.txt").write_text("not a folder")
    return tmp_path


def test_load_dataset_splits_and_labels_augmented(dataset_dir):
    data = load_dataset(dataset_dir, refs_per_product=1, augmented_queries=2)
    assert set(data.references) == set(PRODUCTS)  # empty folder skipped
    assert len(data.queries) == 2 * 1 + 3 * 2
    assert data.augmented_count == 6


def test_evaluate_reports_accuracy(dataset_dir):
    data = load_dataset(dataset_dir, augmented_queries=3)
    report = evaluate(data, ClassicalEmbedder(), KeypointVerifier())
    assert report.products == 5
    assert report.queries == 2 + 9
    image = report.methods["image"]
    assert 0.0 <= image.top1 <= image.top3 <= 1.0
    # Exact-print re-ranking must not be worse than the picture alone here.
    assert report.methods["image+keypoints"].top1 >= image.top1
    table = report.table()
    assert "| image |" in table and "augmented" in table


def test_evaluate_without_keypoints(dataset_dir):
    report = evaluate(load_dataset(dataset_dir), ClassicalEmbedder())
    assert list(report.methods) == ["image"]


def test_cli_evaluate(dataset_dir, capsys):
    assert main(["evaluate", str(dataset_dir), "--augmented", "1"]) == 0
    out = capsys.readouterr().out
    assert "## baseline" in out and "image+keypoints" in out


def test_cli_evaluate_empty(tmp_path, capsys):
    assert main(["evaluate", str(tmp_path), "--no-keypoints"]) == 1
    assert "no images" in capsys.readouterr().out
