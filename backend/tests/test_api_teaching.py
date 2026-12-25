"""Naming a packet the shop has not taught, from the review screen."""

import cv2
import numpy as np
import pytest

pytest.importorskip("fastapi")

from shelfsense.recognition.composite import compose_shelf  # noqa: E402

from .api_support import jpeg, teach  # noqa: E402
from .imaging import ean13_image, product_image, shelf_view  # noqa: E402

SURF = "Surf Excel Detergent Powder Easy Wash 1 kg"
MAGGI = "Maggi Noodles Masala 70 g"
CODE = "8901764032905"


def scan_shelf(client, shop, detector, names):
    items = [
        (n, shelf_view(product_image(n), angle=3 if i % 2 else -3, light=0.9))
        for i, n in enumerate(names)
    ]
    shelf = compose_shelf(items, np.random.default_rng(5), per_row=4)
    detector.boxes = [b for b, _ in shelf.truth]
    r = client.post(
        f"/shops/{shop['id']}/scans", files={"image": ("s.jpg", jpeg(shelf.image), "image/jpeg")}
    )
    assert r.status_code == 201, r.text
    return r.json()


def confirm(client, shop, scan, item, **body):
    return client.post(
        f"/shops/{shop['id']}/scans/{scan['id']}/items/{item['id']}/confirm", json=body
    )


def first_reference(client, shop):
    """The first thing this shop was taught, or None when it has been taught nothing."""
    r = client.post(f"/shops/{shop['id']}/references/1/confirm")
    return (r.json()["status"], r.json()["source"]) if r.status_code == 200 else None


@pytest.mark.parametrize("size", [1.0, 0.5, 3.0])
def test_barcode_is_read_from_a_photo(client, size):
    photo = cv2.resize(ean13_image(CODE), None, fx=size, fy=size, interpolation=cv2.INTER_AREA)
    r = client.post("/barcodes/read", files={"image": ("b.jpg", jpeg(photo), "image/jpeg")})
    assert r.status_code == 200, r.text
    assert r.json() == {"barcode": CODE}


def test_photo_without_a_barcode(client):
    photo = jpeg(product_image("surf"))
    r = client.post("/barcodes/read", files={"image": ("b.jpg", photo, "image/jpeg")})
    assert r.status_code == 404


def test_naming_one_packet_finds_the_others(client, catalogue, shop, detector):
    scan = scan_shelf(client, shop, detector, ["surf", "surf", "dettol"])
    assert scan["levels"] == {"red": 3}

    surf = catalogue[SURF]
    named = confirm(client, shop, scan, scan["items"][0], product_id=surf["id"]).json()
    assert named["confirmed_product"]["id"] == surf["id"]

    again = client.post(f"/shops/{shop['id']}/scans/{scan['id']}/recheck").json()
    first, second, other = again["items"]
    assert first["confirmed_product_id"] == surf["id"]
    assert second["level"] == "yellow"  # still asked: one lesson is on probation
    assert second["product"]["id"] == surf["id"]
    assert other["level"] == "red"
    assert again["counts"] == {str(surf["id"]): 2}  # named red packets count too


def test_recheck_without_waiting_packets_changes_nothing(client, catalogue, shop, detector):
    scan = scan_shelf(client, shop, detector, ["surf"])
    confirm(client, shop, scan, scan["items"][0], product_id=catalogue[SURF]["id"])
    before = client.get(f"/shops/{shop['id']}/scans/{scan['id']}").json()
    assert client.post(f"/shops/{shop['id']}/scans/{scan['id']}/recheck").json() == before
    assert client.post(f"/shops/{shop['id']}/scans/999/recheck").status_code == 404


def test_a_scanned_barcode_makes_the_lesson_trusted(client, catalogue, shop, detector):
    surf, maggi = catalogue[SURF], catalogue[MAGGI]
    scan = scan_shelf(client, shop, detector, ["surf"])
    item = scan["items"][0]
    wrong = confirm(client, shop, scan, item, product_id=surf["id"], barcode=maggi["barcode"])
    assert wrong.status_code == 409
    broken = confirm(client, shop, scan, item, product_id=surf["id"], barcode="123")
    assert broken.status_code == 400
    assert first_reference(client, shop) is None  # a refused answer teaches nothing

    right = confirm(client, shop, scan, item, product_id=surf["id"], barcode=surf["barcode"])
    assert right.status_code == 200
    assert first_reference(client, shop) == ("trusted", "barcode")


