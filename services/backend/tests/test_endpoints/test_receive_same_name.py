"""What is received is added to the item that is kept under that name.

A line with a name of its own made a new stock item every time it was
received, so the second bag of the same malt stood beside the first one.

All fixtures are made up.
"""

from decimal import Decimal

import pytest

from Database.Models.stock_ledger import StockItem, StockTransaction, WantedItem
from Database.Models.Suppliers.supplier import ScrapingSupplier, SupplierProduct


@pytest.fixture
def receive(client, db_session):
    def send(quantity=200, unit="g", unit_cost=0.05, line=None, **more):
        row = WantedItem(**{
            "custom_name": "Test hop", "category": "hop", "quantity": quantity, "unit": unit,
            "status": "ordered", **(line or {}),
        })
        db_session.add(row)
        db_session.commit()
        answer = client.post(
            f"/inventory/wanted/{row.id}/receive",
            json={"received_quantity": quantity, "unit": unit, "unit_cost": unit_cost, **more},
        )
        assert answer.status_code == 200, answer.text
        db_session.expire_all()
        return answer.json()["stock_item_id"]

    return send


@pytest.fixture
def product(db_session):
    shop = ScrapingSupplier(name="Test shop", website_url="https://shop.example", country_code="SK")
    db_session.add(shop)
    db_session.flush()
    row = SupplierProduct(
        supplier_id=shop.id, name="Test hop", category="hops", product_url="https://shop.example/hop",
        price=Decimal("5.00"), currency="EUR",
    )
    db_session.add(row)
    db_session.commit()
    return {"custom_name": None, "product_id": row.id}


def _held(client, item_id):
    return client.get(f"/inventory/items/{item_id}").json()["current_stock"]


def test_the_same_name_adds_to_the_item_there_is(client, db_session, receive):
    first = receive(200, unit_cost=0.05, lot_number="A", expiry_date="2027-05-01")
    second = receive(
        1, "kg", 40, line={"custom_name": " test  HOP "}, lot_number="B", expiry_date="2028-05-01",
    )

    assert second == first
    assert _held(client, first) == 1200
    # The price, the lot and the date are kept with each purchase.
    bought = db_session.query(StockTransaction).order_by(StockTransaction.id).all()
    assert [(t.lot_number, str(t.expiry_date), float(t.total_cost)) for t in bought] == [
        ("A", "2027-05-01", 10.0), ("B", "2028-05-01", 40.0),
    ]


@pytest.mark.parametrize("other", [
    {"unit": "pcs"},
    {"line": {"category": "fermentable"}},
    {"line": {"custom_name": "Test hop 2025"}},
    {"stock_item_name": "Test hop for the festival"},
    {"storage_location": "Cellar"},
])
def test_something_else_stays_on_its_own(client, db_session, receive, other):
    first = receive(200, storage_location="Freezer")
    assert receive(200, **other) != first
    assert _held(client, first) == 200


def test_the_name_typed_when_receiving_is_the_one_looked_for(receive):
    first = receive(line={"custom_name": "Whole cones"})
    assert receive(stock_item_name="Whole cones") == first


def test_an_item_taken_off_the_list_comes_back(db_session, receive):
    first = receive()
    db_session.query(StockItem).update({"is_active": False})
    db_session.commit()
    assert receive() == first
    assert db_session.query(StockItem).one().is_active is True


def test_a_product_joins_the_item_that_had_only_its_name(client, db_session, receive, product):
    first = receive(200)
    assert receive(300, line=product) == first
    assert _held(client, first) == 500
    # From here on it is found by the product.
    assert db_session.query(StockItem).one().product_id == product["product_id"]


def test_two_products_of_the_same_name_stay_apart(db_session, receive, product):
    """A batch finds its stock by the product."""
    first = receive(line=product)
    twin = SupplierProduct(
        supplier_id=db_session.query(ScrapingSupplier).one().id, name="Test hop", category="hops",
        product_url="https://shop.example/hop-2", price=Decimal("6.00"), currency="EUR",
    )
    db_session.add(twin)
    db_session.commit()
    assert receive(line={"custom_name": None, "product_id": twin.id}) != first
