"""A planned batch's figures follow its own malt, hops and yeast (#298).

Planning kept the recipe's OG, ABV, IBU and colour whatever was changed, and
brew day worked the new IBU out at the old OG. The measure here is the same
beer typed as a recipe.
"""

import pytest

import Database.Models as models

FIGURES = ("est_og", "est_fg", "est_abv", "ibu", "est_color")


def _recipe(client, name, malt=4.5, hop=15.0, **fields):
    body = {
        "name": name, "type": "All Grain", "batch_size": 20.0, "boil_time": 60, "efficiency": 72.0,
        "hops": [], "fermentables": [], "yeasts": [], "miscs": [],
    }
    recipe = client.post("/recipes", json={**body, **fields})
    assert recipe.status_code == 201, recipe.text
    rid = recipe.json()["id"]
    for segment, row in (
        ("fermentables", {"name": "Pale malt", "type": "Grain", "amount": malt, "potential": 1.037, "color": 3.0}),
        ("hops", {"name": "Magnum", "amount": hop, "alpha": 12.0, "use": "Boil", "time": 60, "form": "Pellet"}),
        ("yeasts", {"name": "House ale", "type": "Ale", "form": "Dry", "amount": 1.0, "attenuation": 80.0}),
    ):
        response = client.post(f"/recipes/{rid}/ingredients/{segment}", json=row)
        assert response.status_code == 201, response.text
    return client.get(f"/recipes/{rid}").json()


def _batch(client, recipe, **fields):
    response = client.post("/batches", json={
        "recipe_id": recipe["id"], "batch_name": "Planned", "batch_number": 1, "batch_size": 20.0,
        "brewer": "Tester", "brew_date": "2026-12-01", **fields,
    })
    assert response.status_code in (200, 201), response.text
    return response.json()


def _amount(client, batch, kind, amount):
    row = batch[f"inventory_{kind}"][0]
    response = client.patch(f"/batches/{batch['id']}/ingredients/{kind}/{row['id']}", json={"amount": amount})
    assert response.status_code == 200, response.text
    return response.json()


def _brew(client, batch):
    assert client.put(f"/batches/{batch['id']}/status", json={"status": "brewing"}).status_code == 200
    return client.get(f"/recipes/{batch['recipe_id']}").json()


def _of(source):
    return pytest.approx([source[key] for key in FIGURES])


def test_the_figures_are_those_of_the_same_amounts_in_a_recipe(client):
    typed = _recipe(client, "Typed", malt=7.0, hop=45.0)
    batch = _batch(client, _recipe(client, "Planned"))
    assert batch["planned_figures"] is None

    _amount(client, batch, "fermentables", 7.0)
    planned = _amount(client, batch, "hops", 45.0)

    assert [planned["planned_figures"][key] for key in FIGURES] == _of(typed)
    assert planned["planned_figures"]["worked_out"] is None
    # The recipe the batch came from is a page of its own, and stays as written.
    assert planned["recipe"]["est_og"] < 1.06
    # What else is drawn from the plan says the same.
    assert planned["planned_og_basis"]["og"] == typed["est_og"]
    figures = {row["key"]: row["planned"] for row in planned["as_brewed"]["figures"]}
    assert figures["og"] == pytest.approx(typed["est_og"], abs=6e-4)
    assert figures["ibu"] == pytest.approx(typed["ibu"], abs=0.6)

    brewed = _brew(client, batch)
    assert [brewed[key] for key in FIGURES] == _of(typed)
    assert client.get(f"/batches/{batch['id']}").json()["planned_figures"] is None


def test_the_list_of_batches_has_them_too(client):
    batch = _batch(client, _recipe(client, "Planned"))
    planned = _amount(client, batch, "fermentables", 7.0)

    assert client.get("/batches").json()[0]["planned_figures"] == planned["planned_figures"]


def test_the_yeast_moves_the_final_gravity(client, db_session):
    batch = _batch(client, _recipe(client, "Planned"))
    db_session.query(models.InventoryYeast).one().attenuation = 60.0
    db_session.commit()

    planned = client.get(f"/batches/{batch['id']}").json()
    before, after = planned["recipe"], planned["planned_figures"]
    assert after["est_og"] == before["est_og"] and after["ibu"] == before["ibu"]
    assert after["est_fg"] == pytest.approx(1 + (after["est_og"] - 1) * 0.4, abs=1e-4)
    assert after["est_abv"] < before["est_abv"]


