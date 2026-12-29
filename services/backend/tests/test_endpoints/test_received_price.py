"""The price of a received order line is put right, and the stock's cost with it."""

from decimal import Decimal

import pytest

from Database.Models.stock_ledger import StockTransaction, WantedItem


@pytest.fixture
def received(client, db_session):
    """A line of 500 g received; ``price`` is the order's with VAT at 23 %."""

    def make(price="29.52", unit_cost=0.05904, **over):
        row = WantedItem(**{
            "custom_name": "Test hop", "category": "hop", "quantity": 500, "unit": "g",
            "status": "shipped", "order_reference": "T-1", "vat_rate": Decimal("0.23"),
            "order_cost_gross": price and Decimal(price),
            "order_cost": price and (Decimal(price) / Decimal("1.23")).quantize(Decimal("0.01")),
            **over,
        })
        db_session.add(row)
        db_session.commit()
        answer = client.post(f"/inventory/wanted/{row.id}/receive", json={
            "received_quantity": 500, "unit": "g", "unit_cost": unit_cost})
        assert answer.status_code == 200, answer.text
        return answer.json()["item"]

    return make


def _correct(client, row, price):
    answer = client.put(f"/inventory/wanted/{row['id']}", json={"order_cost_gross": price})
    assert answer.status_code == 200, answer.text
    return answer.json()


def _spent(client):
    all_time = client.get("/inventory/spending").json()["all_time"]
    return all_time["gross"], all_time["ex_vat"]


def _value(client):
    return round(client.get("/inventory/dashboard").json()["total_value"], 2)


def test_the_stock_and_spending_follow_the_corrected_price(client, received):
    # 24.60 was on the invoice, and VAT was put on top of it once more.
    row = received()
    assert (row["stock_cost"], row["stock_cost_follows"]) == (29.52, True)
    assert (_spent(client), _value(client)) == ((29.52, 24.0), 29.52)

    fixed = _correct(client, row, 24.60)
    assert (fixed["status"], fixed["stock_cost"], fixed["received_quantity"]) == ("received", 24.6, 500)
    assert (_spent(client), _value(client)) == ((24.6, 20.0), 24.6)
    bought = client.get("/inventory/transactions").json()
    assert [(float(t["unit_cost"]), float(t["total_cost"]), t["quantity"]) for t in bought] == [(0.0492, 24.6, 500)]


def test_stock_with_a_cost_of_its_own_keeps_it(client, received):
    # Received at the invoice's 24.60, while the order said 29.52.
    row = received(unit_cost=0.0492)
    assert (row["stock_cost"], row["stock_cost_follows"]) == (24.6, False)
    _correct(client, row, 24.60)
    assert (_spent(client), _value(client)) == ((24.6, 20.0), 24.6)
    # Now the two agree, so the next correction moves both.
    _correct(client, row, 30)
    assert (_spent(client)[0], _value(client)) == (30, 30)


def test_a_cent_of_rounding_is_not_a_cost_of_its_own(client):
    """3.5 of 7 kg at 10.03 came: 5.02 as half of the line, and 5.01 by the unit
    cost, which is stored to eight places (1.43285714)."""
    line = client.post("/inventory/wanted", json={
        "custom_name": "Test malt", "category": "fermentable", "quantity": 7, "unit": "kg"}).json()
    shop = client.post("/suppliers", json={
        "name": "Test shop", "website_url": "https://shop.test", "country_code": "SK"}).json()
    client.post(f"/inventory/wanted/{line['id']}/order", json={"supplier_id": shop["id"], "order_cost_gross": 10.03})
    answer = client.post(f"/inventory/wanted/{line['id']}/receive", json={
        "received_quantity": 3.5, "unit": "kg", "unit_cost": 1.43285714, "rest": "to_come"})
    assert answer.status_code == 200, answer.text
    row = answer.json()["item"]
    assert (float(row["order_cost_gross"]), row["stock_cost"], row["stock_cost_follows"]) == (5.02, 5.01, True)
    assert _correct(client, row, 4.5)["stock_cost"] == 4.5
    assert _value(client) == 4.5


def test_a_line_without_a_price_gets_one(client, received):
    row = received(price=None, unit_cost=0)
    assert row["stock_cost_follows"] is True
    _correct(client, row, 24.60)
    assert (_spent(client), _value(client)) == ((24.6, 20.0), 24.6)


def test_clearing_the_price_leaves_what_the_stock_cost(client, received):
    row = received()
    _correct(client, row, None)
    assert _value(client) == 29.52


def test_two_purchases_of_one_line_are_not_shared_out(client, db_session, received):
    row = received()
    first = db_session.query(StockTransaction).one()
    client.post("/inventory/transactions/purchase", json={
        "stock_item_id": first.stock_item_id, "quantity": 100, "unit": "g", "unit_cost": 0.05,
        "order_id": row["id"]})
    fixed = _correct(client, row, 24.60)
    assert (fixed["stock_cost"], fixed["stock_cost_follows"]) == (34.52, False)
    assert _value(client) == 34.52


def test_a_shipping_line_only_changes_spending(client, db_session):
    row = WantedItem(custom_name="Delivery", category="shipping", quantity=1, status="received",
                     vat_rate=Decimal("0"), order_cost=Decimal("5"), order_cost_gross=Decimal("5"))
    db_session.add(row)
    db_session.commit()
    fixed = _correct(client, {"id": row.id}, 4)
    assert (fixed["stock_cost"], fixed["stock_cost_follows"], fixed["on_stock_ledger"]) == (None, False, False)
    assert _spent(client) == (4, 4)
