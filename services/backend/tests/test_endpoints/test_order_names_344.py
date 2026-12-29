"""An old order keeps its names when a product, a shop or a stock item goes (#344)."""

from decimal import Decimal

import pytest

from Database.Models.stock_ledger import StockItem, StockTransaction, WantedItem
from Database.Models.Suppliers.supplier import ScrapingSupplier, SupplierProduct
from Database.timestamps import utc_now


def _shop(db, name, country="SK"):
    shop = ScrapingSupplier(
        name=name, website_url=f"https://{name[-1].lower()}.example", country_code=country)
    db.add(shop)
    db.commit()
    return shop.id


def _product(db, shop_id, name, category="malt"):
    product = SupplierProduct(
        supplier_id=shop_id, name=name, category=category, price=Decimal("30"),
        product_url=f"https://shop.example/{shop_id}/{name}",
        package_size="25", package_unit="kg", package_size_value=25)
    db.add(product)
    db.commit()
    return product.id


def _order(client, product_id, shop_id, reference, cost):
    line = client.post(f"/inventory/wanted/from-product/{product_id}", params={"quantity": 1}).json()
    answer = client.post(f"/inventory/wanted/{line['id']}/order", json={
        "supplier_id": shop_id, "order_reference": reference, "order_cost_gross": cost})
    assert answer.status_code == 200, answer.text
    return line["id"]


def _line(client, line_id):
    return client.get(f"/inventory/wanted/{line_id}").json()


def test_an_order_keeps_the_name_of_a_deleted_product(client, db_session):
    shop = _shop(db_session, "Shop A")
    product = _product(db_session, shop, "Pale malt")
    line = _order(client, product, shop, "1001", 30)

    assert client.delete(f"/supplier-products/{product}").status_code == 204

    after = _line(client, line)
    assert (after["custom_name"], after["category"]) == ("Pale malt", "fermentable")
    assert (after["product_id"], after["supplier_name"]) == (None, "Shop A")
    assert (after["order_cost_gross"], after["order_reference"]) == ("30.00", "1001")


def test_a_name_somebody_typed_stays(client, db_session):
    shop = _shop(db_session, "Shop A")
    product = _product(db_session, shop, "Pale malt")
    line = _order(client, product, shop, "1001", 30)
    client.put(f"/inventory/wanted/{line}", json={"custom_name": "The good malt"})
    client.delete(f"/supplier-products/{product}")
    assert _line(client, line)["custom_name"] == "The good malt"


def test_two_deleted_shops_keep_their_names_and_their_orders_apart(client, db_session):
    lines = {}
    for name, cost, country in (("Shop A", 30, "SK"), ("Shop B", 45, "CZ")):
        shop = _shop(db_session, name, country)
        product = _product(db_session, shop, f"Malt of {name}")
        lines[name] = _order(client, product, shop, "1001", cost)
        assert client.delete(f"/suppliers/{shop}").status_code == 204

    for name, line in lines.items():
        after = _line(client, line)
        assert after["custom_name"] == f"Malt of {name}"
        assert after["supplier_name"] == after["gone_supplier_name"] == name
        assert after["ordered_from_supplier_id"] is None

    summary = client.get("/inventory/spending").json()
    assert summary["all_time"]["orders"] == 2
    assert [(s["label"], s["gross"], s["country"], s["orders"]) for s in summary["by_supplier"]] == [
        ("Shop B", 45.0, "CZ", 1), ("Shop A", 30.0, "SK", 1)]
    assert {c["label"]: c["gross"] for c in summary["by_country"]} == {"CZ": 45.0, "SK": 30.0}


def test_what_was_bought_again_is_still_listed(client, db_session):
    for name in ("Shop A", "Shop B"):
        shop = _shop(db_session, name)
        product = _product(db_session, shop, "Pale malt")
        _order(client, product, shop, "1", 30)
        _order(client, product, shop, "2", 33)
        client.delete(f"/suppliers/{shop}")
    again = client.get("/inventory/spending").json()["bought_again"]
    assert sorted((t["name"], t["supplier"], [o["gross"] for o in t["orders"]]) for t in again) == [
        ("Pale malt", "Shop A", [30.0, 33.0]), ("Pale malt", "Shop B", [30.0, 33.0])]


def test_a_shopping_list_item_still_says_what_to_buy(client, db_session):
    shop = _shop(db_session, "Shop A")
    product = _product(db_session, shop, "Pale malt")
    line = client.post(f"/inventory/wanted/from-product/{product}").json()["id"]
    client.delete(f"/suppliers/{shop}")
    after = _line(client, line)
    assert (after["custom_name"], after["supplier_name"]) == ("Pale malt", "Shop A")

    other = _shop(db_session, "Shop C")
    ordered = client.post(f"/inventory/wanted/{line}/order", json={"supplier_id": other}).json()
    assert (ordered["supplier_name"], ordered["gone_supplier_name"]) == ("Shop C", None)


