import pytest

from shelfsense.catalogue.search import CatalogueIndex, repair_ocr


@pytest.fixture(scope="module")
def index(sample_products):
    return CatalogueIndex(sample_products)


def top(index, text):
    results = index.search(text)
    assert results, f"no match for {text!r}"
    return results[0]


def test_repair_ocr_fixes_digits_inside_words_but_keeps_sizes():
    assert repair_ocr("MAGG1 ATTA 80g") == "maggi atta 80g"
    assert repair_ocr("D3TT0L 125ml") == "dettol 125ml"
    assert repair_ocr("Parle-G 70 g") == "parle g 70 g"


@pytest.mark.parametrize(
    "ocr_text, expected",
    [
        ("MAGG1 ATTA 80g", "Maggi Noodles Atta 80 g"),
        ("maggi masala 140g", "Maggi Noodles Masala 140 g"),
        ("MAGGI 2-MINUTE NOODLES MASALA 70 G", "Maggi Noodles Masala 70 g"),
        ("YiPPee magic masala", "Yippee Noodles Magic Masala 70 g"),
        ("Dettol antiseptic 250 ml", "Dettol Antiseptic Liquid Original 250 ml"),
        ("SURF EXCEL easy wash 1kg", "Surf Excel Detergent Powder Easy Wash 1 kg"),
        ("Amul butter 100g", "Amul Butter Pasteurised 100 g"),
    ],
)
def test_top_match(index, ocr_text, expected):
    assert top(index, ocr_text).product.display_name == expected


def test_size_separates_look_alike_variants(index):
    results = index.search("maggi masala 140g")
    names = [m.product.display_name for m in results]
    assert names[0] == "Maggi Noodles Masala 140 g"
    assert results[0].size_match is True
    wrong_size = next(m for m in results if m.product.display_name.endswith("Masala 70 g"))
    assert wrong_size.size_match is False
    assert wrong_size.score < results[0].score


def test_no_size_returns_all_sizes_as_suggestions(index):
    names = [m.product.display_name for m in index.search("Parle G biscuits")[:2]]
    assert set(names) == {
        "Parle Parle-G Biscuits Original 70 g",
        "Parle Parle-G Biscuits Original 250 g",
    }


def test_single_pack_preferred_unless_carton_mentioned(index):
    assert top(index, "maggi masala 70g").product.pack_type.value == "single"
    assert top(index, "maggi masala 70g carton").product.pack_type.value == "carton"


@pytest.mark.parametrize("text", ["", "70g", "zzqx plorf"])
def test_no_useful_words_returns_nothing(index, text):
    assert index.search(text) == []


def test_top_k_and_scores_sorted(index):
    results = index.search("maggi", top_k=3)
    assert len(results) == 3
    assert [m.score for m in results] == sorted((m.score for m in results), reverse=True)
    assert all(m.product.brand == "Maggi" for m in results)
