"""A new shop from zero: product list, distributors, and import."""

import pytest

pytest.importorskip("fastapi")

from shelfsense.catalogue import barcodes  # noqa: E402
from shelfsense.catalogue.io import load_catalogue  # noqa: E402
from shelfsense.catalogue.starter import STARTER_FILE  # noqa: E402

CSV = (
    b"Item Name,Company,Packing,Stock\nDolo 650,Micro Labs,15 tab,40\nMasala Noodles,Maggi,70 g,6\n"
)


def upload(client, shop, data=CSV, **params):
    return client.post(
        f"/shops/{shop['id']}/import", params=params, files={"file": ("s.csv", data, "text/csv")}
    )


def test_the_starting_list_is_clean():
    report = load_catalogue(STARTER_FILE)
    assert report.ok
    assert len(report.products) >= 300
    for item in report.products:
        assert item.barcode and barcodes.is_valid(item.barcode)
        assert item.quantity is not None, item.display_name
        assert "  " not in item.display_name


def test_a_new_shop_loads_the_starting_list(client, shop):
    before = client.get(f"/shops/{shop['id']}/setup").json()
    assert (before["products"], before["starter_loaded"], before["distributors"]) == (0, False, 0)
    first = client.post("/products/starter").json()
    assert first == {"added": before["starter"], "already_there": 0}
    assert client.post("/products/starter").json() == {
        "added": 0,
        "already_there": before["starter"],
    }
    after = client.get(f"/shops/{shop['id']}/setup").json()
    assert (after["products"], after["starter_loaded"]) == (before["starter"], True)
    names = [m["product"]["display_name"] for m in client.get("/products?q=parle g").json()[:3]]
    assert all(name.startswith("Parle-G") for name in names)


def test_distributors_and_what_they_supply(client, catalogue, shop):
    url = f"/shops/{shop['id']}/distributors"
    maggi, surf = list(catalogue.values())[0], list(catalogue.values())[5]
    a = client.post(url, json={"name": "Sharma Traders", "lead_days": 3}).json()
    b = client.post(url, json={"name": "Gupta Agency"}).json()
    supplied = [{"product_id": maggi["id"], "pack_size": 48}, {"product_id": surf["id"]}]
    got = client.put(f"{url}/{a['id']}/products", json=supplied).json()
    assert {(p["product"]["id"], p["pack_size"]) for p in got["products"]} == {
        (maggi["id"], 48),
        (surf["id"], 1),
    }
    # A product has one distributor: giving it to another moves it.
    client.put(f"{url}/{b['id']}/products", json=[{"product_id": surf["id"], "pack_size": 6}])
    listed = client.get(url).json()
    assert [(d["name"], len(d["products"])) for d in listed] == [
        ("Gupta Agency", 1),
        ("Sharma Traders", 1),
    ]
    changed = client.put(f"{url}/{a['id']}", json={"name": "Sharma & Sons", "lead_days": 1}).json()
    assert (changed["name"], changed["lead_days"], len(changed["products"])) == (
        "Sharma & Sons",
        1,
        1,
    )
    assert client.put(f"{url}/{a['id']}/products", json=[]).json()["products"] == []
    assert client.delete(f"{url}/{b['id']}").status_code == 200
    assert [d["name"] for d in client.get(url).json()] == ["Sharma & Sons"]


def test_orders_use_the_distributor_and_its_pack_size(client, catalogue, shop):
    sid, maggi = shop["id"], list(catalogue.values())[0]
    for day, count in ((1, 40), (4, 5)):
        client.post(
            f"/shops/{sid}/stock/events",
            json={"product_id": maggi["id"], "kind": "count", "quantity": count,
                  "at": f"2026-12-0{day}T10:00:00Z"},
        )  # fmt: skip
    assert client.get(f"/shops/{sid}/setup").json()["without_distributor"] == 1
    d = client.post(f"/shops/{sid}/distributors", json={"name": "Sharma", "lead_days": 2}).json()
    client.put(
        f"/shops/{sid}/distributors/{d['id']}/products",
        json=[{"product_id": maggi["id"], "pack_size": 48}],
    )
    assert client.get(f"/shops/{sid}/setup").json()["without_distributor"] == 0
    plan = client.get(f"/shops/{sid}/reorder", params={"now": "2026-12-04T11:00:00Z"}).json()
    line = plan["orders"][0]["lines"][0]
    assert plan["orders"][0]["distributor"] == "Sharma"
    assert line["units"] == line["packs"] * 48


