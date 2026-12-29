"""A use recorded by hand for a batch is not taken a second time (#408).

Record Usage on Manage Inventory can name the batch. The batch's own list did
not look at it: 50 g recorded there and 50 g taken by the list left the stock.
"""

import Database.Models as models
from modules.stock_ledger_service import record_usage
from Database.Schemas import UsageTransaction
from tests.test_modules.test_stock_at_brew import (
    _amount, _batch, _line, _on_hand, _stock, _take, _use,
)


def _by_hand(db, item, batch, quantity, unit="g"):
    record_usage(db, UsageTransaction(
        stock_item_id=item.id, batch_id=batch.id, quantity=quantity, unit=unit,
    ))


def test_the_list_says_what_was_recorded(client, db_session):
    bag = _stock(db_session, "Fuggle", "hop", 0.1, "kg")
    batch = _batch(db_session, malts=(("Pale Malt", 5.0),), hops=(("Fuggle", 50),))
    other = _batch(db_session, malts=(), hops=(("Fuggle", 50),))
    _by_hand(db_session, bag, batch, 50)

    line = _line(client, batch, "Fuggle")
    assert (line["status"], line["by_hand"]) == ("open", {"quantity": 50, "unit": "g"})
    assert _line(client, batch)["by_hand"] is None
    assert _line(client, other, "Fuggle")["by_hand"] is None


def test_the_additions_share_it_in_order(client, db_session):
    bag = _stock(db_session, "Fuggle", "hop", 200, "g")
    batch = _batch(db_session, malts=(), hops=(("Fuggle", 60), ("Fuggle", 40)))
    _by_hand(db_session, bag, batch, 75)
    lines = client.get(f"/batches/{batch.id}/stock").json()
    assert [line["by_hand"]["quantity"] for line in lines] == [60, 15]


def test_a_pack_nobody_knows_the_weight_of_is_said_as_written(client, db_session):
    pack = _stock(db_session, "Fuggle", "hop", 2, "pkg")
    batch = _batch(db_session, malts=(), hops=(("Fuggle", 60),))
    _by_hand(db_session, pack, batch, 1, "pkg")
    assert _line(client, batch, "Fuggle")["by_hand"] == {"quantity": 1, "unit": "pkg"}


def test_the_rest_taken_by_the_list_is_the_whole_amount(client, db_session):
    """20 g by hand and 30 g by the list are the 50 g: nothing more is asked for."""
    bag = _stock(db_session, "Fuggle", "hop", 100, "g")
    batch = _batch(db_session, malts=(), hops=(("Fuggle", 50),))
    _by_hand(db_session, bag, batch, 20)
    _take(client, batch, _use(_line(client, batch, "Fuggle"), 30))
    line = _line(client, batch, "Fuggle")
    assert (line["taken"]["wanted"], line["by_hand"]["quantity"]) == (None, 20)
    assert _on_hand(db_session, bag) == 50

    # For 80 g now: 60 g in all from the list.
    _amount(db_session, models.InventoryHop, 80)
    assert _line(client, batch, "Fuggle")["taken"]["wanted"] == 60


def test_nothing_else_is_suggested_when_the_rest_is_there(client, db_session):
    """3 of the 5 kg were recorded by hand and 2 are left: enough, and the bag
    under the shop's name need not be offered."""
    own = _stock(db_session, "Pale Malt", quantity=5)
    _stock(db_session, "Pale malt 1 kg", quantity=4)
    batch = _batch(db_session)
    _by_hand(db_session, own, batch, 3, "kg")
    line = _line(client, batch)
    assert (line["on_hand"], line["by_hand"]["quantity"], line["suggestions"]) == (2, 3, [])
    # A kilogram more went elsewhere.
    record_usage(db_session, UsageTransaction(stock_item_id=own.id, quantity=1, unit="kg"))
    assert len(_line(client, batch)["suggestions"]) == 1
