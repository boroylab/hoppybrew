"""Stock under a slightly other name is suggested, never taken by itself (#250).

Planning found stock only by exactly the same name, so "Pale Malt" was missing
beside a bag of "Pale malt 1 kg", while Make it mine recognised the pair.
Both use the same table now. What is only alike is offered to the brewer, who
says whether it is the same.
"""

import pytest

import Database.Models as models
from modules.batch_service import set_ingredient_sourcing
from tests.test_modules.test_stock_at_brew import (
    _batch, _line, _on_hand, _product, _stock, _take, _use,
)

HOP = "Test Hop"


def _choose(client, batch, item_id, name="Pale Malt", kind="fermentable", status=200):
    answer = client.patch(f"/batches/{batch.id}/ingredient-stock", json={
        "ingredient_type": kind, "ingredient_name": name, "stock_item_id": item_id,
    })
    assert answer.status_code == status, answer.text
    return answer.json()


def test_a_name_that_is_only_alike_is_a_suggestion(client, db_session):
    malt = _stock(db_session, "Pale malt 1 kg", quantity=4)
    batch = _batch(db_session)

    line = _line(client, batch)

    assert (line["stock_item"], line["matched_by"], line["on_hand"]) == (None, None, 0)
    assert line["suggestions"] == [
        {"id": malt.id, "name": "Pale malt 1 kg", "unit": "kg", "on_hand": 4.0}
    ]


def test_a_suggestion_is_never_taken(client, db_session):
    malt = _stock(db_session, "Pale malt 1 kg", quantity=4)
    batch = _batch(db_session)
    _take(client, batch, _use(_line(client, batch)))
    assert _on_hand(db_session, malt) == 4


@pytest.mark.parametrize("name, more", [
    ("Wheat malt", {}),                            # another malt
    ("Pale ale malt 1 kg", {}),                    # and another, however alike
    ("Pale malt 1 kg", {"category": "misc"}),      # another kind
    ("Pale malt 1 kg", {"quantity": 0}),       # nothing of it
    ("Pale malt 1 kg", {"is_active": False}),      # not in use
    ("Beer kit pale malt", {}),                    # a whole beer
])
def test_what_is_not_suggested(client, db_session, name, more):
    _stock(db_session, name, **{"quantity": 4, **more})
    assert _line(client, _batch(db_session))["suggestions"] == []


def test_nothing_is_suggested_while_the_own_stock_is_enough(client, db_session):
    _stock(db_session, "Pale malt 1 kg", quantity=4)
    own = _stock(db_session, "Pale Malt", quantity=5)
    batch = _batch(db_session)
    line = _line(client, batch)
    assert (line["stock_item"]["id"], line["suggestions"]) == (own.id, [])

    # 1.2 kg of 5 left: the bag under the shop's name is offered (#380).
    own.transactions[0].quantity = 1.2
    db_session.commit()
    line = _line(client, batch)
    assert (line["on_hand"], len(line["suggestions"])) == (1.2, 1)


def test_the_stock_chosen_adds_to_the_rest_of_the_own(client, db_session):
    """1.2 kg left and 4 kg under the shop's name are 5.2, and 5 come from both (#380)."""
    bag = _stock(db_session, "Pale malt 1 kg", quantity=4)
    own = _stock(db_session, "Pale Malt", quantity=1.2)
    batch = _batch(db_session)
    _choose(client, batch, bag.id)

    line = _line(client, batch)
    assert (line["on_hand"], line["matched_by"], line["stock_item"]["id"]) == (5.2, "chosen", bag.id)
    assert line["suggestions"] == []
    _take(client, batch, _use(line, stock_item_id=bag.id))
    assert (_on_hand(db_session, bag), _on_hand(db_session, own)) == (0, pytest.approx(0.2))


def test_what_the_first_addition_needs_is_not_there_for_the_second(client, db_session):
    """70 g for 60 g and 40 g: the second is short, so only it gets the question."""
    _stock(db_session, HOP, "hop", 70, "g")
    _stock(db_session, "Test-Hop", "hop", 100, "g")
    batch = _batch(db_session, malts=(), hops=((HOP, 60), (HOP, 40)))
    lines = client.get(f"/batches/{batch.id}/stock").json()
    assert [len(line["suggestions"]) for line in lines] == [0, 1]
    recipe = db_session.get(models.Recipes, batch.recipe_id)
    recipe.hops = [models.RecipeHop(name=HOP, amount=amount) for amount in (60, 40)]
    db_session.commit()
    rows = client.get(f"/batches/check-inventory-availability/{recipe.id}").json()
    assert [len(row["suggestions"]) for row in rows if row["name"] == HOP] == [0, 1]


