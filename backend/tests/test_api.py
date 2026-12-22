import cv2
import numpy as np
import pytest

pytest.importorskip("fastapi")

from shelfsense.recognition.composite import compose_shelf  # noqa: E402

from .api_support import jpeg, teach  # noqa: E402
from .imaging import product_image, shelf_view  # noqa: E402
from .paths import SAMPLE_CATALOGUE  # noqa: E402


def test_health_and_timing_header(client):
    r = client.get("/health")
    assert r.json()["status"] == "ok"
    assert float(r.headers["X-Process-Time-Ms"]) >= 0


def test_shops(client):
    r = client.post("/shops", json={"name": "Ramesh Kirana"})
    assert r.status_code == 201
    assert client.get(f"/shops/{r.json()['id']}").json()["name"] == "Ramesh Kirana"
    assert client.get("/shops/999").status_code == 404
    assert client.post("/shops", json={"name": ""}).status_code == 422


def test_import_is_idempotent(client, catalogue):
    assert len(catalogue) == 16
    with open(SAMPLE_CATALOGUE, "rb") as handle:
        again = client.post("/products/import", files={"file": ("c.csv", handle, "text/csv")})
    assert again.json() == {
        "added": 0,
        "skipped_existing": 16,
        "invalid_rows": 0,
        "duplicate_rows": 0,
    }
    bad = client.post("/products/import", files={"file": ("b.csv", b"x,y\n1,2\n", "text/csv")})
    assert bad.status_code == 400


def test_product_crud_and_search(client, catalogue):
    r = client.post("/products", json={"brand": "Tata", "product": "Salt", "size": "1 kg"})
    assert r.status_code == 201
    assert r.json()["display_name"] == "Tata Salt 1 kg"
    assert (
        client.post(
            "/products", json={"brand": "Tata", "product": "Salt", "size": "1kg"}
        ).status_code
        == 409
    )
    bad = client.post("/products", json={"brand": "X", "product": "Y", "barcode": "4006381333932"})
    assert bad.status_code == 422

    hits = client.get("/products", params={"q": "MAGG1 ATTA 80g"}).json()
    assert hits[0]["product"]["display_name"] == "Maggi Noodles Atta 80 g"
    assert hits[0]["size_match"] is True

    first = catalogue["Maggi Noodles Masala 70 g"]
    assert client.get(f"/products/{first['id']}").json()["id"] == first["id"]
    assert client.get("/products/999").status_code == 404
    assert client.get(f"/products/barcode/{first['barcode']}").json()["id"] == first["id"]
    assert client.get("/products/barcode/4006381333932").status_code == 400
    assert client.get("/products/barcode/4006381333931").status_code == 404


def test_teaching_by_barcode_and_choice(client, catalogue, shop):
    maggi = catalogue["Maggi Noodles Masala 70 g"]
    r = teach(client, shop, product_image("maggi-masala-70"), barcode=maggi["barcode"])
    assert r.status_code == 201
    assert (r.json()["status"], r.json()["source"]) == ("trusted", "barcode")

    surf = catalogue["Surf Excel Detergent Powder Easy Wash 1 kg"]
    r = teach(client, shop, product_image("surf"), product_id=str(surf["id"]))
    ref = r.json()
    assert ref["status"] == "pending"
    for _ in range(2):
        ref = client.post(f"/shops/{shop['id']}/references/{ref['id']}/confirm").json()
    assert (ref["status"], ref["confirmations"]) == ("trusted", 3)

    assert teach(client, shop, product_image("surf")).status_code == 422
    assert teach(client, shop, product_image("surf"), barcode="4006381333932").status_code == 400
    assert teach(client, shop, product_image("surf"), barcode="4006381333931").status_code == 404
    assert teach(client, shop, product_image("surf"), product_id="999").status_code == 404
    assert client.post(f"/shops/{shop['id']}/references/999/confirm").status_code == 404


def test_bad_uploads(client, catalogue, shop):
    r = client.post(
        f"/shops/{shop['id']}/scans", files={"image": ("x.jpg", b"not an image", "image/jpeg")}
    )
    assert r.status_code == 400
    huge = np.random.default_rng(0).integers(0, 255, (1400, 1400, 3), dtype=np.uint8)
    r = client.post(
        f"/shops/{shop['id']}/scans",
        files={"image": ("x.png", cv2.imencode(".png", huge)[1].tobytes(), "image/png")},
    )
    assert r.status_code == 413