def test_the_shop_can_be_set_and_emptied_afterwards(client, db_session):
    shop = _shop(db_session, "Shop A")
    line = _order(client, _product(db_session, shop, "Pale malt"), shop, "1001", 30)
    client.delete(f"/suppliers/{shop}")
    after = client.put(f"/inventory/wanted/{line}", json={"ordered_from_supplier_id": None}).json()
    assert (after["supplier_name"], after["gone_supplier_name"]) == (None, None)


def test_a_line_of_a_deleted_stock_item_keeps_its_name(client, db_session):
    item = StockItem(name="Old hops", category="hop", default_unit="g")
    db_session.add(item)
    db_session.commit()
    line = client.post("/inventory/wanted", json={"stock_item_id": item.id, "quantity": 1}).json()["id"]
    assert client.delete(f"/inventory/items/{item.id}").status_code == 200
    after = _line(client, line)
    assert (after["custom_name"], after["category"], after["stock_item_id"]) == ("Old hops", "hop", None)


def test_received_after_the_shop_is_gone(client, db_session):
    shop = _shop(db_session, "Shop A")
    line = _order(client, _product(db_session, shop, "Pale malt"), shop, "1001", 30)
    client.delete(f"/suppliers/{shop}")
    answer = client.post(f"/inventory/wanted/{line}/receive", json={
        "received_quantity": 10, "unit": "kg", "unit_cost": 1.2, "rest": "to_come"})
    assert answer.status_code == 200, answer.text
    bought = db_session.query(StockTransaction).one()
    assert (bought.supplier_id, bought.supplier_name) == (None, "Shop A")
    assert answer.json()["item"]["stock_item_name"] == "Pale malt"


def test_the_rest_of_a_part_delivery_belongs_to_the_same_gone_shop(client, db_session):
    line = client.post("/inventory/wanted", json={"custom_name": "Hops", "quantity": 500, "unit": "g"}).json()["id"]
    shop = _shop(db_session, "Shop A")
    client.post(f"/inventory/wanted/{line}/order", json={
        "supplier_id": shop, "order_reference": "1001", "order_cost_gross": 30})
    client.delete(f"/suppliers/{shop}")
    rest = client.post(f"/inventory/wanted/{line}/receive", json={
        "received_quantity": 200, "unit": "g", "unit_cost": 0.06, "rest": "to_come"}).json()["rest"]
    assert (rest["supplier_name"], rest["gone_supplier_name"]) == ("Shop A", "Shop A")


def test_renaming_the_order_of_one_deleted_shop_leaves_the_other(client, db_session):
    for name in ("Shop A", "Shop B"):
        shop = _shop(db_session, name)
        _order(client, _product(db_session, shop, "Pale malt"), shop, "1001", 30)
        client.delete(f"/suppliers/{shop}")
    body = {"reference": "1001", "supplier_id": None, "new_reference": "A-1"}
    assert client.post("/inventory/orders/rename", json=body).status_code == 404
    renamed = client.post("/inventory/orders/rename", json={**body, "gone_supplier_name": "Shop A"})
    assert renamed.json()["rows"] == 1
    db_session.expire_all()
    assert {w.gone_supplier_name: w.order_reference for w in db_session.query(WantedItem)} == {
        "Shop A": "A-1", "Shop B": "1001"}


@pytest.fixture
def used(client, db_session):
    """Two lines of one order, one without a number, one still to be bought."""
    shop = _shop(db_session, "Shop A")
    product = _product(db_session, shop, "Pale malt")
    _order(client, product, shop, "1001", 30)
    _order(client, product, shop, "1001", 31)
    _order(client, product, shop, None, 32)
    client.post(f"/inventory/wanted/from-product/{product}")
    return shop, product


def test_the_question_before_deleting_counts_the_orders(client, used):
    shop, product = used
    assert client.get(f"/supplier-products/{product}/uses").json() == {"orders": 2, "shopping_items": 1}
    impact = client.get(f"/suppliers/{shop}/delete-impact").json()
    assert (impact["orders"], impact["shopping_items"]) == (2, 1)


def test_a_purchase_without_the_shops_name_gets_it(client, db_session):
    shop, other = _shop(db_session, "Shop A"), _shop(db_session, "Shop B")
    item = StockItem(name="Hops", category="hop", default_unit="g")
    db_session.add(item)
    db_session.flush()
    for supplier_id, name in ((shop, None), (shop, "As it was called"), (other, None)):
        db_session.add(StockTransaction(
            stock_item_id=item.id, transaction_type="purchase", quantity=1, unit="g",
            supplier_id=supplier_id, supplier_name=name, transaction_date=utc_now()))
    db_session.commit()
    client.delete(f"/suppliers/{shop}")
    db_session.expire_all()
    names = [t.supplier_name for t in db_session.query(StockTransaction).order_by(StockTransaction.id)]
    assert names == ["Shop A", "As it was called", None]
