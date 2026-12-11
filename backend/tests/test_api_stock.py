from datetime import datetime, timedelta

import numpy as np
import pytest

pytest.importorskip("fastapi")

from shelfsense.recognition.composite import compose_shelf  # noqa: E402

from .api_support import jpeg, teach  # noqa: E402
from .imaging import product_image, shelf_view  # noqa: E402

T0 = datetime(2026, 12, 1, 20, 0)


def at(days: float) -> str:
    return (T0 + timedelta(days=days)).isoformat()


def event(client, shop, product, kind, quantity, days):
    r = client.post(
        f"/shops/{shop['id']}/stock/events",
        json={"product_id": product["id"], "kind": kind, "quantity": quantity, "at": at(days)},
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_stock_estimate_from_counts_and_deliveries(client, catalogue, shop):
    maggi = catalogue["Maggi Noodles Masala 70 g"]
    event(client, shop, maggi, "count", 40, 0)
    delivery = event(client, shop, maggi, "stock_in", 24, 2)
    assert delivery["source"] == "delivery"
    event(client, shop, maggi, "count", 28, 5)

    rows = client.get(f"/shops/{shop['id']}/stock", params={"now": at(7)}).json()
    assert len(rows) == 1
    row = rows[0]
    assert row["product"]["id"] == maggi["id"]
    assert row["per_day"] == pytest.approx(7.2)
    assert row["expected"] == pytest.approx(13.6)
    assert row["low"] < row["expected"] < row["high"]
    assert (row["rate_source"], row["stale"], row["anomalies"]) == ("counts", False, [])


def test_reorder_list_grouped_by_distributor(client, catalogue, shop):
    sid = shop["id"]
    sharma = client.post(
        f"/shops/{sid}/distributors", json={"name": "Sharma Traders", "lead_days": 2}
    )
    assert sharma.status_code == 201
    maggi = catalogue["Maggi Noodles Masala 70 g"]
    dettol = catalogue["Dettol Antiseptic Liquid Original 125 ml"]
    settings = {"distributor_id": sharma.json()["id"], "pack_size": 48, "priority": 2}
    r = client.put(f"/shops/{sid}/products/{maggi['id']}/settings", json=settings)
    assert r.status_code == 200
    r = client.put(f"/shops/{sid}/products/{maggi['id']}/settings", json=settings)  # update
    assert r.status_code == 200

    event(client, shop, maggi, "count", 40, 0)
    event(client, shop, maggi, "count", 12, 4)  # 7/day, 12 left -> under 2 days
    event(client, shop, dettol, "count", 10, 0)
    event(client, shop, dettol, "count", 9, 4)  # slow, plenty left

    plan = client.get(f"/shops/{sid}/reorder", params={"now": at(4.1)}).json()
    assert [o["distributor"] for o in plan["orders"]] == ["Sharma Traders"]
    line = plan["orders"][0]["lines"][0]
    assert (line["product"]["id"], line["urgency"], line["packs"], line["units"]) == (
        maggi["id"],
        "order",
        2,  # 7 x (2+1+7) - ~11 = ~59 -> two cartons of 48
        96,
    )
    assert "Maggi Noodles Masala 70 g: 2 packs (96 pcs)" in plan["orders"][0]["message"]
    assert plan["not_moving"] == []


def test_counts_from_a_scan(client, catalogue, shop, detector):
    sid = shop["id"]
    surf = catalogue["Surf Excel Detergent Powder Easy Wash 1 kg"]
    assert teach(client, shop, product_image("surf"), barcode=surf["barcode"]).status_code == 201
    items = [("surf", shelf_view(product_image("surf"), angle=a, light=0.9)) for a in (3, -3)]
    shelf = compose_shelf(items, np.random.default_rng(5), per_row=4)
    detector.boxes = [b for b, _ in shelf.truth]
    scan = client.post(
        f"/shops/{sid}/scans", files={"image": ("s.jpg", jpeg(shelf.image), "image/jpeg")}
    ).json()
    assert scan["counts"] == {str(surf["id"]): 2}

    r = client.post(f"/shops/{sid}/scans/{scan['id']}/counts", json={"hidden": {surf["id"]: 10}})
    assert r.status_code == 201
    counts = r.json()
    assert [(c["product_id"], c["quantity"], c["source"]) for c in counts] == [
        (surf["id"], 12, "scan")
    ]
    rows = client.get(f"/shops/{sid}/stock").json()
    assert rows[0]["last_count"] == 12


def test_errors(client, catalogue, shop):
    sid = shop["id"]
    maggi = catalogue["Maggi Noodles Masala 70 g"]
    assert client.post("/shops/999/distributors", json={"name": "X"}).status_code == 404
    assert client.put(f"/shops/{sid}/products/999/settings", json={}).status_code == 404
    assert (
        client.put(f"/shops/{sid}/products/{maggi['id']}/settings", json={"distributor_id": 999})
    ).status_code == 404
    bad = {"product_id": maggi["id"], "kind": "theft", "quantity": 1}
    assert client.post(f"/shops/{sid}/stock/events", json=bad).status_code == 422
    neg = {"product_id": maggi["id"], "kind": "count", "quantity": -1}
    assert client.post(f"/shops/{sid}/stock/events", json=neg).status_code == 422
    assert client.post(f"/shops/{sid}/scans/999/counts", json={}).status_code == 404
    assert client.get("/shops/999/stock").status_code == 404
    assert client.get("/shops/999/reorder").status_code == 404
    # An event without a time is recorded now.
    now_event = client.post(
        f"/shops/{sid}/stock/events",
        json={"product_id": maggi["id"], "kind": "sale", "quantity": 2},
    ).json()
    assert now_event["source"] == "voice"
    assert client.get(f"/shops/{sid}/reorder").json() == {"orders": [], "not_moving": []}