def test_a_spelling_the_table_does_not_know_is_still_compared(client, db_session):
    """Case, accents and signs apart it is the same name."""
    _stock(db_session, "Příklad malt (new)", quantity=2)
    batch = _batch(db_session, malts=[("Priklad malt new", 3.0)])
    assert len(_line(client, batch, "Priklad malt new")["suggestions"]) == 1


def test_the_brewer_says_it_is_the_same_and_can_take_it_back(client, db_session):
    malt = _stock(db_session, "Pale malt 1 kg", quantity=4)
    batch = _batch(db_session)

    _choose(client, batch, malt.id)

    line = _line(client, batch)
    assert (line["stock_item"]["id"], line["matched_by"], line["on_hand"]) == (malt.id, "chosen", 4)
    assert line["suggestions"] == []

    _choose(client, batch, None)
    line = _line(client, batch)
    assert (line["stock_item"], len(line["suggestions"])) == (None, 1)


def test_a_shops_product_linked_as_well_adds_to_it(client, db_session):
    """2 kg from the shelf and 5 kg bought for this batch are 7."""
    product = _product(db_session)
    shelf = _stock(db_session, "Pale malt 1 kg", quantity=2)
    _stock(db_session, "Maltings Pale 5 kg", quantity=5, product_id=product.id)
    batch = _batch(db_session)
    _choose(client, batch, shelf.id)
    db_session.refresh(batch)
    set_ingredient_sourcing(db_session, batch, "fermentable", "Pale Malt", product.id)

    line = _line(client, batch)
    assert (line["on_hand"], line["matched_by"]) == (7, "chosen")


def test_choosing_what_is_not_there(client, db_session):
    batch = _batch(db_session)
    _choose(client, batch, 999, status=404)
    other = _stock(db_session, HOP, category="hop", quantity=100, unit="g")
    _choose(client, batch, other.id, status=422)


def test_the_check_of_a_recipe_suggests_too(client, db_session):
    malt = _stock(db_session, "Pale malt 1 kg", quantity=4)
    batch = _batch(db_session)
    rows = client.get(f"/batches/check-inventory-availability/{batch.recipe_id}").json()
    row = next(r for r in rows if r["name"] == "Pale Malt")
    assert (row["is_available"], row["available_quantity"]) == (False, 0)
    assert [s["id"] for s in row["suggestions"]] == [malt.id]


def test_an_amount_that_cannot_be_compared_says_its_own_unit(client, db_session):
    """1400 ml of syrup was 1400 kg on hand."""
    _stock(db_session, "Pale Malt", quantity=1400, unit="ml")
    line = _line(client, _batch(db_session))
    assert (line["on_hand"], line["on_hand_unit"]) == (1400, "ml")


def test_a_comparable_amount_says_none(client, db_session):
    _stock(db_session, "Pale Malt", quantity=1400, unit="g")
    line = _line(client, _batch(db_session))
    assert (line["on_hand"], line["on_hand_unit"]) == (1.4, None)


def test_make_it_mine_sees_what_planning_would_take(client, db_session):
    """An item of exactly the ingredient's name, or the one the recipe links."""
    from modules.make_it_mine.service import plan_for

    named = _stock(db_session, "Caramel malt", quantity=1)
    linked = _stock(db_session, "Bag in the shed", quantity=2)
    batch = _batch(db_session, malts=[("Caramel malt", 0.5), ("Pale Malt", 4.0)],
                   recipe_links={"Pale Malt": linked.id})
    recipe = db_session.get(models.Recipes, batch.recipe_id)
    recipe.is_batch, recipe.batch_size, recipe.beverage_type = False, 20, "beer"
    recipe.fermentables[0].color = 60
    db_session.commit()

    plan = plan_for(db_session, recipe.id)

    stock = {item.stock_item_id for group in plan.groups.values() for item in group.stock}
    assert stock == {named.id, linked.id}
