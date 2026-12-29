"""A Brewfather export with something missing or impossible in it."""

import io
import json

import pytest

import Database.Models as models


def _send(client, recipes, *, before=b"", **data):
    export = {"_type": "Brewfather_Export_User_1", "data": {"recipes": recipes, "batches": [], **data}}
    files = {"file": ("export.json", io.BytesIO(before + json.dumps(export).encode()), "application/json")}
    return client.post("/imports/brewfather", files=files)


def _recipe(name="Invented Ale", **parts):
    return {"_id": name, "name": name, "batchSize": 20, **parts}


def test_a_row_without_a_name_does_not_hide_every_recipe(client):
    """The import said it went well, and after it the recipe list could not be shown."""
    resp = _send(client, [_recipe(
        fermentables=[{"amount": 4}], hops=[{"amount": 30}], yeasts=[{"amount": 1}], miscs=[{"amount": 5}],
    )])
    assert resp.status_code == 200, resp.text
    listed = client.get("/recipes")
    assert listed.status_code == 200, listed.text
    [recipe] = listed.json()
    assert [recipe[part][0]["name"] for part in ("fermentables", "hops", "yeasts", "miscs")] == [
        "Unnamed Fermentable", "Unnamed Hop", "Unnamed Yeast", "Unnamed Addition",
    ]


@pytest.mark.parametrize("amount", [float("inf"), float("nan"), 10**400])
def test_a_figure_that_is_no_number_is_left_empty(client, amount):
    resp = _send(client, [_recipe(hops=[{"name": "H", "amount": amount, "time": amount}])])
    assert resp.status_code == 200, resp.text
    listed = client.get("/recipes")
    assert listed.status_code == 200, listed.text
    assert listed.json()[0]["hops"][0]["amount"] is None


def test_a_byte_order_mark_is_no_reason_to_refuse(client):
    assert _send(client, [_recipe()], before=b"\xef\xbb\xbf").status_code == 200


def test_yeast_in_litres_is_left_empty_and_named(client):
    """A litre of yeast became 1000 packs."""
    resp = _send(client, [_recipe(yeasts=[
        {"name": "Slurry", "amount": 1, "unit": "l"}, {"name": "Packs", "amount": 2, "unit": "pkg"},
        {"name": "Dry", "amount": 11.5, "unit": "g"},
    ])])
    assert resp.json()["stats"]["skipped"] == [
        "Invented Ale, Slurry: the amount is 1 l. HoppyBrew counts yeast in packs or grams, "
        "so it is left empty. Fill in how many packs it is."
    ]
    [recipe] = client.get("/recipes").json()
    assert {y["name"]: (y["amount"], y["amount_is_weight"]) for y in recipe["yeasts"]} == {
        "Slurry": (None, None), "Packs": (2, False), "Dry": (11.5, True),
    }


@pytest.mark.parametrize("parts", [{"hops": ["a word"]}, {"hops": 7}])
def test_a_damaged_export_says_so_and_saves_nothing(client, db_session, parts):
    resp = _send(client, [_recipe("Whole"), _recipe("Damaged", **parts)])
    assert resp.status_code == 400
    assert resp.json()["detail"] == (
        "This export is damaged or changed, so nothing was imported. Export it again."
    )
    assert db_session.query(models.Recipes).count() == 0


@pytest.mark.parametrize("data", [[], "x", None])
def test_an_export_without_its_data_is_not_imported_successfully(client, data):
    files = {"file": ("e.json", io.BytesIO(json.dumps({"data": data}).encode()), "application/json")}
    resp = client.post("/imports/brewfather", files=files)
    assert (resp.status_code, resp.json()["detail"]) == (400, "Provided file is not a Brewfather export")
