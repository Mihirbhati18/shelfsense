import numpy as np
import pytest

from shelfsense.recognition.keypoints import KeypointVerifier

from .imaging import PRODUCTS, product_image, shelf_view

REFERENCES = {name: product_image(name) for name in PRODUCTS}


@pytest.fixture(scope="module", params=["orb", "sift"])
def verifier(request):
    return KeypointVerifier(request.param)


def test_same_print_matches_despite_angle_scale_and_light(verifier):
    crop = shelf_view(product_image("surf"), angle=10, scale=0.85, light=0.7)
    result = verifier.verify(crop, product_image("surf"))
    assert result.matched
    assert result.inlier_ratio > 0.5


def test_different_brand_does_not_match(verifier):
    result = verifier.verify(shelf_view(product_image("surf")), product_image("dettol"))
    assert not result.matched


@pytest.mark.parametrize("name", list(PRODUCTS))
def test_best_match_picks_exact_variant(verifier, name):
    best = verifier.best_match(shelf_view(product_image(name)), REFERENCES)
    assert best.key == name, best
    assert best.margin >= verifier.min_margin


def test_look_alike_sizes_are_separated_only_by_comparison(verifier):
    crop = shelf_view(product_image("maggi-masala-70"))
    wrong_size = verifier.verify(crop, product_image("maggi-masala-140"))
    right_size = verifier.verify(crop, product_image("maggi-masala-70"))
    # Shared brand print gives the wrong size many inliers too ...
    assert wrong_size.inliers > verifier.min_inliers
    # ... but the right size wins by a clear margin.
    assert right_size.inliers >= verifier.min_margin * wrong_size.inliers


def test_unclear_winner_returns_none(verifier):
    crop = shelf_view(product_image("maggi-masala-70"))
    twins = {"a": product_image("maggi-masala-70"), "b": product_image("maggi-masala-70")}
    best = verifier.best_match(crop, twins)
    assert best.key is None
    assert best.inliers > 0


def test_blank_images_and_empty_candidates(verifier):
    blank = np.full((200, 150, 3), 128, dtype=np.uint8)
    assert not verifier.verify(blank, product_image("surf")).matched
    assert verifier.verify(blank, blank).inliers == 0
    assert verifier.best_match(blank, {}).key is None


def test_unknown_method():
    with pytest.raises(ValueError):
        KeypointVerifier("surf")
