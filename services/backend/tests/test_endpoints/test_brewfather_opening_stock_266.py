"""After a Brewfather import the stock is Brewfather's stock (#266).

The export holds what is on the shelf now, after the brews in it. That was
taken as the opening stock, and the imported batches were subtracted again:
5 kg of malt on the shelf and one brew of 5 kg came out as 0 kg.
"""

import copy
import io
import json

import pytest

import Database.Models as models


def _item(bf_id, inventory, unit, **more):
    return {"_id": bf_id, "name": f"Test {bf_id}", "type": "Grain", "inventory": inventory, "unit": unit, **more}


def _batch(number, **lines):
    return {
        "_id": f"batch-{number}",
        "name": f"Test batch {number}",
        "batchNo": number,
        "status": "Completed",
        "brewDate": 1713571200000 + number,
        "recipe": {"_id": "recipe-1", "name": "Test ale", "batchSize": 20},
        **lines,
    }


def _used(bf_id, amount, **more):
    return {"_parent": bf_id, "name": f"Test {bf_id}", "amount": amount, "removedFromInventory": True, **more}


@pytest.fixture
def load(client, db_session):
    """Import inventory and batches; answers the ledger rows of an item."""

    def run(inventory, *batches):
        export = {
            "_type": "Brewfather_Export_User_1",
            "data": {"inventory": inventory, "profiles": {}, "recipes": [], "batches": list(batches)},
        }
        answer = client.post(
            "/imports/brewfather",
            files={"file": ("bf.json", io.BytesIO(json.dumps(export).encode()), "application/json")},
        )
        assert answer.status_code == 200, answer.text
        db_session.expire_all()
        return lambda bf_id: (
            db_session.query(models.StockTransaction)
            .join(models.StockItem)
            .filter(models.StockItem.name == f"Test {bf_id}")
            .order_by(models.StockTransaction.id)
            .all()
        )

    return run


def _ledger(rows):
    """The rows, the opening purchase first: that of an item used up is made last."""
    rows = sorted(rows, key=lambda r: r.transaction_type != "purchase")
    return [(r.transaction_type, round(r.quantity, 6), r.unit) for r in rows]


def _held(client, name):
    items = client.get("/inventory/items").json()
    return next(i["current_stock"] for i in items if i["name"] == name)


def test_the_stock_is_what_brewfather_has_on_the_shelf(client, load):
    rows = load(
        {"fermentables": [_item("malt", 5, "kg", costPerAmount=2)]},
        _batch(1, batchFermentables=[_used("malt", 5, inventoryUnit="kg")]),
        _batch(2, batchFermentables=[_used("malt", 4, inventoryUnit="kg")]),
    )("malt")

    assert _held(client, "Test malt") == 5
    assert _ledger(rows) == [("purchase", 14, "kg"), ("use", -5, "kg"), ("use", -4, "kg")]
    # What was brewed was bought as well, at the same price.
    assert (float(rows[0].unit_cost), float(rows[0].total_cost)) == (2, 28)


def test_an_item_that_was_used_up_is_empty_and_not_below_zero(client, load):
    rows = load(
        {"hops": [_item("hop", 0, "g", costPerAmount=0.05)]},
        _batch(1, batchHops=[_used("hop", 60)]),
    )("hop")

    assert _held(client, "Test hop") == 0
    assert _ledger(rows) == [("purchase", 60, "g"), ("use", -60, "g")]


def test_an_amount_that_was_not_taken_from_stock_changes_nothing(load):
    line = {**_used("malt", 5), "removedFromInventory": False}
    rows = load({"fermentables": [_item("malt", 5, "kg")]}, _batch(1, batchFermentables=[line]))("malt")
    assert _ledger(rows) == [("purchase", 5, "kg")]


def test_acid_in_millilitres_stays_in_millilitres(client, load, db_session):
    rows = load(
        {"miscs": [_item("acid", 100, "ml")]},
        _batch(1, batchMiscs=[_used("acid", 3), _used("acid", 0.002, unit="l")]),
    )("acid")

    assert _held(client, "Test acid") == 100
    assert _ledger(rows) == [("purchase", 105, "ml"), ("use", -3, "ml"), ("use", -2, "ml")]
    assert [(r.quantity_used, r.unit) for r in db_session.query(models.BatchIngredient)] == [(3, "ml"), (0.002, "l")]


def test_a_new_batch_in_a_later_file_is_taken_from_the_stock_there_is(client, load):
    inventory = {"fermentables": [_item("malt", 5, "kg")]}
    first = _batch(1, batchFermentables=[_used("malt", 5)])
    load(copy.deepcopy(inventory), copy.deepcopy(first))
    rows = load(inventory, first, _batch(2, batchFermentables=[_used("malt", 2)]))("malt")

    assert _ledger(rows) == [("purchase", 10, "kg"), ("use", -5, "kg"), ("use", -2, "kg")]
    assert _held(client, "Test malt") == 3
