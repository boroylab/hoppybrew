"""A stock item that a batch used is not deleted from under it.

The use is on the item's own transactions, so deleting the item took the
ingredient and its cost out of the batch without a word.
"""

import pytest

from tests.test_modules.test_stock_at_brew import _batch, _line, _product, _stock, _take, _use


def test_an_item_a_batch_used_stays_and_the_batch_is_named(client, db_session):
    malt = _stock(db_session, "Pale Malt", quantity=8)
    batch = _batch(db_session)
    _take(client, batch, _use(_line(client, batch)))

    answer = client.delete(f"/inventory/items/{malt.id}")

    assert answer.status_code == 409
    assert answer.json()["detail"] == (
        f"Pale Malt was used in {batch.batch_name}. Deleting it would also delete that use "
        "and its cost from the batch. If it is all gone, adjust its stock to 0 and take it off the list instead."
    )
    assert client.get(f"/inventory/items/{malt.id}").status_code == 200
    assert len(client.get(f"/inventory/transactions?batch_id={batch.id}").json()) == 1


def test_an_item_no_batch_used_goes_with_its_purchases(client, db_session):
    malt = _stock(db_session, "Pale Malt", quantity=8)
    assert client.delete(f"/inventory/items/{malt.id}").status_code == 200
    assert client.get(f"/inventory/items/{malt.id}").status_code == 404


# --- a used-up item is taken off the list, and its history stays ------------


def _names(client, **params):
    return [row["name"] for row in client.get("/inventory/items", params=params).json()]


def _take_off(client, item, status=200):
    answer = client.put(f"/inventory/items/{item.id}", json={"is_active": False})
    assert answer.status_code == status, answer.text
    return answer.json()


@pytest.fixture
def used_up(client, db_session):
    """5 kg bought and brewed, and the item taken off the list."""
    malt = _stock(db_session, "Pale Malt", quantity=5)
    batch = _batch(db_session)
    _take(client, batch, _use(_line(client, batch)))
    _take_off(client, malt)
    db_session.expire_all()
    return malt, batch


def test_a_used_up_item_leaves_the_list_and_the_batch_keeps_its_use(client, used_up):
    malt, batch = used_up
    assert _names(client) == []
    assert _names(client, active_only=False) == ["Pale Malt"]
    assert client.get("/inventory/dashboard").json()["total_items"] == 0
    assert len(client.get(f"/inventory/transactions?batch_id={batch.id}").json()) == 1


def test_what_still_has_stock_is_not_hidden(client, db_session):
    malt = _stock(db_session, "Pale Malt", quantity=0.5)
    assert _take_off(client, malt, status=409)["detail"] == (
        "Pale Malt still has 0.5 kg in stock. "
        "Adjust its stock to 0 first, then take it off the list."
    )
    assert _names(client) == ["Pale Malt"]


def _buy(client, malt, batch):
    return client.post("/inventory/transactions/purchase", json={
        "stock_item_id": malt.id, "quantity": 2, "unit": "kg", "unit_cost": 1.5})


def _count_up(client, malt, batch):
    return client.post("/inventory/transactions/adjust", json={
        "stock_item_id": malt.id, "new_quantity": 1, "unit": "kg", "reason": "count"})


def _put_back(client, malt, batch):
    line = _line(client, batch)
    return client.post(f"/batches/{batch.id}/return-ingredients", json={"ingredients": [
        {k: line[k] for k in ("inventory_item_type", "inventory_item_id")}]})


def _receive(client, malt, batch):
    row = client.post("/inventory/wanted", json={
        "stock_item_id": malt.id, "custom_name": "Pale Malt", "quantity": 2, "unit": "kg"}).json()
    return client.post(f"/inventory/wanted/{row['id']}/receive", json={
        "received_quantity": 2, "unit": "kg", "unit_cost": 1.5})


@pytest.mark.parametrize("comes_in", [_buy, _count_up, _put_back, _receive])
def test_stock_that_comes_in_puts_the_item_back_on_the_list(client, used_up, comes_in):
    answer = comes_in(client, *used_up)
    assert answer.status_code == 200, answer.text
    assert _names(client) == ["Pale Malt"]


def test_a_shop_product_whose_item_was_taken_off_the_list_brings_it_back(client, db_session):
    product = _product(db_session)
    path = f"/inventory/items/from-product/{product.id}"
    made = client.post(path).json()
    client.put(f"/inventory/items/{made['id']}", json={"is_active": False})

    again = client.post(path)
    assert (again.status_code, again.json()["id"]) == (200, made["id"])
    assert _names(client) == [made["name"]]
    assert client.post(path).status_code == 400
