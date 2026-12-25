"""Reading lists exported from billing software."""

import pytest

from shelfsense.catalogue import shop_import
from shelfsense.catalogue.shop_import import read_shop_list

MARG = """Item Name,Company,Packing,Batch,M.R.P.,Closing Stock
DOLO 650 TAB,Micro Labs,15 TAB,A1,"33.76",40
DOLO 650 TAB,Micro Labs,15 TAB,B7,33.76,25
ORS Orange,Cipla,200 ml,C3,"1,035.00",12
"""


def test_medical_export_joins_batches_and_adds_their_stock():
    found = read_shop_list(MARG.encode())
    assert [p.display_name for p in found.products] == [
        "Micro Labs DOLO 650 TAB 15 pcs",
        "Cipla ORS Orange 200 ml",
    ]
    assert list(found.stock.values()) == [65, 12]
    assert found.products[1].mrp == 1035
    assert found.columns == {
        "brand": "Company", "product": "Item Name", "size": "Packing",
        "mrp": "M.R.P.", "stock": "Closing Stock",
    }  # fmt: skip
    assert found.errors == []


def test_brand_is_the_first_word_when_there_is_no_brand_column():
    found = read_shop_list(b"Product;Qty\nParle-G Biscuits;5\n")
    assert (found.products[0].brand, found.products[0].display_name) == (
        "Parle-G",
        "Parle-G Biscuits",
    )


def test_own_item_codes_in_the_barcode_column_are_ignored():
    found = read_shop_list(
        b"Barcode,Name\n1042,Sugar loose\n2000000000015,Dal\n8901719134852,Parle-G\n"
    )
    assert [p.barcode for p in found.products] == [None, None, "8901719134852"]


def test_bad_rows_are_reported_and_the_rest_kept():
    found = read_shop_list(b"Name,Stock,MRP\nMaggi,ten,14\n,5,1\nTata Salt,3,free\nEno,-2,\n,,\n")
    assert [(e.row, e.message) for e in found.errors] == [
        (1, "stock is not a number"),
        (2, "no product name"),
    ]
    assert [(p.product, p.mrp) for p in found.products] == [("Tata Salt", None), ("Eno", None)]
    assert found.stock[found.products[1].key] == 0  # software shows oversold items below zero


def test_older_windows_files_can_be_read():
    assert (
        read_shop_list("Name\nCafé Coffee\n".encode("cp1252")).products[0].product == "Café Coffee"
    )


@pytest.mark.parametrize(
    ("data", "reason"),
    [
        (b"", "no rows"),
        (b"Name\n", "no rows"),
        (b"PK\x03\x04 excel\nrow\n", "not a CSV"),
        (b"Code,Rate\n1,2\n", "product names"),
    ],
)
def test_files_that_cannot_be_used(data, reason):
    with pytest.raises(ValueError, match=reason):
        read_shop_list(data)


def test_very_long_files_are_refused(monkeypatch):
    monkeypatch.setattr(shop_import, "MAX_ROWS", 2)
    with pytest.raises(ValueError, match="more than 2 rows"):
        read_shop_list(b"Name\na1\nb2\nc3\n")
