"""An ingredient kept as two stock items is taken from both (#342).

1.2 kg of malt left and 4 kg bought for the brew are two stock items of one
name. Planning adds them up, and the brew took all 5 kg from the newer one:
-1 kg of malt beside 1.2 kg of it, with 0.2 kg on the shelf.
"""

import pytest

import Database.Models as models
from Database.Models.batch_ingredients import BatchIngredient
from Database.Models.stock_ledger import StockItem, StockTransaction
from modules import inventory_service
from modules.batch_service import set_ingredient_sourcing, set_ingredient_stock
from tests.test_modules.test_stock_at_brew import (
    _amount, _batch, _change, _line, _on_hand, _product, _put_back, _stock, _take, _use,
)


@pytest.fixture
def malt(client, db_session):
    """5 kg wanted, 1.2 kg left and 4 kg bought."""
    rest = _stock(db_session, "Pale Malt", quantity=1.2)
    bought = _stock(db_session, "Pale Malt", quantity=4)
    return rest, bought, _batch(db_session)


def _held(db, *items):
    return [pytest.approx(_on_hand(db, item), abs=1e-9) for item in items]


def test_what_one_has_too_little_of_comes_from_the_other(client, db_session, malt):
    rest, bought, batch = malt
    line = _line(client, batch)
    assert line["on_hand"] == 5.2
    assert (line["stock_item"]["id"], [i["id"] for i in line["also"]]) == (bought.id, [rest.id])

    # As the window sends it: with the item it showed.
    answer = _take(client, batch, _use(line, stock_item_id=bought.id))

    assert _held(db_session, bought, rest) == [0, 0.2]
    assert answer["ledger_warnings"] == []
    assert _line(client, batch)["taken"] == {
        "quantity": 5, "unit": "kg", "wanted": None, "stock_item_name": "Pale Malt",
    }


def test_the_same_without_naming_an_item(client, db_session, malt):
    rest, bought, batch = malt
    _take(client, batch, _use(_line(client, batch)))
    assert _held(db_session, bought, rest) == [0, 0.2]


def test_the_item_picked_is_emptied_first(client, db_session, malt):
    rest, bought, batch = malt
    _take(client, batch, _use(_line(client, batch), stock_item_id=rest.id))
    assert _held(db_session, bought, rest) == [0.2, 0]


def test_another_item_picked_is_the_only_one_taken_from(client, db_session, malt):
    rest, bought, batch = malt
    other = _stock(db_session, "Wheat malt", quantity=3)
    [warning] = _take(client, batch, _use(_line(client, batch), stock_item_id=other.id))["ledger_warnings"]
    assert _held(db_session, bought, rest, other) == [4, 1.2, -2]
    assert (warning["on_hand"], warning["on_hand_after"]) == (3, -2)


def test_too_little_of_both_is_said_and_only_one_goes_below_nothing(client, db_session, malt):
    rest, bought, batch = malt
    answer = _take(client, batch, _use(_line(client, batch), 6))
    [warning] = answer["ledger_warnings"]
    assert (warning["on_hand"], warning["used"], warning["on_hand_after"]) == (5.2, 6, -0.8)
    assert _held(db_session, bought, rest) == [-0.8, 0]


def test_two_additions_of_a_hop_use_up_two_bags(client, db_session):
    """60 g and 40 g from 70 g and 0.06 kg: 30 g are left."""
    large = _stock(db_session, "Fuggle", "hop", 70, "g")
    small = _stock(db_session, "Fuggle", "hop", 0.06, "kg")
    batch = _batch(db_session, malts=(), hops=(("Fuggle", 60), ("Fuggle", 40)))
    lines = client.get(f"/batches/{batch.id}/stock").json()
    assert [i["each"] for i in lines[0]["also"]] == [1000]
    answer = _take(client, batch, *(_use(line, stock_item_id=large.id) for line in lines))
    assert answer["ledger_warnings"] == []
    assert _held(db_session, large, small) == [0, 0.03]


