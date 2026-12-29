"""What is on hand, what it cost and what Spending says, at the edges.

Each case ends with the three figures: an order received in parts or twice, one
taken back or deleted after it was received, a purchase in another currency put
right later, and a stock count with a brew in between.
"""

from decimal import Decimal

import httpx
import pytest

from Database.Models.stock_ledger import WantedItem
from Services import currency_service
from Services.currency_service import CurrencyService


@pytest.fixture
def order(db_session):
    """An order line: 10 kg for 24.60 with VAT, 20.00 without."""

    def add(**over):
        row = WantedItem(**{
            "custom_name": "Test malt", "category": "fermentable", "quantity": 10, "unit": "kg",
            "status": "shipped", "order_reference": "T-1", "vat_rate": Decimal("0.23"),
            "order_cost": Decimal("20.00"), "order_cost_gross": Decimal("24.60"), **over,
        })
        db_session.add(row)
        db_session.commit()
        return row.id

    return add


def _receive(client, row_id, quantity=10, unit_cost=2.46, status=200, **more):
    answer = client.post(f"/inventory/wanted/{row_id}/receive", json={
        "received_quantity": quantity, "unit": "kg", "unit_cost": unit_cost, **more})
    assert answer.status_code == status, answer.text
    return answer.json()


def _figures(client):
    """(on hand, what the stock is worth, spent with VAT)"""
    items = client.get("/inventory/items").json()
    return (
        round(sum(i["current_stock"] for i in items), 6),
        round(client.get("/inventory/dashboard").json()["total_value"], 2),
        client.get("/inventory/spending").json()["all_time"]["gross"],
    )


def test_in_two_parts(client, order):
    first = _receive(client, order(), quantity=4, rest="to_come")
    assert _figures(client) == (4, 9.84, 24.6)
    _receive(client, first["rest"]["id"], quantity=6)
    assert _figures(client) == (10, 24.6, 24.6)


def test_a_second_time(client, order):
    row = order()
    _receive(client, row)
    _receive(client, row, status=409)
    assert _figures(client) == (10, 24.6, 24.6)


@pytest.mark.parametrize("undo", [
    lambda client, row: client.put(f"/inventory/wanted/{row}", json={"status": "cancelled"}),
    lambda client, row: client.delete(f"/inventory/wanted/{row}"),
])
def test_cancelled_or_deleted_after_it_was_received(client, order, undo):
    row = order()
    _receive(client, row)
    assert undo(client, row).status_code == 409
    assert _figures(client) == (10, 24.6, 24.6)


def test_a_price_typed_on_receiving_is_spent_when_the_order_had_none(client, order):
    _receive(client, order(order_cost=None, order_cost_gross=None), price_paid=True)
    assert _figures(client) == (10, 24.6, 24.6)
    assert client.get("/inventory/spending").json()["all_time"]["ex_vat"] == 20


def test_an_estimate_is_not_what_was_paid(client, order):
    _receive(client, order(order_cost=None, order_cost_gross=None))
    assert _figures(client) == (10, 24.6, 0)


def test_the_order_s_own_price_stays(client, order):
    _receive(client, order(), unit_cost=2, price_paid=True)
    assert _figures(client) == (10, 20, 24.6)


# --- a purchase in another currency, put right later ------------------------


@pytest.fixture
def ecb(monkeypatch):
    """25 CZK to the euro now, 20 in 2020; ``down`` for no answer."""

    class Ecb:
        down = False

        def __call__(self, request):
            if self.down:
                return httpx.Response(503)
            rate = 20 if request.url.params.get("endPeriod", "").startswith("2020") else 25
            return httpx.Response(200, json={"dataSets": [
                {"series": {"0:0:0:0:0": {"observations": {"0": [rate]}}}}]})

    fake = Ecb()
    monkeypatch.setattr(
        currency_service, "_currency_service", CurrencyService(transport=httpx.MockTransport(fake)))
    return fake


@pytest.fixture
def bought(client, ecb):
    """10 kg at 50 CZK, recorded as bought today: 20 euros."""
    malt = client.post("/inventory/items", json={
        "name": "Test malt", "category": "fermentable", "default_unit": "kg"}).json()["id"]
    return client.post("/inventory/transactions/purchase", json={
        "stock_item_id": malt, "quantity": 10, "unit": "kg", "unit_cost": 50, "currency": "CZK"}).json()


def _put_right(client, row, **body):
    answer = client.put(f"/inventory/transactions/{row['id']}", json=body)
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_another_day_is_another_rate(client, bought):
    assert _figures(client)[:2] == (10, 20)
    row = _put_right(client, bought, transaction_date="2020-05-04T12:00:00Z")
    assert _figures(client)[:2] == (10, 25)
    assert float(row["original_total_cost"]) == 500
    # The amount and the day together.
    _put_right(client, bought, transaction_date="2020-05-05T12:00:00Z", quantity=4, unit="kg")
    assert _figures(client)[:2] == (4, 10)


def test_the_euros_stay_when_the_rate_of_that_day_is_not_known(client, ecb, bought):
    ecb.down = True
    _put_right(client, bought, transaction_date="2020-05-04T12:00:00Z")
    assert _figures(client)[:2] == (10, 20)


# --- a stock count with a brew in between, and stock below nothing ----------


def _stock(client, name="Test malt", quantity=5, unit_cost=2):
    item = client.post("/inventory/items", json={
        "name": name, "category": "fermentable", "default_unit": "kg"}).json()["id"]
    client.post("/inventory/transactions/purchase", json={
        "stock_item_id": item, "quantity": quantity, "unit": "kg", "unit_cost": unit_cost})
    return item


def _use(client, item, quantity):
    return client.post("/inventory/transactions/use", json={
        "stock_item_id": item, "quantity": quantity, "unit": "kg"})


def _count(client, *lines):
    return client.post("/inventory/stock-count", json={"items": [
        {"stock_item_id": item, "counted_quantity": counted, "expected_quantity": expected}
        for item, counted, expected in lines]})


def test_a_count_from_before_a_brew_does_not_put_the_malt_back(client):
    item, other = _stock(client), _stock(client, "Test wheat", 3)
    _use(client, item, 4)

    answer = _count(client, (item, 5, 5), (other, 2, 3))
    assert answer.status_code == 409
    assert answer.json()["detail"] == (
        "Your stock changed after you counted: Test malt (5 → 1 kg). "
        "Nothing was saved. Load the list again and count these once more."
    )
    assert _figures(client)[0] == 4

    assert _count(client, (item, 1, 1), (other, 2, 3)).status_code == 200
    assert _figures(client)[0] == 3


def test_a_count_of_what_is_there_is_saved_whenever_it_was_made(client):
    item = _stock(client)
    _use(client, item, 4)
    assert _count(client, (item, 1, 5)).status_code == 200


def test_saving_the_same_count_twice_changes_nothing(client):
    item = _stock(client)
    assert [_count(client, (item, 4, 5)).status_code for _ in range(2)] == [200, 200]
    assert _figures(client)[0] == 4


def test_stock_below_nothing_does_not_lower_the_value_of_the_rest(client):
    item = _stock(client)
    _stock(client, "Test wheat", 3)
    _use(client, item, 7)
    dashboard = client.get("/inventory/dashboard").json()
    assert dashboard["total_value"] == 6
    assert dashboard["category_breakdown"]["fermentable"] == {"count": 2, "value": 6}
