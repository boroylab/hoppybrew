"""Receiving part of an order line keeps the rest open (#271).

500 g ordered, 200 g arrived: the line became received, the other 300 g were
open nowhere, and Spending counted all of it while the stock got a part.
"""

from decimal import Decimal

import pytest

from Database.Models.stock_ledger import StockTransaction, WantedItem
from Database.Models.Suppliers.supplier import ScrapingSupplier, SupplierProduct

COSTS = ("estimated_cost", "order_cost", "order_cost_gross", "original_cost_gross")


@pytest.fixture
def line(db_session):
    """An order line, 500 g of a hop for 20.01 without VAT unless told otherwise."""

    def add(**over):
        shop = ScrapingSupplier(name="Test shop", website_url="https://shop.example", country_code="SK")
        db_session.add(shop)
        db_session.flush()
        row = WantedItem(**{
            "custom_name": "Test hop", "category": "hop", "quantity": 500, "unit": "g", "status": "shipped",
            "order_reference": "T-1", "ordered_from_supplier_id": shop.id, "tracking_number": "TRK-1",
            "notes": "Keep cold", "order_cost": Decimal("20.01"), "order_cost_gross": Decimal("24.61"),
            "estimated_cost": Decimal("25.00"), "vat_rate": Decimal("0.23"), **over,
        })
        db_session.add(row)
        db_session.commit()
        return row.id

    return add


@pytest.fixture
def receive(client, db_session):
    def send(row_id, quantity=200, unit="g", **more):
        answer = client.post(
            f"/inventory/wanted/{row_id}/receive",
            json={"received_quantity": quantity, "unit": unit, "unit_cost": 0.05, **more},
        )
        assert answer.status_code == 200, answer.text
        db_session.expire_all()
        return answer.json()

    return send


def _row(db, row_id):
    return db.query(WantedItem).filter(WantedItem.id == row_id).one()


def test_the_rest_stays_open_on_the_same_order(client, db_session, line, receive):
    answer = receive(line(), rest="to_come")
    came, open_line = _row(db_session, answer["wanted_item_id"]), _row(db_session, answer["rest"]["id"])

    assert (came.status, came.quantity, came.received_quantity) == ("received", 200, 200)
    assert (open_line.status, open_line.quantity, open_line.unit) == ("shipped", 300, "g")
    for field in ("order_reference", "ordered_from_supplier_id", "tracking_number", "notes", "custom_name", "vat_rate"):
        assert getattr(open_line, field) == getattr(came, field), field
    assert open_line.received_at is None and open_line.received_quantity is None

    # When it comes, it goes into the same stock item.
    second = receive(open_line.id, 300)
    assert second["stock_item_id"] == answer["stock_item_id"] and second["rest"] is None
    held = client.get(f"/inventory/items/{answer['stock_item_id']}").json()["current_stock"]
    assert held == 500


def test_the_two_lines_cost_what_the_one_did(client, db_session, line, receive):
    row_id = line(original_cost_gross=Decimal("9999.99"), currency="HUF")
    spent = client.get("/inventory/spending").json()["all_time"]
    answer = receive(row_id, rest="to_come")
    came, left = _row(db_session, row_id), _row(db_session, answer["rest"]["id"])

    assert [getattr(came, f) for f in COSTS] == [Decimal(c) for c in ("10.00", "8.00", "9.84", "4000.00")]
    assert [getattr(came, f) + getattr(left, f) for f in COSTS] == [
        Decimal(c) for c in ("25.00", "20.01", "24.61", "9999.99")
    ]
    now = client.get("/inventory/spending").json()["all_time"]
    assert (now["gross"], now["ex_vat"], now["orders"]) == (spent["gross"], spent["ex_vat"], spent["orders"])
    assert spent["gross"] == 24.61


def test_what_does_not_come_and_is_not_charged_is_not_spent(db_session, line, receive):
    row_id = line()
    assert receive(row_id, rest="not_paid")["rest"] is None
    row = _row(db_session, row_id)
    assert (row.status, row.quantity, row.received_quantity) == ("received", 500, 200)
    assert (row.order_cost, row.order_cost_gross) == (Decimal("8.00"), Decimal("9.84"))
    assert db_session.query(WantedItem).count() == 1


def test_what_was_paid_for_stays_paid(db_session, line, receive):
    row_id = line()
    assert receive(row_id, rest="paid")["rest"] is None
    assert _row(db_session, row_id).order_cost == Decimal("20.01")


