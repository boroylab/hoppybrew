"""Two planned batches after the same stock or the same order (#381)."""

import pytest

import Database.Models as models
from Database.Models.stock_ledger import StockItem, StockTransaction, WantedItem


@pytest.fixture
def stock(db_session):
    def add(name, category, held, unit):
        item = StockItem(name=name, category=category, default_unit=unit, is_active=True)
        db_session.add(item)
        db_session.flush()
        db_session.add(StockTransaction(
            stock_item_id=item.id, transaction_type="purchase", quantity=held, unit=unit))
        db_session.commit()
        return item

    return add


@pytest.fixture
def batch(client, db_session):
    def add(name, number, hops, status="planning"):
        recipe = models.Recipes(name=f"{name} recipe", batch_size=20)
        recipe.hops = [models.RecipeHop(name=hop, amount=amount, use="Boil") for hop, amount in hops]
        db_session.add(recipe)
        db_session.commit()
        made = client.post("/batches", json={
            "recipe_id": recipe.id, "batch_name": name, "batch_number": number, "batch_size": 20,
            "brewer": "Test", "brew_date": "2027-01-10T09:00:00", "status": status,
        })
        assert made.status_code == 201, made.text
        return made.json()

    return add


def _needed_by(client, batch):
    lines = client.get(f"/batches/{batch['id']}/stock")
    assert lines.status_code == 200, lines.text
    return [
        [(o["batch_name"], o["batch_number"], o["quantity"], o["unit"]) for o in line["needed_by"]]
        for line in lines.json()
    ]


def test_each_is_told_about_the_other_while_it_is_not_enough_for_both(client, stock, batch):
    stock("Citra", "hop", 100, "g")
    alfa = batch("Alfa", 7, [("Citra", 100)])
    assert _needed_by(client, alfa) == [[]]
    beta = batch("Beta", 8, [("Citra", 60), ("Citra", 20)])
    assert _needed_by(client, alfa) == [[("Beta", 8, 80, "g")]]
    assert _needed_by(client, beta) == [[("Alfa", 7, 100, "g")]] * 2


def test_enough_for_both_says_nothing(client, stock, batch):
    stock("Citra", "hop", 0.2, "kg")
    alfa, _ = batch("Alfa", 7, [("Citra", 100)]), batch("Beta", 8, [("Citra", 100)])
    assert _needed_by(client, alfa) == [[]]


def test_an_empty_shelf_and_another_hop_say_nothing(client, stock, batch):
    stock("Citra", "hop", 0, "g")
    stock("Saaz", "hop", 50, "g")
    alfa = batch("Alfa", 7, [("Citra", 100), ("Saaz", 50)])
    batch("Beta", 8, [("Citra", 100)])
    assert _needed_by(client, alfa) == [[], []]


@pytest.mark.parametrize("status", ["fermenting", "complete"])
def test_a_batch_in_the_fermenter_needs_nothing_more(client, stock, batch, status):
    stock("Citra", "hop", 100, "g")
    alfa, brewed = batch("Alfa", 7, [("Citra", 100)]), batch("Beta", 8, [("Citra", 100)], status)
    assert _needed_by(client, alfa) == [[]]
    assert _needed_by(client, brewed) == [[]]


def test_what_the_other_has_taken_it_does_not_need(client, stock, batch):
    stock("Citra", "hop", 150, "g")
    alfa, beta = batch("Alfa", 7, [("Citra", 100)]), batch("Beta", 8, [("Citra", 100)])
    line = client.get(f"/batches/{beta['id']}/stock").json()[0]
    taken = client.post(f"/batches/{beta['id']}/consume-ingredients", json={
        "ingredients": [{
            "inventory_item_type": "hop", "inventory_item_id": line["inventory_item_id"],
            "quantity_used": 100, "unit": "g"}]})
    assert taken.status_code == 200, taken.text
    assert _needed_by(client, alfa) == [[]]


def test_a_deleted_batch_leaves_its_open_lines_to_whoever_needs_them(client, db_session, batch):
    alfa = batch("Alfa", 7, [("Citra", 100)])

    def line(**more):
        row = WantedItem(custom_name="Citra", category="hop", quantity=100, unit="g",
                         **{"status": "ordered", "reason": "Batch planning - Alfa (#7)", **more})
        db_session.add(row)
        db_session.commit()
        return row.id

    to_come, arrived, betas = line(), line(status="received"), line(reason="Batch planning - Beta (#8)")
    assert client.delete(f"/batches/{alfa['id']}").status_code in (200, 204)
    db_session.expire_all()
    reasons = [db_session.get(WantedItem, i).reason for i in (to_come, arrived, betas)]
    assert reasons == [None, "Batch planning - Alfa (#7)", "Batch planning - Beta (#8)"]