def test_a_pack_of_known_weight_gives_what_the_loose_rest_is_short_of(client, db_session):
    """40 g loose and a 100 g pack, 60 g wanted: a fifth of the pack."""
    product = _product(db_session, "Fuggle 100 g", "hop")
    product.package_size, product.package_unit, product.package_size_value = "100g", "g", 100
    loose = _stock(db_session, "Fuggle", "hop", 40, "g")
    pack = _stock(db_session, "Fuggle", "hop", 1, "pkg", product_id=product.id)
    batch = _batch(db_session, malts=(), hops=(("Fuggle", 60),))
    _take(client, batch, _use(_line(client, batch, "Fuggle")))
    assert _held(db_session, loose, pack) == [0, 0.8]


def test_the_chosen_stock_and_what_was_bought_with_it(client, db_session):
    product = _product(db_session)
    shelf = _stock(db_session, "Bag in the shed", quantity=2)
    bought = _stock(db_session, "Maltings Pale 5 kg", quantity=4, product_id=product.id)
    batch = _batch(db_session)
    set_ingredient_stock(db_session, batch, "fermentable", "Pale Malt", shelf.id)
    set_ingredient_sourcing(db_session, batch, "fermentable", "Pale Malt", product.id)
    _take(client, batch, _use(_line(client, batch)))
    assert _held(db_session, shelf, bought) == [0, 1]
    assert _line(client, batch)["taken"]["stock_item_name"] == "Bag in the shed, Maltings Pale 5 kg"


# --------------------------------------------------------------------------
# afterwards: put back, more, less
# --------------------------------------------------------------------------


def test_put_back_gives_each_its_own(client, db_session, malt):
    rest, bought, batch = malt
    line = _line(client, batch)
    _take(client, batch, _use(line))
    assert _put_back(client, batch, line)["returned_count"] == 1
    assert _held(db_session, bought, rest) == [4, 1.2]
    assert db_session.query(BatchIngredient).count() == 0
    assert db_session.query(StockTransaction).filter_by(transaction_type="use").count() == 0


def test_more_comes_from_the_other_item_and_the_extra_goes_back_to_it(client, db_session, malt):
    """3 kg taken from the 4, then 5 kg wanted, then 3 again, then 4.5."""
    rest, bought, batch = malt
    line = _line(client, batch)
    _take(client, batch, _use(line, 3))
    assert _held(db_session, bought, rest) == [1, 1.2]

    line = _line(client, batch)
    assert line["taken"]["wanted"] == 5
    assert _change(client, batch, line, 5)["ledger_warnings"] == []
    assert _held(db_session, bought, rest) == [0, 0.2]
    after = _line(client, batch)["taken"]
    assert (after["quantity"], after["wanted"]) == (5, None)

    _change(client, batch, line, 3)
    assert _held(db_session, bought, rest) == [1, 1.2]
    assert db_session.query(StockTransaction).filter_by(transaction_type="use").count() == 1

    _change(client, batch, line, 4.5)
    assert _held(db_session, bought, rest) == [0, 0.7]
    _put_back(client, batch, line)
    assert _held(db_session, bought, rest) == [4, 1.2]


def test_a_split_line_follows_the_batch_both_ways(client, db_session, malt):
    rest, bought, batch = malt
    _take(client, batch, _use(_line(client, batch)))
    _amount(db_session, models.InventoryFermentable, 3)
    line = _line(client, batch)
    assert (line["taken"]["quantity"], line["taken"]["wanted"]) == (5, 3)
    _change(client, batch, line, 3)
    assert _held(db_session, bought, rest) == [1, 1.2]


def test_more_than_both_hold_is_said(client, db_session, malt):
    rest, bought, batch = malt
    _take(client, batch, _use(_line(client, batch)))
    [warning] = _change(client, batch, _line(client, batch), 5.7)["ledger_warnings"]
    assert warning["on_hand_after"] == -0.5
    assert _held(db_session, bought, rest) == [-0.5, 0]