def test_scaling_and_going_back_leave_the_stored_figures(client, db_session):
    recipe = _recipe(client, "Imported")
    db_session.get(models.Recipes, recipe["id"]).ibu = 33.3
    db_session.commit()
    batch = _batch(client, recipe)

    scaled = client.post(f"/batches/{batch['id']}/scale", json={"target_batch_size": 7}).json()
    assert scaled["planned_figures"] is None
    _amount(client, scaled, "hops", 1.0)
    back = _amount(client, scaled, "hops", scaled["inventory_hops"][0]["amount"])
    assert back["planned_figures"] is None
    assert _brew(client, batch)["ibu"] == 33.3


def test_the_same_malt_in_more_water_is_a_weaker_beer(client):
    typed = _recipe(client, "Typed", batch_size=25.0)
    batch = _batch(client, _recipe(client, "Planned"))

    client.put(f"/batches/{batch['id']}", json={"batch_size": 25})

    planned = client.get(f"/batches/{batch['id']}").json()["planned_figures"]
    assert [planned[key] for key in FIGURES] == _of(typed)


def test_a_figure_typed_or_imported_stays_and_the_other_is_named(client, db_session):
    typed = _recipe(client, "Typed", malt=7.0)
    batch = _batch(client, _recipe(client, "Imported", og=1.050, fg=1.010))

    # Hops are in none of the three.
    assert _amount(client, batch, "hops", 45.0)["planned_figures"]["worked_out"] is None

    _amount(client, batch, "hops", 15.0)
    planned = _amount(client, batch, "fermentables", 7.0)["planned_figures"]
    assert (planned["og"], planned["fg"]) == (1.050, 1.010)
    assert planned["est_abv"] == pytest.approx(5.25, abs=0.01)  # of the two that stay
    assert planned["worked_out"] == {"og": typed["est_og"], "fg": typed["est_fg"]}
    # The IBU is worked out at the OG the page shows.
    assert planned["ibu"] == pytest.approx(batch["recipe"]["ibu"])

    brewed = _brew(client, batch)
    assert (brewed["og"], brewed["fg"]) == (1.050, 1.010)


def test_a_malt_of_unknown_strength_leaves_no_figure_behind(client):
    """An OG that can no longer be worked out is a dash, not the old one."""
    batch = _batch(client, _recipe(client, "Planned"))
    response = client.post("/inventory/fermentables", json={
        "name": "Something from the shelf", "type": "Grain", "amount": 1.0, "batch_id": batch["id"],
    })
    assert response.status_code == 201, response.text

    planned = client.get(f"/batches/{batch['id']}").json()["planned_figures"]
    assert (planned["est_og"], planned["est_abv"], planned["ibu"]) == (None, None, None)


def test_a_brewfather_batch_keeps_brewfather_s_record(client, db_session):
    batch = _batch(client, _recipe(client, "Imported"))
    db_session.get(models.Batches, batch["id"]).brewfather_data = {"_id": "x"}
    db_session.commit()

    assert _amount(client, batch, "fermentables", 7.0)["planned_figures"] is None


def test_a_cider_s_must_gives_its_own_figures(client):
    body = {
        "name": "Cider", "type": "Cider", "beverage_type": "cider", "batch_size": 20.0,
        "hops": [], "yeasts": [], "miscs": [],
        "fermentables": [
            {"name": "Apple juice", "type": "Juice", "amount": 20.0, "amount_is_weight": False, "potential": 1.050},
            {"name": "Sugar", "type": "Sugar", "amount": 0.5, "amount_is_weight": True, "yield_": 100},
        ],
    }
    recipe = client.post("/recipes", json=body)
    assert recipe.status_code == 201, recipe.text
    recipe = recipe.json()
    batch = _batch(client, recipe)
    sugar = batch["inventory_fermentables"][1]
    assert sugar["name"] == "Sugar"
    planned = client.patch(
        f"/batches/{batch['id']}/ingredients/fermentables/{sugar['id']}", json={"amount": 2.0}
    ).json()

    before = {row["key"]: row["planned"] for row in batch["as_brewed"]["figures"]}
    after = {row["key"]: row["planned"] for row in planned["as_brewed"]["figures"]}
    assert after["og"] > (before["og"] or 1.05) and after["og"] == round(planned["planned_figures"]["est_og"], 3)
    assert planned["planned_figures"]["ibu"] is None
