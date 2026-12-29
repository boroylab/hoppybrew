"""BeerXML export of text that XML cannot hold."""

import io

import pytest
from defusedxml.ElementTree import fromstring

import Database.Models as models
from modules.beerxml_exporter import _for_xml
from modules.recipe_estimates import estimate_recipe


def test_a_note_with_a_character_xml_has_no_place_for_is_exported(client):
    """One such note, pasted from a word processor, and nothing could be exported."""
    made = client.post("/recipes", json={
        "name": "Pasted", "batch_size": 20, "notes": "One\vtwo\x02 \u017eite\u010dn\u00fd",
        "fermentables": [], "hops": [], "miscs": [], "yeasts": [],
    })
    resp = client.get(f"/recipes/{made.json()['id']}/export/beerxml")
    assert resp.status_code == 200, resp.text
    back = client.post("/recipes/import/beerxml", files={
        "file": ("r.xml", io.BytesIO(resp.text.replace("Pasted", "Again").encode()), "application/xml"),
    }).json()
    recipe = client.get(f"/recipes/{back['recipe_ids'][0]}").json()
    assert recipe["notes"] == "One\ntwo \u017eite\u010dn\u00fd"


def test_only_what_xml_can_hold_is_kept():
    """The characters of the XML 1.0 standard, at both ends of every range."""
    kept = "\t\n\r ~\x7f\ud7ff\ue000\ufffd\U00010000\U0010ffff"
    dropped = "\x00\x08\x0c\x0e\x1f\ud800\udbff\udc00\udfff\ufffe\uffff"
    assert _for_xml(kept) == kept
    assert _for_xml(dropped) == ""
    assert _for_xml("One\vtwo") == "One\ntwo"


def test_juice_in_a_beer_is_weighed_in_the_file_and_litres_again_here(client, db_session):
    """2 L of juice at 1.050 are 2.1 kg, not 2 kg of something 8 times as strong (#461)."""
    made = client.post("/recipes", json={
        "name": "Apple ale", "batch_size": 10, "hops": [], "miscs": [], "yeasts": [],
        "fermentables": [{
            "name": "Apple juice", "type": "Juice", "amount": 2, "amount_is_weight": False, "potential": 1.05,
        }],
    })
    # By hand: 2 L x 50 points in 10 L of beer are 10 points.
    recipe = client.get(f"/recipes/{made.json()['id']}").json()
    row = db_session.get(models.Recipes, recipe["id"])
    assert estimate_recipe(row).og == pytest.approx(1.010, abs=0.0005)

    xml = client.get(f"/recipes/{recipe['id']}/export/beerxml").text
    row = fromstring(xml).find(".//FERMENTABLE")
    assert float(row.findtext("AMOUNT")) == pytest.approx(2.1)
    # 100 points x litres in 2.1 kg, against 384 for a kilogram of sugar at 1.046.
    assert float(row.findtext("POTENTIAL")) == pytest.approx(1 + 0.046 * (100 / 2.1) / 384, abs=0.00005)
    assert row.findtext("DISPLAY_AMOUNT") == "2 L"

    back = client.post("/recipes/import/beerxml", files={
        "file": ("r.xml", io.BytesIO(xml.replace("Apple ale", "Again").encode()), "application/xml"),
    }).json()
    (juice,) = client.get(f"/recipes/{back['recipe_ids'][0]}").json()["fermentables"]
    assert (juice["amount"], juice["amount_is_weight"], juice["potential"]) == (2, False, 1.05)
