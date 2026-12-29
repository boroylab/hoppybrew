"""Stock counted in what it comes in, and an item and a purchase put right (#274).

- A stock item made from a shop's product was counted in grams unless it was
  malt or yeast, so a hydrometer weighed "1 g" and 100 ml of lactic acid was
  refused.
- Changing an item's unit only changed the word: 5000 g became 5000 kg.
- A purchase entered wrong could not be corrected or taken out.
"""

from datetime import datetime

import pytest

from Database.Models.stock_ledger import StockItem, StockTransaction, WantedItem
from Database.Models.Suppliers.supplier import ScrapingSupplier, SupplierProduct


def _product(db, name, category, size=None, unit=None, value=None):
    supplier = db.query(ScrapingSupplier).first()
    if supplier is None:
        supplier = ScrapingSupplier(
            name="Test Shop", website_url="https://shop.example", country_code="SK", currency="EUR",
        )
        db.add(supplier)
        db.commit()
    product = SupplierProduct(
        supplier_id=supplier.id, product_url=f"https://shop.example/{name.replace(' ', '-')}",
        name=name, category=category, price=9.9,
        package_size=size, package_unit=unit, package_size_value=value,
    )
    db.add(product)
    db.commit()
    return product


@pytest.mark.parametrize("name, category, pack, counted_in", [
    ("Hydrometer", "equipment", (None, None, None), "pcs"),
    ("Kettle 30 l", "equipment", ("30 l", "l", 30000), "pcs"),
    ("Crown caps", "consumable", ("100", "pcs", 100), "pcs"),
    ("Crown caps gold", "consumable", (None, None, None), "pcs"),
    ("Lactic acid 80 %", "misc", ("100 ml", "ml", 100), "ml"),
    ("Lactic acid 80 % 100 ml", "misc", (None, None, None), "ml"),
    ("Sanitiser", "consumable", ("1 l", "l", 1000), "ml"),
    ("Gypsum", "misc", ("250 g", "g", 250), "g"),
    ("Coriander", "misc", (None, None, None), "g"),
    ("Clarifier tablets", "misc", ("10", "piece", 10), "pcs"),
    ("Cascade", "hop", ("100 g", "g", 100), "g"),
    ("Hop extract", "hop", ("10 ml", "ml", 10), "ml"),
    ("Pale malt", "malt", ("25 kg", "kg", 25000), "kg"),
    ("Caramel malt", "malt", ("500 g", "g", 500), "kg"),
    ("Ale yeast", "yeast", ("11.5 g", "g", 11.5), "pkg"),
])
def test_a_product_is_counted_in_what_it_comes_in(client, db_session, name, category, pack, counted_in):
    product = _product(db_session, name, category, *pack)

    answer = client.post(f"/inventory/items/from-product/{product.id}")

    assert answer.status_code == 200, answer.text
    assert answer.json()["default_unit"] == counted_in


def _item(client, unit="g", **more):
    answer = client.post(
        "/inventory/items", json={"name": "Test item", "category": "misc", "default_unit": unit, **more}
    )
    assert answer.status_code == 200, answer.text
    return answer.json()["id"]


def _buy(client, item_id, quantity=100, unit="g", unit_cost=0.05, **more):
    answer = client.post("/inventory/transactions/purchase", json={
        "stock_item_id": item_id, "quantity": quantity, "unit": unit, "unit_cost": unit_cost, **more,
    })
    assert answer.status_code == 200, answer.text
    return answer.json()


def _read(client, item_id):
    return client.get(f"/inventory/items/{item_id}?include_transactions=true").json()


