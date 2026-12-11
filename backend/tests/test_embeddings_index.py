import numpy as np
import pytest

from shelfsense.recognition.embeddings import ClassicalEmbedder, l2_normalize
from shelfsense.recognition.index import ReferenceIndex, RefStatus

from .imaging import PRODUCTS, product_image, shelf_view


@pytest.fixture(scope="module")
def embedder():
    return ClassicalEmbedder()


def test_embeddings_are_unit_length(embedder):
    vectors = embedder.embed([product_image("surf"), product_image("dettol")])
    assert vectors.shape == (2, embedder.dim)
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1.0, atol=1e-5)
    assert embedder.embed([]).shape == (0, embedder.dim)


def test_grayscale_input_accepted(embedder):
    gray = product_image("surf")[:, :, 0]
    assert embedder.embed([gray]).shape == (1, embedder.dim)


def test_shelf_view_is_closer_to_its_own_product(embedder):
    names = list(PRODUCTS)
    refs = embedder.embed([product_image(n) for n in names])
    for name in names:
        query = embedder.embed([shelf_view(product_image(name))])[0]
        sims = refs @ query
        # Sizes of one brand look nearly identical in colour; the baseline only
        # has to put the right brand first. Keypoints separate the sizes.
        best = names[int(np.argmax(sims))]
        assert best.split("-")[0] == name.split("-")[0], (
            name,
            dict(zip(names, sims, strict=True)),
        )


@pytest.fixture()
def index(embedder):
    idx = ReferenceIndex(embedder.dim)
    for name in PRODUCTS:
        idx.add(name, embedder.embed([product_image(name)])[0], RefStatus.TRUSTED)
    return idx


def test_search_returns_one_hit_per_product(embedder, index):
    index.add("surf", embedder.embed([shelf_view(product_image("surf"))])[0])
    hits = index.search(embedder.embed([product_image("surf")])[0], top_k=10)
    keys = [h.product_key for h in hits]
    assert keys[0] == "surf"
    assert len(keys) == len(set(keys)) == len(PRODUCTS)
    assert hits[0].similarity == pytest.approx(1.0, abs=1e-5)
    assert [h.similarity for h in hits] == sorted((h.similarity for h in hits), reverse=True)


def test_quarantined_references_are_ignored(embedder, index):
    ref = index.references_for("dettol")[0]
    ref.status = RefStatus.QUARANTINED
    hits = index.search(embedder.embed([product_image("dettol")])[0], top_k=10)
    assert "dettol" not in [h.product_key for h in hits]


def test_empty_index_and_wrong_dimension(embedder):
    idx = ReferenceIndex(embedder.dim)
    assert idx.search(np.ones(embedder.dim)) == []
    with pytest.raises(ValueError):
        idx.add("x", np.ones(3))


def test_get_reference(index):
    first = index.references[0]
    assert index.get(first.ref_id) is first
    with pytest.raises(KeyError):
        index.get(9999)


def test_outlier_reference_is_flagged(embedder):
    idx = ReferenceIndex(embedder.dim)
    good = product_image("surf")
    for angle in (0, 5, -5):
        idx.add("surf", embedder.embed([shelf_view(good, angle=angle, light=1.0)])[0])
    wrong = idx.add("surf", embedder.embed([product_image("dettol")])[0])  # mislabelled crop
    assert idx.outliers("surf", min_similarity=0.8) == [wrong.ref_id]
    assert idx.outliers("dettol", min_similarity=0.8) == []  # too few references to judge


def test_save_and_load(tmp_path, index):
    index.references[0].confirmations = 3
    path = tmp_path / "refs.npz"
    index.save(path)
    loaded = ReferenceIndex.load(path)
    assert len(loaded) == len(index)
    assert loaded.references[0].confirmations == 3
    assert [r.status for r in loaded.references] == [r.status for r in index.references]
    query = l2_normalize(np.random.default_rng(0).random(index.dim))
    assert [h.product_key for h in loaded.search(query)] == [
        h.product_key for h in index.search(query)
    ]


def test_fusion_blends_similarities(embedder):
    from shelfsense.recognition.embeddings import FusionEmbedder

    fused = FusionEmbedder(embedder, embedder, weight=0.3)
    images = [product_image("surf"), product_image("dettol")]
    a, b = fused.embed(images)
    single = embedder.embed(images)
    assert fused.dim == 2 * embedder.dim
    # Fusing an embedder with itself keeps the same similarity.
    assert float(a @ b) == pytest.approx(float(single[0] @ single[1]), abs=1e-5)
    assert fused.embed([]).shape == (0, fused.dim)
    with pytest.raises(ValueError):
        FusionEmbedder(embedder, embedder, weight=1.5)


def test_explicit_reference_ids(embedder):
    idx = ReferenceIndex(embedder.dim)
    vector = embedder.embed([product_image("surf")])[0]
    assert idx.add("surf", vector, ref_id=42).ref_id == 42
    assert idx.get(42).product_key == "surf"
    with pytest.raises(ValueError):
        idx.add("surf", vector, ref_id=42)
