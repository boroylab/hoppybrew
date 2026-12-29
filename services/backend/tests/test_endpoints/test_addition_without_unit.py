"""An addition keeps its amount, and "no unit" stays no unit (#302)."""
import io

import pytest

RECIPE = {
    "name": "Unit porter", "type": "All Grain", "brewer": "", "asst_brewer": "", "version": 1,
    "batch_size": 20, "boil_size": 25, "boil_time": 60, "efficiency": 72,
    "fermentables": [], "hops": [], "yeasts": [],
}


def _recipe(client, **misc):
    body = {**RECIPE, "miscs": [{"name": "Lactic acid", "type": "Acid", "use": "Mash", **misc}]}
    created = client.post("/recipes", json=body)
    assert created.status_code in (200, 201), created.text
    return created.json()


def _through_beerxml(client, recipe_id):
    text = client.get(f"/recipes/{recipe_id}/export/beerxml").text.replace("Unit porter", "Unit stout")
    files = {"file": ("recipe.xml", io.BytesIO(text.encode()), "text/xml")}
    ids = client.post("/recipes/import/beerxml", files=files).json()["recipe_ids"]
    return text, client.get(f"/recipes/{ids[0]}").json()["miscs"][0]


@pytest.mark.parametrize("misc, unit", [
    ({"amount": 3.4, "amount_is_weight": False}, "ml"),
    ({"amount": 0.25, "amount_is_weight": True}, "g"),
    ({"amount": 5}, None),
    ({"amount": 2, "display_amount": "2 items"}, "items"),
])
def test_the_recipe_says_the_unit_and_beerxml_keeps_it(client, misc, unit):
    recipe = _recipe(client, **misc)
    assert recipe["miscs"][0]["unit"] == unit

    _, row = _through_beerxml(client, recipe["id"])
    assert (row["amount"], row["unit"]) == (pytest.approx(misc["amount"]), unit)
    assert row["amount_is_weight"] == misc.get("amount_is_weight")


def test_the_file_says_the_number_alone(client):
    text, _ = _through_beerxml(client, _recipe(client, amount=5)["id"])
    assert "<AMOUNT>0.005</AMOUNT>" in text and "<DISPLAY_AMOUNT>5</DISPLAY_AMOUNT>" in text
    assert "AMOUNT_IS_WEIGHT" not in text


def test_a_volume_from_another_program_is_still_millilitres(client):
    text, _ = _through_beerxml(client, _recipe(client, amount=5)["id"])
    text = text.replace("<DISPLAY_AMOUNT>5</DISPLAY_AMOUNT>", "").replace("Unit stout", "Unit bitter")
    files = {"file": ("recipe.xml", io.BytesIO(text.encode()), "text/xml")}
    ids = client.post("/recipes/import/beerxml", files=files).json()["recipe_ids"]
    row = client.get(f"/recipes/{ids[0]}").json()["miscs"][0]
    assert (row["amount"], row["unit"]) == (5, "ml")


def test_the_unit_is_not_written(client):
    recipe = _recipe(client, amount=5)
    body = {"name": "Lactic acid", "amount": 6, "unit": "g"}
    url = f"/recipes/{recipe['id']}/ingredients/miscs/{recipe['miscs'][0]['id']}"
    assert client.put(url, json=body).status_code == 422