def test_none_of_these_is_not_counted(client, catalogue, shop, detector):
    surf = catalogue[SURF]
    teach(client, shop, product_image("surf"), product_id=surf["id"])
    scan = scan_shelf(client, shop, detector, ["surf", "surf"])
    assert scan["levels"] == {"yellow": 2}
    url = f"/shops/{shop['id']}/scans/{scan['id']}/counts"
    counts = client.post(url, json={"skip": [scan["items"][0]["id"]]}).json()
    assert [(c["product_id"], c["quantity"]) for c in counts] == [(surf["id"], 1)]


def test_counts_can_be_saved_again_after_naming_more(client, catalogue, shop, detector):
    """The later save replaces the earlier one: both describe the same photo."""
    surf = catalogue[SURF]
    scan = scan_shelf(client, shop, detector, ["surf", "surf"])
    url = f"/shops/{shop['id']}/scans/{scan['id']}"
    for item in scan["items"]:
        confirm(client, shop, scan, item, product_id=surf["id"])
        assert client.post(f"{url}/counts", json={}).status_code == 201
    row = client.get(f"/shops/{shop['id']}/stock").json()[0]
    assert (row["last_count"], row["anomalies"]) == (2, [])


def undo(client, shop, scan, *item_ids):
    return client.post(
        f"/shops/{shop['id']}/scans/{scan['id']}/undo", json={"item_ids": list(item_ids)}
    )


def test_undo_forgets_the_lesson_and_what_it_spread(client, catalogue, shop, detector, tmp_path):
    """The mistake seen in a trial run: one wrong barcode renamed the neighbours too."""
    maggi, surf = catalogue[MAGGI], catalogue[SURF]
    scan = scan_shelf(client, shop, detector, ["surf", "surf", "dettol"])
    first, second = scan["items"][0], scan["items"][1]
    confirm(client, shop, scan, first, product_id=maggi["id"], barcode=maggi["barcode"])
    spread = client.post(f"/shops/{shop['id']}/scans/{scan['id']}/recheck").json()
    assert spread["items"][1]["product"]["id"] == maggi["id"]  # wrong, because of the lesson
    pictures = tmp_path / "media" / f"shop_{shop['id']}"
    assert len(list(pictures.glob("ref_*.jpg"))) == 1

    fixed = undo(client, shop, scan, first["id"]).json()
    assert fixed["levels"] == {"red": 3}
    assert fixed["counts"] == {}
    assert all(i["confirmed_product_id"] is None and not i["options"] for i in fixed["items"])
    assert first_reference(client, shop) is None
    assert not list(pictures.glob("ref_*.jpg"))

    confirm(client, shop, scan, first, product_id=surf["id"], barcode=surf["barcode"])
    again = client.post(f"/shops/{shop['id']}/scans/{scan['id']}/recheck").json()
    assert next(i for i in again["items"] if i["id"] == second["id"])["product"]["id"] == surf["id"]


def test_undo_keeps_other_answers_and_other_lessons(client, catalogue, shop, detector):
    surf, maggi = catalogue[SURF], catalogue[MAGGI]
    teach(client, shop, product_image("surf"), barcode=surf["barcode"])
    scan = scan_shelf(client, shop, detector, ["surf", "dettol"])
    a, b = scan["items"]
    confirm(client, shop, scan, a, product_id=surf["id"])
    confirm(client, shop, scan, b, product_id=maggi["id"])
    fixed = undo(client, shop, scan, b["id"]).json()
    assert [i["confirmed_product_id"] for i in fixed["items"]] == [surf["id"], None]
    assert first_reference(client, shop) == ("trusted", "barcode")


def test_undo_rejects_packets_of_another_scan(client, catalogue, shop, detector):
    scan = scan_shelf(client, shop, detector, ["surf"])
    other = scan_shelf(client, shop, detector, ["surf"])
    item = scan["items"][0]
    confirm(client, shop, scan, item, product_id=catalogue[SURF]["id"])
    assert undo(client, shop, other, item["id"]).status_code == 404
    assert undo(client, shop, scan).status_code == 422
    assert first_reference(client, shop) is not None


def test_a_changed_answer_replaces_the_old_lesson(client, catalogue, shop, detector, tmp_path):
    scan = scan_shelf(client, shop, detector, ["surf"])
    item = scan["items"][0]
    confirm(client, shop, scan, item, product_id=catalogue[MAGGI]["id"])
    confirm(client, shop, scan, item, product_id=catalogue[SURF]["id"])
    assert len(list((tmp_path / "media" / f"shop_{shop['id']}").glob("ref_*.jpg"))) == 1