class TestChangingTheUnit:
    def test_grams_to_kilograms_converts_the_amounts_and_their_price(self, client):
        item_id = _item(client, reorder_point=1000, reorder_quantity=5000)
        _buy(client, item_id, 5000, unit_cost=0.002)
        client.post("/inventory/transactions/use", json={
            "stock_item_id": item_id, "quantity": 1500, "unit": "g",
        })

        answer = client.put(f"/inventory/items/{item_id}", json={"default_unit": "kg"})

        assert answer.status_code == 200, answer.text
        item = _read(client, item_id)
        assert (item["current_stock"], item["default_unit"]) == (3.5, "kg")
        assert (item["reorder_point"], item["reorder_quantity"]) == (1.0, 5.0)
        assert float(item["average_cost"]) == 2.0
        rows = item["recent_transactions"]
        assert {(row["quantity"], row["unit"]) for row in rows} == {(5.0, "kg"), (-1.5, "kg")}
        assert [float(r["total_cost"]) for r in rows if r["total_cost"] is not None] == [10.0]

    def test_grams_to_pieces_asks_how_many_one_is(self, client):
        item_id = _item(client)
        _buy(client, item_id)

        answer = client.put(f"/inventory/items/{item_id}", json={"default_unit": "pcs"})

        assert answer.status_code == 422
        assert "g cannot be converted to pcs" in answer.json()["detail"]
        item = _read(client, item_id)
        assert (item["current_stock"], item["default_unit"]) == (100, "g")

    def test_with_the_answer_the_amounts_are_converted(self, client):
        """A pack of 2 pieces per old unit: 100 g at 0.05 is 200 pieces at 0.025."""
        item_id = _item(client, reorder_point=10)
        _buy(client, item_id)

        answer = client.put(
            f"/inventory/items/{item_id}", json={"default_unit": "pcs", "unit_factor": 2}
        )

        assert answer.status_code == 200, answer.text
        item = _read(client, item_id)
        assert (item["current_stock"], item["default_unit"]) == (200, "pcs")
        assert item["reorder_point"] == 20
        assert float(item["average_cost"]) == 0.025
        assert float(item["recent_transactions"][0]["total_cost"]) == 5.0

    def test_what_was_paid_in_another_currency_goes_along(self, client, db_session):
        item_id = _item(client)
        _buy(client, item_id, 1000, unit_cost=0.1, currency="CZK")

        client.put(f"/inventory/items/{item_id}", json={"default_unit": "kg"})

        row = db_session.query(StockTransaction).filter_by(stock_item_id=item_id).one()
        assert (float(row.original_unit_cost), float(row.original_total_cost)) == (100.0, 100.0)

    def test_an_item_nothing_was_written_for_just_changes(self, client):
        item_id = _item(client)
        answer = client.put(f"/inventory/items/{item_id}", json={"default_unit": "pcs"})
        assert answer.status_code == 200
        assert answer.json()["default_unit"] == "pcs"

    def test_the_same_change_sent_twice_converts_once(self, client):
        item_id = _item(client)
        _buy(client, item_id)
        change = {"default_unit": "pcs", "unit_factor": 2}
        for _ in range(2):
            assert client.put(f"/inventory/items/{item_id}", json=change).status_code == 200
        assert _read(client, item_id)["current_stock"] == 200

    def test_a_reorder_point_sent_along_is_in_the_new_unit(self, client):
        item_id = _item(client, reorder_point=1000)
        _buy(client, item_id, 5000)
        client.put(f"/inventory/items/{item_id}", json={"default_unit": "kg", "reorder_point": 2})
        assert _read(client, item_id)["reorder_point"] == 2

    @pytest.mark.parametrize("factor", [0, -1])
    def test_one_of_them_cannot_be_none_of_the_other(self, client, factor):
        item_id = _item(client)
        answer = client.put(
            f"/inventory/items/{item_id}", json={"default_unit": "pcs", "unit_factor": factor}
        )
        assert answer.status_code == 422


class TestCorrectingAPurchase:
    def test_the_amount_and_the_price(self, client):
        item_id = _item(client)
        bought = _buy(client, item_id, 1000, unit_cost=0.05, lot_number="L1", notes="shelf 2")

        answer = client.put(
            f"/inventory/transactions/{bought['id']}",
            json={"quantity": 0.1, "unit": "kg", "unit_cost": 40},
        )

        assert answer.status_code == 200, answer.text
        row = answer.json()
        assert (row["quantity"], row["unit"]) == (100, "g")
        assert (float(row["unit_cost"]), float(row["total_cost"])) == (0.04, 4.0)
        # What was not sent stays.
        assert (row["lot_number"], row["notes"]) == ("L1", "shelf 2")
        assert row["transaction_date"] == bought["transaction_date"]
        assert _read(client, item_id)["current_stock"] == 100

    def test_only_the_lot_leaves_the_money_alone(self, client, db_session):
        """An imported total need not be its rounded unit cost times the amount."""
        item_id = _item(client)
        bought = _buy(client, item_id, 100, unit_cost=0.05)
        row = db_session.get(StockTransaction, bought["id"])
        row.total_cost = 5.01
        db_session.commit()

        answer = client.put(f"/inventory/transactions/{bought['id']}", json={
            "quantity": 100, "unit": "g", "unit_cost": 0.05, "lot_number": "L2",
        })

        assert float(answer.json()["total_cost"]) == 5.01
        assert answer.json()["lot_number"] == "L2"

    def test_another_amount_keeps_the_euro_price_a_foreign_one_was_worked_out_at(
        self, client, db_session
    ):
        item_id = _item(client)
        bought = _buy(client, item_id, 100, unit_cost=2.5, currency="CZK")
        row = db_session.get(StockTransaction, bought["id"])
        row.unit_cost, row.total_cost = 0.11, 11  # a rate nobody has today
        db_session.commit()

        answer = client.put(f"/inventory/transactions/{bought['id']}", json={
            "quantity": 200, "unit": "g", "unit_cost": 2.5, "currency": "CZK",
        }).json()

        assert (float(answer["unit_cost"]), float(answer["total_cost"])) == (0.11, 22.0)
        assert float(answer["original_total_cost"]) == 500.0

    def test_a_foreign_price_that_was_in_euros_leaves_nothing_foreign(self, client):
        item_id = _item(client)
        bought = _buy(client, item_id, 100, unit_cost=2, currency="CZK")
        answer = client.put(
            f"/inventory/transactions/{bought['id']}", json={"unit_cost": 2, "currency": "EUR"}
        ).json()
        assert (float(answer["unit_cost"]), float(answer["total_cost"])) == (2.0, 200.0)
        assert (answer["original_unit_cost"], answer["original_total_cost"]) == (None, None)

    def test_a_unit_the_item_is_not_counted_in(self, client):
        item_id = _item(client)
        bought = _buy(client, item_id)
        answer = client.put(
            f"/inventory/transactions/{bought['id']}", json={"quantity": 1, "unit": "pcs"}
        )
        assert answer.status_code == 422
        assert _read(client, item_id)["current_stock"] == 100

    def test_the_received_order_says_the_same(self, client, db_session):
        wanted = client.post("/inventory/wanted", json={
            "custom_name": "Test hop", "category": "hop", "quantity": 1000, "unit": "g",
        }).json()
        received = client.post(f"/inventory/wanted/{wanted['id']}/receive", json={
            "received_quantity": 1000, "unit": "g", "unit_cost": 0.05,
        }).json()

        answer = client.put(
            f"/inventory/transactions/{received['transaction_id']}", json={"quantity": 100, "unit": "g"}
        )

        assert answer.status_code == 200, answer.text
        db_session.expire_all()
        row = db_session.get(WantedItem, wanted["id"])
        assert (row.received_quantity, row.received_unit, row.status) == (100, "g", "received")

    def test_a_use_is_not_a_purchase(self, client):
        item_id = _item(client)
        _buy(client, item_id)
        use = client.post("/inventory/transactions/use", json={
            "stock_item_id": item_id, "quantity": 10, "unit": "g",
        }).json()
        assert client.put(
            f"/inventory/transactions/{use['id']}", json={"quantity": 5, "unit": "g"}
        ).status_code == 409
        assert client.delete(f"/inventory/transactions/{use['id']}").status_code == 409
        assert _read(client, item_id)["current_stock"] == 90

    def test_one_that_is_not_there(self, client):
        assert client.put("/inventory/transactions/999", json={"quantity": 1}).status_code == 404
        assert client.delete("/inventory/transactions/999").status_code == 404


