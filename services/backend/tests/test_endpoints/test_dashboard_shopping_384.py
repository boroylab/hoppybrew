"""The dashboard counts an item of the shopping list as the list does (#384)."""

from decimal import Decimal

from Database.Models.Suppliers.supplier import ScrapingSupplier, SupplierProduct


def _expected(client):
    return client.get("/dashboard/summary").json()["figures"]["stock"]["shopping_estimated_cost"]


def _shop(db):
    shop = ScrapingSupplier(name="Test shop", website_url="https://shop.example", country_code="SK")
    db.add(shop)
    db.commit()
    return shop.id


def _wanted(client, **over):
    return client.post("/inventory/wanted", json={
        "custom_name": "Pump", "category": "equipment", "quantity": 1, **over}).json()["id"]


def test_what_was_paid_counts_before_the_estimate(client, db_session):
    shop, pump = _shop(db_session), _wanted(client, estimated_cost=10)
    assert _expected(client) == 10
    client.post(f"/inventory/wanted/{pump}/order", json={"supplier_id": shop, "order_cost_gross": 150})
    assert _expected(client) == 150


def test_free_is_a_price_and_a_discount_is_money_back(client, db_session):
    shop = _shop(db_session)
    for category, estimate, cost in (("misc", 5, 0), ("equipment", 10, 150), ("discount", None, 20)):
        line = _wanted(client, category=category, estimated_cost=estimate)
        client.post(f"/inventory/wanted/{line}/order", json={"supplier_id": shop, "order_cost_gross": cost})
    assert _expected(client) == 130


def test_the_shops_price_counts_when_there_is_no_estimate(client, db_session):
    product = SupplierProduct(
        supplier_id=_shop(db_session), name="Malt", product_url="https://shop.example/malt",
        price=Decimal("3.00"), package_size="1", package_unit="kg", package_size_value=1000)
    db_session.add(product)
    db_session.commit()
    _wanted(client, product_id=product.id, quantity=1500, unit="g")
    assert _expected(client) == 4.5