def test_all_of_it_leaves_no_rest(db_session, line, receive):
    row_id = line(quantity=1, unit="lb")
    assert receive(row_id, 453.6, rest="to_come")["rest"] is None
    assert _row(db_session, row_id).order_cost == Decimal("20.01")


def test_a_client_that_does_not_say_gets_what_it_always_got(db_session, line, receive):
    row_id = line()
    assert receive(row_id)["rest"] is None
    row = _row(db_session, row_id)
    assert (row.quantity, row.order_cost) == (500, Decimal("20.01"))
    assert db_session.query(StockTransaction).count() == 1


def test_packs_are_compared_with_grams(db_session, line, receive):
    row_id = line(quantity=3, unit="pkg")
    row = _row(db_session, row_id)
    product = SupplierProduct(
        supplier_id=row.ordered_from_supplier_id, product_url="https://shop.example/hop", name="Test hop 100 g",
        category="hops", price=Decimal("8.20"), package_size="100g", package_unit="g", package_size_value=100,
    )
    db_session.add(product)
    db_session.flush()
    row.product_id = product.id
    db_session.commit()

    answer = receive(row_id, 200, rest="to_come")
    assert _row(db_session, row_id).quantity == 2
    assert (answer["rest"]["quantity"], answer["rest"]["unit"]) == (1, "pkg")


def test_the_rest_of_a_line_never_ordered_stays_on_the_list(db_session, line, receive):
    row_id = line(status="wanted", vat_rate=None, order_cost=None, order_cost_gross=None, order_reference=None)
    rest = receive(row_id, rest="to_come")["rest"]
    assert (rest["status"], rest["quantity"], rest["vat_rate"]) == ("wanted", 300, None)


def test_another_answer_is_refused(client, line):
    answer = client.post(
        f"/inventory/wanted/{line()}/receive",
        json={"received_quantity": 1, "unit": "g", "unit_cost": 0, "rest": "maybe"},
    )
    assert answer.status_code == 422


# --- the price of what is bought again (#345): 500 g for 30.00 is 6.00 per 100 g ---

def _prices(client):
    (thing,) = client.get("/inventory/spending").json()["bought_again"]
    return thing["per"], [order["gross"] for order in thing["orders"]]


@pytest.fixture
def second_order(client, line, receive):
    """500 g for 30.00, twice; all of the first came, and 200 g of the second."""

    def send(quantity=200, unit="g", unit_cost=0.06, first=None, **more):
        own = {"order_cost": Decimal("30.00"), "order_cost_gross": Decimal("30.00"), "vat_rate": 0, **(first or {})}
        row_id = line(**own)
        shop = client.get(f"/inventory/wanted/{row_id}").json()["ordered_from_supplier_id"]
        receive(row_id, 500, unit_cost=0.06)
        again = client.post("/inventory/wanted", json={"custom_name": "Test hop", "category": "hop",
                                                       "quantity": 500, "unit": "g"}).json()["id"]
        client.post(f"/inventory/wanted/{again}/order", json={
            "supplier_id": shop, "order_reference": "T-2", "order_cost_gross": 30})
        receive(again, quantity, unit, unit_cost=unit_cost, **more)
        return again

    return send


@pytest.mark.parametrize("rest", ["not_paid", "paid", "to_come"])
def test_a_part_delivery_at_the_same_price_is_the_same_price(client, second_order, rest):
    second_order(rest=rest)
    assert _prices(client) == ({"quantity": 100, "unit": "g"}, [6.0, 6.0])


def test_received_in_another_unit_and_at_a_corrected_cost(client, second_order):
    # The invoice says 0.065 a gram, so the stock got 13.00 and the line has 12.00.
    second_order(0.2, "kg", 65, rest="not_paid")
    assert _prices(client)[1] == [6.0, 6.0]


def test_a_price_corrected_afterwards(client, second_order):
    row_id = second_order(rest="not_paid")
    client.put(f"/inventory/wanted/{row_id}", json={"order_cost_gross": 14})
    assert _prices(client)[1] == [6.0, 7.0]  # 14.00 for the 200 g that came


def test_a_part_delivery_nothing_tells_the_price_of_is_not_compared(client, db_session, second_order):
    row_id = second_order(rest="not_paid")
    db_session.query(StockTransaction).filter(StockTransaction.order_id == row_id).delete()
    db_session.commit()
    assert client.get("/inventory/spending").json()["bought_again"] == []
