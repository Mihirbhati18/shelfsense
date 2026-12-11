import pytest

from shelfsense.catalogue.search import CatalogueIndex
from shelfsense.recognition.embeddings import ClassicalEmbedder
from shelfsense.recognition.index import ReferenceIndex, RefStatus
from shelfsense.recognition.keypoints import KeypointVerifier
from shelfsense.recognition.teaching import Teacher, UnknownProduct

from .imaging import product_image, shelf_view


@pytest.fixture()
def setup(sample_products):
    catalogue = CatalogueIndex(sample_products)
    embedder = ClassicalEmbedder()
    teacher = Teacher(catalogue, embedder, ReferenceIndex(embedder.dim), promote_after=3)
    return teacher, sample_products


def test_barcode_teaching_creates_trusted_reference(setup):
    teacher, products = setup
    target = products[0]
    product, ref = teacher.teach_by_barcode(product_image("maggi-masala-70"), target.barcode)
    assert product.key == target.key
    assert ref.status is RefStatus.TRUSTED
    assert teacher.index.references_for(target.key) == [ref]


def test_barcode_errors(setup):
    teacher, _ = setup
    with pytest.raises(ValueError):
        teacher.teach_by_barcode(product_image("surf"), "4006381333932")  # bad check digit
    with pytest.raises(UnknownProduct):
        teacher.teach_by_barcode(product_image("surf"), "4006381333931")  # not in catalogue


def test_choice_teaching_starts_pending_and_is_promoted_after_confirmations(setup):
    teacher, products = setup
    ref = teacher.teach_by_choice(product_image("surf"), products[9].key)
    assert ref.status is RefStatus.PENDING
    teacher.confirm(ref.ref_id)
    assert ref.status is RefStatus.PENDING
    teacher.confirm(ref.ref_id)
    assert ref.status is RefStatus.TRUSTED
    assert ref.confirmations == 3


def test_choice_teaching_rejects_unknown_product(setup):
    teacher, _ = setup
    with pytest.raises(UnknownProduct):
        teacher.teach_by_choice(product_image("surf"), "not|a|product")


def test_master_image_check_promotes_only_on_match(setup):
    teacher, products = setup
    verifier = KeypointVerifier()
    crop = shelf_view(product_image("surf"))
    ref = teacher.teach_by_choice(crop, products[9].key)
    assert not teacher.check_against_master(ref.ref_id, crop, product_image("dettol"), verifier)
    assert ref.status is RefStatus.PENDING
    assert teacher.check_against_master(ref.ref_id, crop, product_image("surf"), verifier)
    assert ref.status is RefStatus.TRUSTED
    # Already trusted: stays trusted without re-checking.
    assert teacher.check_against_master(ref.ref_id, crop, product_image("dettol"), verifier)


def test_clean_up_quarantines_mislabelled_crop(setup):
    teacher, products = setup
    surf_key = products[9].key
    for angle in (0, 6, -6):
        teacher.teach_by_choice(shelf_view(product_image("surf"), angle=angle, light=1.0), surf_key)
    wrong = teacher.teach_by_choice(product_image("dettol"), surf_key)  # tapped the wrong item
    assert teacher.clean_up(min_similarity=0.8) == [wrong.ref_id]
    assert wrong.status is RefStatus.QUARANTINED
