import gzip
import json

from shelfsense.catalogue.barcodes import with_check_digit
from shelfsense.catalogue.off_import import ImportStats, import_dump, iter_products, to_product

INDIAN_CODE = with_check_digit("890000000001")
OTHER_CODE = with_check_digit("890000000002")


def record(**overrides):
    base = {
        "code": INDIAN_CODE,
        "product_name": "Masala Noodles",
        "brands": "Maggi, Nestle",
        "quantity": "70 g",
        "countries_tags": ["en:india"],
        "categories_tags": ["en:foods", "en:noodles", "en:instant-noodles"],
        "image_front_url": "https://images.example.org/front.jpg",
    }
    base.update(overrides)
    return base


def lines(*records):
    return [json.dumps(r) for r in records]


def test_to_product_maps_fields():
    product = to_product(record())
    assert product.barcode == INDIAN_CODE
    assert product.brand == "Maggi"
    assert product.product == "Masala Noodles"
    assert product.size == "70 g"
    assert product.category == "instant noodles"
    assert product.image_url.endswith("front.jpg")
    assert product.source == "openfoodfacts"


def test_english_name_preferred():
    product = to_product(record(product_name="मसाला नूडल्स", product_name_en="Masala Noodles"))
    assert product.product == "Masala Noodles"


def test_filters_country_fields_barcodes_and_duplicates():
    stats = ImportStats()
    data = lines(
        record(),
        record(code=OTHER_CODE, countries_tags=["en:france"]),
        record(code=OTHER_CODE, brands=""),
        record(code="8900000000019"),  # wrong check digit
        record(),  # same barcode again
        record(code="", product_name="Masala Noodles"),  # same name, no barcode
    )
    products = list(iter_products(["", *data], stats=stats))
    assert [p.barcode for p in products] == [INDIAN_CODE]
    assert stats == ImportStats(
        read=6, other_country=1, missing_fields=1, invalid_barcode=1, duplicates=2, kept=1
    )


def test_import_gzip_dump(tmp_path):
    path = tmp_path / "dump.jsonl.gz"
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        handle.write("\n".join(lines(record(), record(code=OTHER_CODE, quantity="140 g"))))
    products, stats = import_dump(path)
    assert stats.kept == 2
    assert {p.size for p in products} == {"70 g", "140 g"}