def test_import_shows_a_preview_first_and_saves_only_when_told(client, shop):
    client.post("/products", json={"brand": "Maggi", "product": "Masala Noodles", "size": "70 g"})
    preview = upload(client, shop).json()
    assert (preview["saved"], preview["new_products"], preview["known_products"]) == (False, 1, 1)
    assert preview["examples"][0] == {"name": "Micro Labs Dolo 650 15 pcs", "stock": 40}
    assert client.get(f"/shops/{shop['id']}/stock").json() == []

    assert upload(client, shop, save=True).json()["saved"] is True
    stock = client.get(f"/shops/{shop['id']}/stock").json()
    assert [(r["product"]["display_name"], r["last_count"]) for r in stock] == [
        ("Maggi Masala Noodles 70 g", 6),
        ("Micro Labs Dolo 650 15 pcs", 40),
    ]
    assert upload(client, shop, save=True).json()["new_products"] == 0  # safe to repeat


def test_import_knows_a_product_whose_brand_is_written_twice(client, shop):
    client.post("/products", json={"brand": "Dettol", "product": "Handwash", "size": "675 ml"})
    data = b"Item,Company,Size,Stock\nDettol Handwash,Dettol,675 ml,8\n"
    assert upload(client, shop, data, save=True).json()["known_products"] == 1
    assert client.get(f"/shops/{shop['id']}/setup").json()["products"] == 1


def test_import_and_distributor_errors(client, catalogue, shop):
    other = client.post("/shops", json={"name": "Other"}).json()
    d = client.post(f"/shops/{other['id']}/distributors", json={"name": "X"}).json()
    mine = f"/shops/{shop['id']}/distributors/{d['id']}"
    assert client.put(mine, json={"name": "Y"}).status_code == 404
    assert client.delete(mine).status_code == 404
    assert client.put(f"{mine}/products", json=[]).status_code == 404
    theirs = f"/shops/{other['id']}/distributors/{d['id']}/products"
    assert client.put(theirs, json=[{"product_id": 999}]).status_code == 404
    bad = upload(client, shop, b"Code,Rate\n1,2\n")
    assert bad.status_code == 400
    assert "product names" in bad.json()["detail"]
    assert upload(client, shop, b"Name\n" + b"x" * 1_100_000).status_code == 413
    assert upload(client, {"id": 999}).status_code == 404


def test_unsure_labels_become_suggestions_with_the_shops_own_first(tmp_path):
    from fastapi.testclient import TestClient

    from shelfsense.api.app import create_app
    from shelfsense.api.config import Settings
    from shelfsense.api.services import Vision, WholeImageDetector
    from shelfsense.recognition.embeddings import ClassicalEmbedder
    from shelfsense.recognition.ocr import Word

    from .api_support import jpeg
    from .imaging import product_image

    class Reader:
        def read(self, image):
            return [Word("Sprite", 0.95, 5, 5, 60, 20)]

    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'o.db'}", media_dir=tmp_path / "m", ocr="rapid"
    )

    def vision(_settings):
        return Vision(ClassicalEmbedder(), WholeImageDetector(), None, "classical-v1", Reader())

    with TestClient(create_app(settings, vision_factory=vision)) as c:
        ids = [
            c.post("/products", json={"brand": "Sprite", "product": "Sprite", "size": s}).json()[
                "id"
            ]
            for s in ("250 ml", "600 ml")
        ]
        shop = c.post("/shops", json={"name": "New"}).json()["id"]
        photo = {"image": ("s.jpg", jpeg(product_image("surf")), "image/jpeg")}
        item = c.post(f"/shops/{shop}/scans", files=photo).json()["items"][0]
        assert item["level"] == "red"  # a question, never a guess
        assert [o["id"] for o in item["options"]] == ids
        count = {"product_id": ids[1], "kind": "count", "quantity": 3}
        c.post(f"/shops/{shop}/stock/events", json=count)
        item = c.post(f"/shops/{shop}/scans", files=photo).json()["items"][0]
        assert [o["id"] for o in item["options"]] == [ids[1], ids[0]]
