"""What expires is what is still on the shelf (#277).

An emptied lot kept its item under "Expiring soon", and a bag that expired
yesterday left the list.
"""

from datetime import date, timedelta

import pytest

TODAY = date.today()


def _day(offset):
    return (TODAY + timedelta(days=offset)).isoformat()


@pytest.fixture
def stock(client):
    """``stock(name, purchases, uses)``: an item bought in lots and used."""

    def make(name, purchases, uses=()):
        item = client.post(
            "/inventory/items",
            json={"name": name, "category": "hop", "default_unit": "g"},
        ).json()
        for arrived, quantity, expiry, lot in purchases:
            answer = client.post(
                "/inventory/transactions/purchase",
                json={
                    "stock_item_id": item["id"],
                    "quantity": quantity,
                    "unit": "g",
                    "unit_cost": "0.05",
                    "transaction_date": f"{_day(arrived)}T12:00:00",
                    "expiry_date": expiry and _day(expiry),
                    "lot_number": lot,
                },
            )
            assert answer.status_code == 200, answer.text
        for quantity, lot in uses:
            answer = client.post(
                "/inventory/transactions/use",
                json={
                    "stock_item_id": item["id"],
                    "quantity": quantity,
                    "unit": "g",
                    "lot_number": lot,
                },
            )
            assert answer.status_code == 200, answer.text
        return item

    return make


def _expiring(client):
    body = client.get("/inventory/dashboard").json()
    assert body["expiring_soon_count"] == len(body["expiring_soon_items"])
    return [
        (item["name"], item["nearest_expiry"], item["is_expired"])
        for item in body["expiring_soon_items"]
    ]


def test_an_item_with_nothing_left_is_not_expiring(client, stock):
    stock("Used up", [(-20, 100, 5, None)], [(100, None)])
    assert _expiring(client) == []


def test_the_expired_come_first_and_say_so(client, stock):
    stock("Next week", [(-20, 100, 7, None)])
    stock("Yesterday", [(-20, 100, -1, None)])
    stock("Next year", [(-20, 100, 300, None)])
    assert _expiring(client) == [
        ("Yesterday", _day(-1), True),
        ("Next week", _day(7), False),
    ]


def test_the_older_bag_is_used_first(client, stock):
    """100 g from two bags of 100 g: the older is gone, the newer is full."""
    item = stock("Two bags", [(-60, 100, 5, None), (-10, 100, 200, None)], [(100, None)])
    assert _expiring(client) == []
    row = client.get(f"/inventory/items/{item['id']}").json()
    assert row["nearest_expiry"] == _day(200)


def test_a_use_that_names_its_lot_leaves_the_other(client, stock):
    stock("Two lots", [(-60, 100, 5, "A"), (-10, 100, 200, "B")], [(100, "B")])
    assert _expiring(client) == [("Two lots", _day(5), False)]


def test_three_tenths_used_leave_nothing(client, stock):
    stock("Tenths", [(-20, 0.3, 5, None)], [(0.1, None)] * 3)
    assert _expiring(client) == []


def test_everything_that_expires_is_listed(client, stock):
    """The list stopped at the five longest expired: the bag to use next was not on it (#440)."""
    days = [-9, -8, -7, -6, -5, -4, 1, 2, 3, 4, 5, 6]
    for day in days:
        stock(f"In {day}", [(-20, 100, day, None)])
    assert [name for name, _, _ in _expiring(client)] == [f"In {day}" for day in days]
