import pytest

from shelfsense.catalogue import barcodes

# Check digits computed by hand with the GS1 3-1 weighting.
VALID_EAN13 = "4006381333931"  # widely published GS1 example
VALID_UPCA = "036000291452"  # widely published UPC-A example
VALID_EAN8 = "73513537"


@pytest.mark.parametrize("code", [VALID_EAN13, VALID_UPCA, VALID_EAN8])
def test_valid_codes(code):
    assert barcodes.is_valid(code)


def test_single_wrong_digit_is_caught():
    wrong = VALID_EAN13[:5] + "9" + VALID_EAN13[6:]
    assert not barcodes.is_valid(wrong)


def test_transposed_adjacent_digits_are_caught():
    # Swapping two neighbouring digits is caught unless they differ by exactly 5.
    # Here "6" and "3" (positions 3 and 4) differ by 3.
    code = VALID_EAN13
    swapped = code[:3] + code[4] + code[3] + code[5:]
    assert swapped != code
    assert not barcodes.is_valid(swapped)


@pytest.mark.parametrize("code", ["", "123", "12345678901", "abcdefghijklm"])
def test_wrong_lengths_or_non_digits(code):
    assert not barcodes.is_valid(code)


def test_clean_removes_separators():
    assert barcodes.clean(" 4006-381 333931 ") == VALID_EAN13
    assert barcodes.is_valid("4006 3813 3393 1")


def test_normalize_pads_upca_to_13():
    assert barcodes.normalize(VALID_UPCA) == "0" + VALID_UPCA
    assert barcodes.normalize(VALID_EAN13) == VALID_EAN13
    assert barcodes.normalize(VALID_EAN8) == VALID_EAN8


def test_normalize_rejects_invalid():
    with pytest.raises(ValueError):
        barcodes.normalize("4006381333932")


def test_with_check_digit_round_trip():
    code = barcodes.with_check_digit("890123456789")
    assert len(code) == 13
    assert barcodes.is_valid(code)
    assert barcodes.with_check_digit(VALID_EAN13[:-1]) == VALID_EAN13


def test_check_digit_rejects_non_digits():
    with pytest.raises(ValueError):
        barcodes.check_digit("12a4")


def test_prefix_helpers():
    indian = barcodes.with_check_digit("890123456789")
    in_store = barcodes.with_check_digit("200000000001")
    assert barcodes.is_indian(indian)
    assert not barcodes.is_in_store(indian)
    assert barcodes.is_in_store(in_store)
    assert not barcodes.is_indian(VALID_EAN13)
