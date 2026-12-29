"""An addition keeps its unit on the batch (#227).

6.5 ml of lactic acid was "6.5g" on planning, "6.5" on brew day, and after a
scaling nothing on the batch said any more that it was millilitres: the unit
lives in the display text, which went out with the old number.
"""

import pytest

import Database.Models as models

ADDITIONS = {
    # name: (amount, weighed, text on the recipe, unit on the batch)
    "Lactic acid": (6.5, False, None, "ml"),
    "Phosphoric acid": (3.0, False, "3 ml", "ml"),
    "Campden": (1.0, None, "1 item", "item"),
    "Coriander": (4.93, False, "1 tsp", "ml"),
    "Yeast nutrient": (2.0, False, "2 tsp", "tsp"),
    "Gypsum": (2.87, True, None, "g"),
    "Irish moss": (5.0, None, "5 g", "g"),
    "Unknown": (4.0, None, None, None),
}


@pytest.fixture
def batch(client, db_session):
    recipe = models.Recipes(
        name="Sour Pale", version=1, type="All Grain", brewer="Tester",
        batch_size=20.0, boil_size=25.0, boil_time=60, efficiency=75.0,
        og=1.050, fg=1.010,
    )
    recipe.miscs = [
        models.RecipeMisc(
            name=name, type="Other", use="Boil", time=10, amount=amount,
            amount_is_weight=weighed, display_amount=text,
        )
        for name, (amount, weighed, text, _unit) in ADDITIONS.items()
    ]
    db_session.add(recipe)
    db_session.commit()
    made = client.post(
        "/batches",
        json={
            "recipe_id": recipe.id, "batch_name": "Sour Pale", "batch_number": 1,
            "batch_size": 20.0, "brewer": "Tester", "brew_date": "2026-12-01",
        },
    )
    assert made.status_code in (200, 201), made.text
    return made.json()["id"]


def _miscs(client, batch):
    answer = client.get(f"/batches/{batch}")
    assert answer.status_code == 200, answer.text
    return {row["name"]: row for row in answer.json()["inventory_miscs"]}


def _shown(client, batch):
    return {name: (row["amount"], row["unit"]) for name, row in _miscs(client, batch).items()}


def test_a_new_batch_says_what_each_addition_is_in(client, batch):
    assert _shown(client, batch) == {
        name: (amount, unit) for name, (amount, _weighed, _text, unit) in ADDITIONS.items()
    }


def test_scaling_keeps_the_unit(client, batch):
    answer = client.post(f"/batches/{batch}/scale", json={"target_batch_size": 40})
    assert answer.status_code == 200, answer.text

    assert _shown(client, batch) == {
        "Lactic acid": (13, "ml"),
        "Phosphoric acid": (6, "ml"),
        "Campden": (2, "items"),
        "Coriander": (9.86, "ml"),
        "Yeast nutrient": (4, "tsp"),
        "Gypsum": (5.74, "g"),
        "Irish moss": (10, "g"),
        "Unknown": (8, None),
    }
    texts = {name: row["display_amount"] for name, row in _miscs(client, batch).items()}
    assert texts["Lactic acid"] == "13 ml"
    assert texts["Coriander"] == "2 tsp"


def test_a_typed_amount_keeps_the_unit(client, batch):
    row = _miscs(client, batch)["Lactic acid"]
    url = f"/batches/{batch}/ingredients/miscs/{row['id']}"
    for amount in (7.25, 0, 5):
        assert client.patch(url, json={"amount": amount}).status_code == 200
        assert _shown(client, batch)["Lactic acid"] == (amount, "ml")


def test_scaling_after_brew_day_keeps_it_on_the_brewed_recipe(client, db_session, batch):
    assert client.put(f"/batches/{batch}/status", json={"status": "brewing"}).status_code == 200
    client.post(f"/batches/{batch}/scale", json={"target_batch_size": 10})

    db_session.expire_all()
    brewed = db_session.get(models.Batches, batch).recipe
    texts = {row.name: row.display_amount for row in brewed.miscs}
    assert texts["Lactic acid"] == "3.25 ml"
    assert texts["Phosphoric acid"] == "1.5 ml"


def test_a_unit_that_was_lost_is_not_guessed(client, db_session, batch):
    """A batch scaled before this holds the number alone."""
    row = db_session.get(models.InventoryMisc, _miscs(client, batch)["Lactic acid"]["id"])
    row.amount, row.display_amount = 13.0, None
    db_session.commit()

    assert _shown(client, batch)["Lactic acid"] == (13, None)
    client.post(f"/batches/{batch}/scale", json={"target_batch_size": 40})
    assert _shown(client, batch)["Lactic acid"] == (26, None)


def test_stock_is_counted_in_the_unit_of_the_addition(client, db_session, batch):
    for name, unit, held in (("Lactic acid", "l", 0.25), ("Gypsum", "kg", 0.5), ("Campden", "pcs", 40)):
        item = models.StockItem(name=name, category="misc", default_unit=unit, is_active=True)
        db_session.add(item)
        db_session.flush()
        db_session.add(
            models.StockTransaction(
                stock_item_id=item.id, transaction_type="purchase", quantity=held, unit=unit
            )
        )
    db_session.commit()

    lines = {line["name"]: line for line in client.get(f"/batches/{batch}/stock").json()}
    assert (lines["Lactic acid"]["unit"], lines["Lactic acid"]["on_hand"]) == ("ml", 250)
    assert (lines["Gypsum"]["unit"], lines["Gypsum"]["on_hand"]) == ("g", 500)
    assert (lines["Campden"]["unit"], lines["Campden"]["on_hand"]) == ("item", 40)


def test_the_check_before_a_new_batch_says_the_unit(client, db_session, batch):
    recipe = db_session.query(models.Recipes).filter_by(name="Sour Pale", is_batch=False).one()
    lines = client.get(f"/batches/check-inventory-availability/{recipe.id}")
    assert lines.status_code == 200, lines.text
    units = {line["name"]: line["unit"] for line in lines.json()}
    assert units["Lactic acid"] == "ml"
    assert units["Campden"] == "item"
    assert units["Unknown"] == ""


def test_scaling_a_recipe_keeps_a_unit_that_only_the_text_has(client, db_session, batch):
    recipe = db_session.query(models.Recipes).filter_by(name="Sour Pale", is_batch=False).one()
    client.post(f"/recipes/{recipe.id}/scale/apply", json={"target_batch_size": 30.0})

    db_session.expire_all()
    texts = {row.name: row.display_amount for row in recipe.miscs}
    assert texts["Irish moss"] == "7.5 g"
    # The flag says it, and the page prints it from there.
    assert texts["Phosphoric acid"] is None
