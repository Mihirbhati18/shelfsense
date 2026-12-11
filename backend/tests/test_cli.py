import json

import pytest

from shelfsense.catalogue.barcodes import with_check_digit
from shelfsense.cli import main

from .conftest import SAMPLE_CATALOGUE


def test_validate_sample(capsys):
    assert main(["validate", str(SAMPLE_CATALOGUE)]) == 0
    assert "16 valid products" in capsys.readouterr().out


def test_validate_reports_problems(tmp_path, capsys):
    path = tmp_path / "bad.csv"
    path.write_text("brand,product,barcode\nA,B,4006381333932\nA,B,\nA,B,\n", encoding="utf-8")
    assert main(["validate", str(path)]) == 1
    out = capsys.readouterr().out
    assert "row 1:" in out
    assert "row 3: duplicate of row 2" in out


def test_search(capsys):
    assert main(["search", str(SAMPLE_CATALOGUE), "MAGG1 ATTA 80g", "--top", "2"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].endswith("Maggi Noodles Atta 80 g  size ok")
    assert len(out) == 2


def test_search_no_match(capsys):
    assert main(["search", str(SAMPLE_CATALOGUE), "zzqx plorf"]) == 1
    assert "no match" in capsys.readouterr().out


def test_import_off(tmp_path, capsys):
    dump = tmp_path / "dump.jsonl"
    rec = {
        "code": with_check_digit("890000000001"),
        "product_name": "Masala Noodles",
        "brands": "Maggi",
        "quantity": "70 g",
        "countries_tags": ["en:india"],
    }
    dump.write_text(json.dumps(rec) + "\n", encoding="utf-8")
    out_csv = tmp_path / "off.csv"
    assert main(["import-off", str(dump), "--out", str(out_csv)]) == 0
    assert "kept 1" in capsys.readouterr().out
    assert main(["validate", str(out_csv)]) == 0


def test_requires_a_command():
    with pytest.raises(SystemExit):
        main([])
