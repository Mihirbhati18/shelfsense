"""The page for customers: what it shows, and above all what it does not."""

import json
from datetime import datetime, timedelta, timezone

import pytest

pytest.importorskip("fastapi")

from shelfsense.stock.engine import EventKind, StockEvent, StockModel  # noqa: E402
from shelfsense.stock.labels import Label, label_for  # noqa: E402

NOW = datetime(2026, 12, 20, 12, 0)


def label(*events, now=NOW):
    history = [StockEvent(kind, qty, now - timedelta(days=ago)) for kind, qty, ago in events]
    return label_for(StockModel().estimate(history, now))


COUNT, STOCK_IN = EventKind.COUNT, EventKind.STOCK_IN


@pytest.mark.parametrize(
    ("events", "expected"),
    [
        ([(COUNT, 40, 0)], Label.AVAILABLE),
        ([(COUNT, 3, 0)], Label.FEW),
        ([(COUNT, 0, 0)], Label.ASK),
        ([(COUNT, 40, 11)], Label.ASK),  # the count is too old
        ([(STOCK_IN, 40, 0)], Label.ASK),  # delivered but never counted
        ([(COUNT, 60, 8), (COUNT, 30, 5)], Label.ASK),  # sells 10 a day: probably gone
        ([(COUNT, 0, 3), (STOCK_IN, 24, 0)], Label.AVAILABLE),
    ],
)
def test_labels_look_at_the_low_end(events, expected):
    assert label(*events) is expected


def count(client, shop, product, quantity, days_ago=0):
    at = datetime.now(timezone.utc) - timedelta(days=days_ago, minutes=1)
    body = {"product_id": product["id"], "kind": "count", "quantity": quantity}
    r = client.post(f"/shops/{shop['id']}/stock/events", json={**body, "at": at.isoformat()})
    assert r.status_code == 201


@pytest.fixture()
def stocked(client, catalogue, shop):
    products = list(catalogue.values())[:4]
    for product, quantity, ago in zip(products, (37, 3, 53, 20), (0, 1, 30, 2), strict=True):
        count(client, shop, product, quantity, ago)
    return products


def change(client, shop, **body):
    return client.put(f"/shops/{shop['id']}/page", json={"open": True, **body})


def test_the_page_is_closed_until_the_shopkeeper_opens_it(client, stocked, shop):
    page = client.get(f"/shops/{shop['id']}/page").json()
    assert (page["open"], page["code"]) == (False, None)
    assert client.get("/public/None").status_code == 404

    opened = change(client, shop).json()
    code = opened["code"]
    assert len(code) >= 12
    assert client.get(f"/public/{code}").status_code == 200

    assert change(client, shop, open=False).json()["code"] == code
    assert client.get(f"/public/{code}").status_code == 404
    # Opening it again keeps the printed QR code working.
    assert change(client, shop).json()["code"] == code


def test_customers_see_names_and_labels_and_nothing_else(client, stocked, shop):
    distributor = {"name": "Sharma Secret Traders"}
    client.post(f"/shops/{shop['id']}/distributors", json=distributor)
    response = client.get(f"/public/{change(client, shop).json()['code']}")
    page = response.json()
    assert set(page) == {"shop", "whatsapp", "checked_days_ago", "items"}
    assert all(set(item) == {"name", "label"} for item in page["items"])
    assert [i["label"] for i in page["items"]] == ["available", "available", "few", "ask"]
    assert (page["shop"], page["checked_days_ago"]) == ("Ramesh Kirana", 0)
    text = json.dumps(page)
    for private in ("37", "53", "Sharma", "per_day", '"id"', "days_left"):
        assert private not in text, private
    assert response.headers["x-robots-tag"] == "noindex"


def test_hidden_products_are_left_out(client, stocked, shop):
    first, *_ = stocked
    page = change(client, shop, hidden=[first["id"]]).json()
    assert [p["product"]["id"] for p in page["products"] if p["hidden"]] == [first["id"]]
    names = [i["name"] for i in client.get(f"/public/{page['code']}").json()["items"]]
    assert len(names) == 3
    assert first["display_name"] not in names
    change(client, shop, hidden=[])
    assert len(client.get(f"/public/{page['code']}").json()["items"]) == 4
    assert change(client, shop, hidden=[999]).status_code == 404


def test_a_new_link_stops_the_old_one(client, stocked, shop):
    old = change(client, shop).json()["code"]
    new = client.post(f"/shops/{shop['id']}/page/new-link").json()["code"]
    assert new != old
    assert client.get(f"/public/{old}").status_code == 404
    assert client.get(f"/public/{new}").status_code == 200


@pytest.mark.parametrize(
    ("typed", "saved"),
    [("98765 43210", "919876543210"), ("+91 98765-43210", "919876543210"),
     ("09876543210", "919876543210"), ("", None), (None, None)],
)  # fmt: skip
def test_whatsapp_number(client, shop, typed, saved):
    assert change(client, shop, whatsapp=typed).json()["whatsapp"] == saved
    assert change(client, shop, whatsapp="12345").status_code == 422


def test_a_shop_with_nothing_counted(client, shop):
    page = client.get(f"/public/{change(client, shop).json()['code']}").json()
    assert (page["items"], page["checked_days_ago"]) == ([], None)