def test_saving_a_corrected_count_removes_the_wrong_product(client, catalogue, shop, detector):
    surf, maggi = catalogue[SURF], catalogue[MAGGI]
    scan = scan_shelf(client, shop, detector, ["surf"])
    item = scan["items"][0]
    url = f"/shops/{shop['id']}/scans/{scan['id']}/counts"
    confirm(client, shop, scan, item, product_id=maggi["id"])
    client.post(url, json={})
    undo(client, shop, scan, item["id"])
    confirm(client, shop, scan, item, product_id=surf["id"])
    client.post(url, json={})
    stock = client.get(f"/shops/{shop['id']}/stock").json()
    assert [(r["product"]["id"], r["last_count"]) for r in stock] == [(surf["id"], 1)]


def test_an_answered_packet_keeps_its_own_words_on_a_recheck(tmp_path, detector):
    """A waiting box around an answered packet must not be named by that packet's label."""
    from fastapi.testclient import TestClient

    from shelfsense.api.app import create_app
    from shelfsense.api.config import Settings
    from shelfsense.api.services import Vision
    from shelfsense.recognition.detection import Box
    from shelfsense.recognition.embeddings import ClassicalEmbedder
    from shelfsense.recognition.ocr import Word

    class Reader:
        def read(self, image):
            return [Word("Dettol Handwash 200 ml", 0.95, 20, 20, 60, 40)]

    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'ocr.db'}", media_dir=tmp_path / "media", ocr="rapid"
    )

    def vision(_settings):
        return Vision(ClassicalEmbedder(), detector, None, "classical-v1", Reader())

    detector.boxes = [Box(10, 10, 80, 60), Box(0, 0, 150, 150)]
    with TestClient(create_app(settings, vision_factory=vision)) as c:
        dettol = {"brand": "Dettol", "product": "Handwash", "size": "200 ml"}
        c.post("/products", json=dettol)
        other = c.post("/products", json={"brand": "Vim", "product": "Bar"}).json()
        shop = c.post("/shops", json={"name": "Ramesh Kirana"}).json()
        photo = {"image": ("s.jpg", jpeg(product_image("surf")), "image/jpeg")}
        scan = c.post(f"/shops/{shop['id']}/scans", files=photo).json()
        small, large = scan["items"]
        assert (small["level"], large["level"]) == ("yellow", "red")
        confirm(c, shop, scan, small, product_id=other["id"])
        again = c.post(f"/shops/{shop['id']}/scans/{scan['id']}/recheck").json()
    assert "suggested from label text" not in again["items"][1]["reasons"]
    assert again["items"][1]["product"] is None or again["items"][1]["product"]["brand"] == "Vim"


def shelf_day(client, shop, detector, product, n=1, **body):
    """Scan a shelf of Surf, answer every packet, and return the levels before answering."""
    scan = scan_shelf(client, shop, detector, ["surf"] * n)
    for item in scan["items"]:
        assert (
            confirm(client, shop, scan, item, product_id=product["id"], **body).status_code == 200
        )
    return scan, [i["level"] for i in scan["items"]]


def test_taps_alone_turn_a_product_green(client, catalogue, shop, detector):
    """The agreed rule: two or three consistent confirmations end the probation."""
    surf = catalogue[SURF]
    seen = [shelf_day(client, shop, detector, surf)[1][0] for _ in range(5)]
    assert seen == ["red", "yellow", "yellow", "green", "green"]


def test_tapping_one_whole_shelf_does_not_earn_trust(client, catalogue, shop, detector):
    surf = catalogue[SURF]
    shelf_day(client, shop, detector, surf, n=4)
    _, levels = shelf_day(client, shop, detector, surf, n=1)
    assert levels == ["yellow"]
    _, levels = shelf_day(client, shop, detector, surf, n=1)
    assert levels == ["green"]


def test_undo_takes_back_the_trust_it_helped_to_build(client, catalogue, shop, detector):
    surf = catalogue[SURF]
    days = [shelf_day(client, shop, detector, surf)[0] for _ in range(3)]
    assert scan_shelf(client, shop, detector, ["surf"])["levels"] == {"green": 1}
    undo(client, shop, days[0], days[0]["items"][0]["id"])
    assert scan_shelf(client, shop, detector, ["surf"])["levels"] == {"yellow": 1}


def test_a_tapped_packet_does_not_hide_a_barcode_lesson(client, catalogue, shop, detector):
    surf = catalogue[SURF]
    shelf_day(client, shop, detector, surf, barcode=surf["barcode"])
    levels = [shelf_day(client, shop, detector, surf)[1][0] for _ in range(4)]
    assert levels == ["green"] * 4
