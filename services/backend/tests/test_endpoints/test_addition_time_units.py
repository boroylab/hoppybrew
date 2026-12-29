"""A misc in the fermenter is timed in days, kept in minutes (#316).

Seven days of vanilla is 10080 in ``time``, as BeerXML and Brewfather's import
have it. A bare 7 may be days or minutes, and is left as it is.
"""
import io

import pytest

from modules.ai_chat import proposals
from modules.dry_hop_time import addition_minutes, is_fermenter_use

RECIPE = {
    "name": "Vanilla porter", "type": "All Grain", "brewer": "", "asst_brewer": "",
    "version": 1, "batch_size": 20, "boil_size": 25, "boil_time": 60, "efficiency": 72,
    "fermentables": [], "hops": [], "yeasts": [],
}


def _misc(**over):
    return {"name": "Vanilla", "type": "Spice", "use": "Secondary", "amount": 10, "amount_is_weight": True, **over}


def _import(client, text):
    # Under another name: a recipe that is there already is skipped.
    text = text.replace("Vanilla porter", "Vanilla stout")
    files = {"file": ("recipe.xml", io.BytesIO(text.encode()), "text/xml")}
    response = client.post("/recipes/import/beerxml", files=files)
    assert response.status_code == 200, response.text
    return client.get(f"/recipes/{response.json()['recipe_ids'][0]}").json()


def _exported(client, **misc):
    created = client.post("/recipes", json={**RECIPE, "miscs": [_misc(**misc)]})
    assert created.status_code in (200, 201), created.text
    response = client.get(f"/recipes/{created.json()['id']}/export/beerxml")
    assert response.status_code == 200, response.text
    return response.text


@pytest.mark.parametrize("time, text, minutes", [
    (10080, None, 10080), (10080, "7 days", 10080), (7, "7 days", 10080), (0.5, "12 hours", 720),
    (7, None, 7), (7, "7 min", 7), (60, "60 min", 60), (0, "0 days", 0), (None, "7 days", None),
])
def test_the_text_beside_a_time_says_when_it_is_days(time, text, minutes):
    assert addition_minutes(time, text) == minutes


@pytest.mark.parametrize("use, stays", [
    ("Primary", True), ("secondary", True), ("Must", True), ("Stabilise", True), ("Fermentation", True),
    ("Boil", False), ("Mash", False), ("Bottling", False), (None, False),
])
def test_what_stays_in_the_fermenter(use, stays):
    assert is_fermenter_use(use) is stays


def test_seven_days_leave_and_return_through_beerxml(client):
    xml = _exported(client, time=10080)
    assert "<TIME>10080.0</TIME>" in xml and "<DISPLAY_TIME>7 days</DISPLAY_TIME>" in xml
    assert _import(client, xml)["miscs"][0]["time"] == 10080


def test_days_written_as_days_are_exported_as_minutes(client):
    assert "<TIME>10080.0</TIME>" in _exported(client, time=7, display_time="7 days")


def test_a_bare_seven_is_not_guessed_at(client):
    xml = _exported(client, time=7)
    assert "<TIME>7.0</TIME>" in xml and "DISPLAY_TIME" not in xml
    assert _import(client, xml)["miscs"][0]["time"] == 7


def test_a_file_with_days_in_both_places_is_read_as_days(client):
    xml = _exported(client, time=10080).replace("<TIME>10080.0</TIME>", "<TIME>7</TIME>")
    assert _import(client, xml)["miscs"][0]["time"] == 10080


def test_a_proposal_says_days():
    doc = {"name": "Vanilla", "amount_g": 10, "use": "Secondary", "time_min": 10080}
    assert "Secondary 7 days" in proposals.ingredient_text("miscs", doc)
    assert "Boil 10 min" in proposals.ingredient_text("miscs", {**doc, "use": "Boil", "time_min": 10})