class TestTakingAPurchaseOut:
    def test_it_is_gone_and_so_is_its_stock(self, client):
        item_id = _item(client)
        _buy(client, item_id, 100)
        twice = _buy(client, item_id, 100)

        assert client.delete(f"/inventory/transactions/{twice['id']}").status_code == 200

        item = _read(client, item_id)
        assert item["current_stock"] == 100
        assert len(item["recent_transactions"]) == 1

    def test_its_order_stays_received(self, client, db_session):
        wanted = client.post("/inventory/wanted", json={
            "custom_name": "Test hop", "category": "hop", "quantity": 1, "unit": "pcs",
        }).json()
        received = client.post(f"/inventory/wanted/{wanted['id']}/receive", json={
            "received_quantity": 1, "unit": "pcs", "unit_cost": 5,
        }).json()

        client.delete(f"/inventory/transactions/{received['transaction_id']}")

        db_session.expire_all()
        assert db_session.get(WantedItem, wanted["id"]).status == "received"
        assert db_session.query(StockItem).count() == 1


def test_an_imported_use_is_still_shown_once_after_a_unit_change(client, db_session):
    """The import writes the use twice, and they were matched by their amount."""
    from Database.Models.batches import Batches
    from Database.Models.batch_ingredients import BatchIngredient
    from Database.Models.recipes import Recipes
    from modules.inventory_service import _pair_ledger_rows

    item_id = _item(client)
    _buy(client, item_id, 1000)
    recipe = Recipes(name="Test recipe")
    db_session.add(recipe)
    db_session.commit()
    batch = Batches(recipe_id=recipe.id, batch_name="Test batch", batch_size=20, brewer="Test", batch_number=1,
                    brew_date=datetime(2026, 1, 1))
    db_session.add(batch)
    db_session.commit()
    line = BatchIngredient(
        batch_id=batch.id, inventory_item_type="misc", inventory_item_id=item_id,
        quantity_used=100, unit="g",
    )
    use = StockTransaction(
        stock_item_id=item_id, transaction_type="use", quantity=-100, unit="g",
        batch_id=batch.id, created_by="brewfather_importer",
    )
    db_session.add_all([line, use])
    db_session.commit()

    client.put(f"/inventory/items/{item_id}", json={"default_unit": "kg"})

    db_session.expire_all()
    use, item = db_session.get(StockTransaction, use.id), db_session.get(StockItem, item_id)
    line = db_session.get(BatchIngredient, line.id)
    assert (use.quantity, use.unit) == (-0.1, "kg")
    assert _pair_ledger_rows([line], [(use, item)], {line.id}) == {use.id: line}
