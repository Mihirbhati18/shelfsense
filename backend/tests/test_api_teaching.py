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