def test_scan_recognises_counts_and_learns(client, catalogue, shop, detector):
    names = {
        "maggi-masala-70": "Maggi Noodles Masala 70 g",
        "maggi-masala-140": "Maggi Noodles Masala 140 g",
        "surf": "Surf Excel Detergent Powder Easy Wash 1 kg",
    }
    for image_name, display in names.items():
        product = catalogue[display]
        assert (
            teach(client, shop, product_image(image_name), barcode=product["barcode"]).status_code
            == 201
        )

    items = [(n, shelf_view(product_image(n), angle=3, light=0.9)) for n in names]
    items.append(("surf", shelf_view(product_image("surf"), angle=-3, light=0.9)))
    shelf = compose_shelf(items, np.random.default_rng(5), per_row=4)
    detector.boxes = [b for b, _ in shelf.truth]

    r = client.post(
        f"/shops/{shop['id']}/scans", files={"image": ("s.jpg", jpeg(shelf.image), "image/jpeg")}
    )
    assert r.status_code == 201, r.text
    scan = r.json()
    got = [i["product"]["display_name"] if i["product"] else None for i in scan["items"]]
    assert got == [names[k] for _, k in shelf.truth]
    surf_id = catalogue[names["surf"]]["id"]
    assert scan["counts"][str(surf_id)] == 2
    assert sum(scan["levels"].values()) == 4
    assert scan["duration_ms"] > 0

    # The shopkeeper confirms an item; its crop becomes a new reference.
    item = scan["items"][0]
    url = f"/shops/{shop['id']}/scans/{scan['id']}/items/{item['id']}/confirm"
    confirmed = client.post(url, json={"product_id": item["product"]["id"]}).json()
    assert confirmed["confirmed_product_id"] == item["product"]["id"]
    again = client.get(f"/shops/{shop['id']}/scans/{scan['id']}").json()
    assert again["items"][0]["confirmed_product_id"] == item["product"]["id"]

    assert client.get(f"/shops/{shop['id']}/scans/999").status_code == 404
    assert client.post(f"/shops/{shop['id']}/scans/{scan['id']}/items/999/confirm",
                       json={"product_id": 1}).status_code == 404  # fmt: skip


def test_scan_with_no_references_is_all_red(client, catalogue, shop):
    r = client.post(
        f"/shops/{shop['id']}/scans",
        files={"image": ("s.jpg", jpeg(product_image("surf")), "image/jpeg")},
    )
    scan = r.json()
    assert scan["levels"] == {"red": 1}
    assert scan["counts"] == {}


def test_cors_allows_only_the_web_app(client):
    allowed = client.options(
        "/health",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    other = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in other.headers


def test_scan_photo_is_served(client, catalogue, shop):
    r = client.post(
        f"/shops/{shop['id']}/scans",
        files={"image": ("s.jpg", jpeg(product_image("surf")), "image/jpeg")},
    )
    scan = r.json()
    photo = client.get(f"/shops/{shop['id']}/scans/{scan['id']}/image")
    assert photo.status_code == 200
    assert photo.headers["content-type"] == "image/jpeg"
    assert photo.content[:2] == b"\xff\xd8"  # JPEG start marker
    assert client.get(f"/shops/{shop['id']}/scans/999/image").status_code == 404


def test_label_text_suggests_a_product_the_shop_has_not_taught(tmp_path, detector):
    from fastapi.testclient import TestClient

    from shelfsense.api.app import create_app
    from shelfsense.api.config import Settings
    from shelfsense.api.services import Vision
    from shelfsense.recognition.embeddings import ClassicalEmbedder
    from shelfsense.recognition.ocr import Word

    class Reader:
        def read(self, image):
            return [Word("Dettol Handwash 200 ml", 0.95, 5, 5, 60, 20)]

    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'ocr.db'}", media_dir=tmp_path / "media", ocr="rapid"
    )

    def vision(_settings):
        return Vision(ClassicalEmbedder(), detector, None, "classical-v1", Reader())

    with TestClient(create_app(settings, vision_factory=vision)) as c:
        product = c.post(
            "/products", json={"brand": "Dettol", "product": "Handwash", "size": "200 ml"}
        ).json()
        shop = c.post("/shops", json={"name": "Ramesh Kirana"}).json()
        scan = c.post(
            f"/shops/{shop['id']}/scans",
            files={"image": ("s.jpg", jpeg(product_image("surf")), "image/jpeg")},
        ).json()
    item = scan["items"][0]
    assert item["level"] == "yellow"
    assert item["product"]["id"] == product["id"]
    assert item["reasons"] == ["suggested from label text"]
