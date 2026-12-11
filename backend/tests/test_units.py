import pytest

from shelfsense.catalogue.units import Quantity, parse_size


@pytest.mark.parametrize(
    "text, value, unit, count",
    [
        ("70g", 70, "g", 1),
        ("70 G", 70, "g", 1),
        ("Maggi Masala 70 gm", 70, "g", 1),
        ("1 kg", 1000, "g", 1),
        ("1.5L", 1500, "ml", 1),
        ("1,5 L", 1500, "ml", 1),
        ("500 ML", 500, "ml", 1),
        ("250mg", 0.25, "g", 1),
        ("4 x 70 g", 70, "g", 4),
        ("4x70g", 70, "g", 4),
        ("6 × 1 L", 1000, "ml", 6),
        ("Pack of 6", 1, "pcs", 6),
        ("100 g pack of 3", 100, "g", 3),
        ("Dolo 650 - 15 tablets", 15, "pcs", 1),
    ],
)
def test_parse_size(text, value, unit, count):
    q = parse_size(text)
    assert q is not None
    assert q.value == pytest.approx(value)
    assert q.unit == unit
    assert q.count == count


@pytest.mark.parametrize("text", [None, "", "Parle-G biscuits", "MRP Rs 10"])
def test_no_size(text):
    assert parse_size(text) is None


def test_unit_must_be_a_whole_word():
    # "10 glucose" must not be read as 10 g
    assert parse_size("10 glucose biscuits") is None


def test_total_and_same_size():
    assert Quantity(70, "g", 4).total == 280
    assert parse_size("1 kg").same_size(parse_size("1000 g"))
    assert not parse_size("70 g").same_size(parse_size("140 g"))
    assert not parse_size("500 g").same_size(parse_size("500 ml"))


@pytest.mark.parametrize(
    "text, label",
    [("70g", "70 g"), ("1 kg", "1 kg"), ("1.5L", "1.5 L"), ("4x70g", "4 x 70 g")],
)
def test_label(text, label):
    assert parse_size(text).label() == label
