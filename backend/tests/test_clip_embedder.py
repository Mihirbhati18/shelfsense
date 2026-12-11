"""Runs only where the vision extra and the CLIP weights are installed (not in CI)."""

import numpy as np
import pytest

pytest.importorskip("open_clip")
pytest.importorskip("torch")

from shelfsense.recognition.clip_embedder import ClipEmbedder  # noqa: E402

from .imaging import product_image, shelf_view  # noqa: E402


@pytest.fixture(scope="module")
def clip():
    try:
        return ClipEmbedder()
    except Exception as exc:  # weights not downloaded, offline, etc.
        pytest.skip(f"CLIP model unavailable: {exc}")


def test_image_vectors_are_unit_length(clip):
    vectors = clip.embed([product_image("surf"), shelf_view(product_image("dettol"))])
    assert vectors.shape == (2, clip.dim)
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1.0, atol=1e-4)
    assert clip.embed([]).shape == (0, clip.dim)


def test_shelf_view_closest_to_own_product(clip):
    refs = clip.embed([product_image(n) for n in ("surf", "dettol", "yippee")])
    query = clip.embed([shelf_view(product_image("dettol"))])[0]
    assert int(np.argmax(refs @ query)) == 1


def test_text_embedding_shares_the_space(clip):
    text = clip.embed_text(["a green bottle", "a blue box"])
    assert text.shape == (2, clip.dim)
    assert clip.embed_text([]).shape == (0, clip.dim)
