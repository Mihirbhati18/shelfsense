import pytest
from pydantic import ValidationError

from shelfsense.catalogue.barcodes import with_check_digit
from shelfsense.catalogue.io import load_catalogue, save_catalogue
from shelfsense.catalogue.models import PackType, Product, normalize_text

HEADER = "barcode,brand,product,variant,size,mrp,pack_type,units_per_pack\n"


def write(tmp_path, body):
    path = tmp_path / "catalogue.csv"
    path.write_text(HEADER + body, encoding="utf-8")
    return path


def test_sample_catalogue_loads_cleanly(sample_products):
    assert len(sample_products) == 16
    assert all(p.source == "sample" for p in sample_products)


def test_display_name_and_pack_label(sample_products):
    names = {p.display_name for p in sample_products}
    assert "Maggi Noodles Masala 70 g" in names
    assert "Maggi Noodles Masala 70 g (carton of 48)" in names
    assert "Britannia Good Day Cashew 4 x 50 g (multipack of 4)" in names


def test_normalize_text():
    assert normalize_text("  Parle-G  Biscuits! ") == "parle g biscuits"
    assert normalize_text(None) == ""


def test_barcode_is_normalised_and_checked():
    upca = "036000291452"
    assert Product(brand="X", product="Y", barcode=upca).barcode == "0" + upca
    with pytest.raises(ValidationError):
        Product(brand="X", product="Y", barcode="4006381333932")


def test_negative_mrp_rejected():
    with pytest.raises(ValidationError):
        Product(brand="X", product="Y", mrp=-1)


def test_same_size_written_differently_has_same_key():
    a = Product(brand="Amul", product="Butter", size="100 g")
    b = Product(brand="AMUL", product="butter", size="100gm")
    c = Product(brand="Amul", product="Butter", size="500 g")
    assert a.key == b.key
    assert a.key != c.key


def test_pack_types_are_separate_products():
    single = Product(brand="Maggi", product="Noodles", size="70 g")
    carton = Product(
        brand="Maggi", product="Noodles", size="70 g", pack_type="carton", units_per_pack=48
    )
    assert carton.pack_type is PackType.CARTON
    assert single.key != carton.key


def test_errors_and_duplicates_are_reported(tmp_path):
    good = with_check_digit("200000000001")
    path = write(
        tmp_path,
        f"{good},Maggi,Noodles,Masala,70 g,14,single,1\n"
        f"{good},Maggi,Noodles,Masala,70 g,14,single,1\n"  # same barcode
        ",maggi,noodles,masala,70gm,14,single,1\n"  # same product, no barcode
        "4006381333932,Bad,Barcode,,1 kg,,single,1\n"  # wrong check digit
        ",,Missing brand,,,,single,1\n",
    )
    report = load_catalogue(path)
    assert len(report.products) == 1
    assert [(d.row, d.first_row, d.reason) for d in report.duplicates] == [
        (2, 1, "barcode"),
        (3, 1, "name"),
    ]
    assert [e.row for e in report.errors] == [4, 5]
    assert "barcode" in report.errors[0].message
    assert not report.ok


def test_missing_required_column(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("barcode,product\n123,Thing\n", encoding="utf-8")
    with pytest.raises(ValueError, match="brand"):
        load_catalogue(path)


def test_save_and_reload_round_trip(tmp_path, sample_products):
    path = tmp_path / "out.csv"
    save_catalogue(sample_products, path)
    report = load_catalogue(path)
    assert report.ok
    assert [p.key for p in report.products] == [p.key for p in sample_products]


def test_display_name_does_not_repeat_the_brand():
    assert Product(brand="Parle", product="Parle-G Biscuits", size="70 g").display_name == (
        "Parle-G Biscuits 70 g"
    )
    assert Product(brand="Amul", product="Butter", size="100 g").display_name == "Amul Butter 100 g"