def test_the_extra_goes_first_to_the_item_that_went_below_nothing(client, db_session, malt):
    """10 kg typed for 5: 4 and 1.2 kg were there, so the first was at -4.8 kg.
    Corrected to 5 kg, 0.2 kg is on the shelf, and it was -1 kg beside 1.2 kg."""
    rest, bought, batch = malt
    line = _line(client, batch)
    _take(client, batch, _use(line, 10))
    assert _held(db_session, bought, rest) == [-4.8, 0]
    line = _line(client, batch)
    _change(client, batch, line, 7)
    assert _held(db_session, bought, rest) == [-1.8, 0]
    _change(client, batch, line, 5)
    assert _held(db_session, bought, rest) == [0, 0.2]
    _put_back(client, batch, line)
    assert _held(db_session, bought, rest) == [4, 1.2]


def test_another_order_of_the_bags_changes_nothing_that_was_taken(client, db_session, malt):
    """The bag was filled up since: the extra goes back where it came from."""
    rest, bought, batch = malt
    line = _line(client, batch)
    _take(client, batch, _use(line))
    db_session.add(StockTransaction(
        stock_item_id=rest.id, transaction_type="purchase", quantity=20, unit="kg",
    ))
    db_session.commit()
    _change(client, batch, _line(client, batch), 4)
    assert _held(db_session, bought, rest) == [0, 21.2]


def test_deleting_the_batch_puts_both_back(client, db_session, malt):
    rest, bought, batch = malt
    _take(client, batch, _use(_line(client, batch)))
    assert client.delete(f"/batches/{batch.id}?return_stock=true").status_code == 204
    db_session.expire_all()
    assert _held(db_session, bought, rest) == [4, 1.2]


def test_the_tracking_has_one_entry_for_the_line(client, db_session, malt):
    rest, bought, batch = malt
    _take(client, batch, _use(_line(client, batch)))
    tracking = inventory_service.ingredient_tracking(db_session, batch.id)
    [entry] = tracking.consumption
    assert (entry.source, entry.quantity_used, entry.stock_item_id) == ("both", 5, bought.id)
    assert (entry.stock_quantity, entry.stock_unit) == (pytest.approx(-5), "kg")
    assert sorted(use.quantity for use in tracking.ledger_transactions) == [-4, -1]


def test_a_line_from_two_items_is_one_consumption_beside_an_import_row(client, db_session, malt):
    """An import row with the same (type, id) as the line stays the import's."""
    rest, bought, batch = malt
    line = _line(client, batch)
    same_id = db_session.get(StockItem, line["inventory_item_id"])
    assert same_id is not None and same_id.category == "fermentable"
    db_session.add(BatchIngredient(
        batch_id=batch.id, inventory_item_id=same_id.id, inventory_item_type="fermentable",
        quantity_used=7, unit="kg",
    ))
    db_session.commit()
    _take(client, batch, _use(line))
    after = _line(client, batch)
    assert (after["status"], after["taken"]["quantity"]) == ("taken", 5)


def test_litres_are_more_than_a_few_hundred_millilitres(client, db_session):
    """The fullest is taken from first: 3 l were less than 500, as a number."""
    small = _stock(db_session, "Lactic acid", category="misc", quantity=500, unit="ml")
    big = _stock(db_session, "Lactic acid", category="misc", quantity=3, unit="L")
    batch = _batch(db_session, miscs=[{"name": "Lactic acid", "amount": 20.0, "display_amount": "20 ml"}])
    line = _line(client, batch, "Lactic acid")
    assert (line["on_hand"], line["stock_item"]["id"]) == (3500, big.id)
    _take(client, batch, _use(line))
    assert _held(db_session, big, small) == [2.98, 500]
