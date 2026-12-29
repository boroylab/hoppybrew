"""What a proposal of the AI chat does to a recipe: what it does not mention stays."""

import copy
import json
import os

import pytest
from sqlalchemy.orm import Session

import Database.Models as models
import Database.Schemas as schemas
from api import ai_tools
from modules import recipe_service, stock_ledger_service
from modules.ai_chat import proposals
from seeds.starter_library_data import MISCS
from tests.ai_fakes import compatible
from tests.test_endpoints.test_ai_chat import (  # noqa: F401
    BEER, NEW_BEER, ask, events_of, fake, make, on,
)
from tests.test_migrations.test_two_people_postgres import pg_engine  # noqa: F401


def propose(client, fake, arguments):  # noqa: F811
    """The card the AI's ``propose_recipe`` call gives."""
    fake.says(compatible(calls=[("propose_recipe", arguments)]), compatible("Have a look."))
    shown = [e["proposal"] for e in events_of(ask(client)) if e["type"] == "proposal"]
    assert shown, fake.posts[-1]["messages"][-1]["content"]
    return shown[-1]


def accept(client, card, mode):
    done = client.post(f"/ai/proposals/{card['id']}/accept", json={"mode": mode})
    assert done.status_code == 200, done.text
    return client.get(f"/recipes/{done.json()['saved_recipe_id']}").json()


def lines(card):
    return [(c["kind"], c["label"], c["before"], c["after"]) for c in card["changes"]]


# -- one more addition of the same hop (#422) --------------------------------

def _cascade(grams, minutes, alpha=6.0):
    return {"name": "Cascade", "amount": grams, "alpha": alpha, "use": "Boil", "time": minutes, "form": "Leaf"}


def _said(grams, minutes, **more):
    return {"name": "Cascade", "amount_g": grams, "use": "Boil", "time_min": minutes, **more}


@pytest.mark.parametrize("place", (0, 1, 2))
def test_one_more_addition_of_a_hop_leaves_the_others_alone(on, fake, place):  # noqa: F811
    recipe = make(on, {**BEER, "hops": [_cascade(20, 60), _cascade(30, 10)]})
    hops = [_said(20, 60), _said(30, 10)]
    hops.insert(place, _said(15, 20, alpha_percent=6))

    card = propose(on, fake, {"recipe_id": recipe["id"], "reason": "x", "recipe": {"hops": hops}})

    assert lines(card) == [("added", "Cascade", None, "15 g, Boil 20 min, 6% alpha")]
    assert card["warnings"] == [] and card["figures"]["after"]["ibu"] == pytest.approx(29.2, abs=0.05)
    saved = accept(on, card, "update")
    assert sorted((h["time"], h["amount"], h["alpha"], h["form"]) for h in saved["hops"]) == [
        (10, 30, 6.0, "Leaf"), (20, 15, 6.0, None), (60, 20, 6.0, "Leaf"),
    ]


def test_two_packs_of_a_hop_in_another_order_keep_their_own_alpha(on, fake):  # noqa: F811
    recipe = make(on, {**BEER, "hops": [_cascade(20, 60, 5.0), _cascade(30, 60, 9.0)]})

    card = propose(on, fake, {"recipe_id": recipe["id"], "reason": "x", "recipe": {
        "notes": "Mash at 67.", "hops": [_said(30, 60), _said(20, 60)]}})

    assert [c["label"] for c in card["changes"]] == ["Notes"]
    assert sorted((h["amount"], h["alpha"]) for h in accept(on, card, "update")["hops"]) == [(20, 5.0), (30, 9.0)]


def test_a_hop_that_moves_still_keeps_its_alpha(on, fake):  # noqa: F811
    recipe = make(on, {**BEER, "hops": [_cascade(20, 60), _cascade(30, 10, 9.0)]})

    card = propose(on, fake, {"recipe_id": recipe["id"], "reason": "x", "recipe": {
        "hops": [_said(30, 5), _said(20, 60)]}})

    assert lines(card) == [("changed", "Cascade", "30 g, Boil 10 min, 9% alpha", "30 g, Boil 5 min, 9% alpha")]


def test_a_second_line_of_the_same_sugar_leaves_the_first_alone(on, fake):  # noqa: F811
    sugar = {"name": "Sugar", "type": "Sugar", "yield_": 100.0, "color": 1.0}
    recipe = make(on, {**BEER, "fermentables": [*BEER["fermentables"], {**sugar, "amount": 0.5, "stage": "boil"}]})

    card = propose(on, fake, {"recipe_id": recipe["id"], "reason": "x", "recipe": {"fermentables": [
        {"name": "Pale malt", "type": "Grain", "amount_kg": 4.5},
        {"name": "Sugar", "type": "Sugar", "amount_kg": 0.2, "yield_percent": 100},
        {"name": "Sugar", "type": "Sugar", "amount_kg": 0.5}]}})

    assert lines(card) == [("added", "Sugar", None, "0.2 kg, 100% yield")]
    saved = accept(on, card, "update")
    assert sorted((f["amount"], f["stage"]) for f in saved["fermentables"][1:]) == [(0.2, None), (0.5, "boil")]


# -- an addition printed in ounces or teaspoons (#420) ------------------------

ADDITIONS = """
<MISC><NAME>Coriander</NAME><VERSION>1</VERSION><TYPE>Spice</TYPE><USE>Boil</USE><TIME>10</TIME>
<AMOUNT>0.0141748</AMOUNT><AMOUNT_IS_WEIGHT>TRUE</AMOUNT_IS_WEIGHT><DISPLAY_AMOUNT>0.5 oz</DISPLAY_AMOUNT></MISC>
<MISC><NAME>Gypsum</NAME><VERSION>1</VERSION><TYPE>Water Agent</TYPE><USE>Mash</USE><TIME>60</TIME>
<AMOUNT>0.00492892</AMOUNT><AMOUNT_IS_WEIGHT>FALSE</AMOUNT_IS_WEIGHT><DISPLAY_AMOUNT>1 tsp</DISPLAY_AMOUNT></MISC>
<MISC><NAME>Irish moss</NAME><VERSION>1</VERSION><TYPE>Fining</TYPE><USE>Boil</USE><TIME>10</TIME>
<AMOUNT>0.005</AMOUNT><AMOUNT_IS_WEIGHT>TRUE</AMOUNT_IS_WEIGHT><DISPLAY_AMOUNT>5 g</DISPLAY_AMOUNT></MISC>
<MISC><NAME>Tablet</NAME><VERSION>1</VERSION><TYPE>Fining</TYPE><USE>Boil</USE><TIME>10</TIME>
<AMOUNT>1</AMOUNT><AMOUNT_IS_WEIGHT>FALSE</AMOUNT_IS_WEIGHT><DISPLAY_AMOUNT>1 item</DISPLAY_AMOUNT></MISC>
"""
IMPORTED = f"""<?xml version="1.0" encoding="UTF-8"?><RECIPES><RECIPE><NAME>Imported</NAME><VERSION>1</VERSION>
<TYPE>All Grain</TYPE><BREWER>x</BREWER><BATCH_SIZE>20</BATCH_SIZE><BOIL_SIZE>25</BOIL_SIZE><BOIL_TIME>60</BOIL_TIME>
<EFFICIENCY>74</EFFICIENCY><FERMENTABLES>
<FERMENTABLE><NAME>Pale malt</NAME><VERSION>1</VERSION><TYPE>Grain</TYPE><AMOUNT>4.5</AMOUNT><YIELD>80</YIELD>
<COLOR>3</COLOR><RECOMMEND_MASH>TRUE</RECOMMEND_MASH></FERMENTABLE>
<FERMENTABLE><NAME>Honey</NAME><VERSION>1</VERSION><TYPE>Sugar</TYPE><AMOUNT>0.5</AMOUNT><YIELD>80</YIELD>
<COLOR>1</COLOR><ADD_AFTER_BOIL>TRUE</ADD_AFTER_BOIL></FERMENTABLE></FERMENTABLES>
<HOPS><HOP><NAME>Cascade</NAME><VERSION>1</VERSION><ALPHA>6</ALPHA><AMOUNT>0.04</AMOUNT><USE>Boil</USE>
<TIME>60</TIME></HOP></HOPS>
<YEASTS><YEAST><NAME>US-05</NAME><VERSION>1</VERSION><TYPE>Ale</TYPE><FORM>Dry</FORM><AMOUNT>0.0115</AMOUNT>
<AMOUNT_IS_WEIGHT>TRUE</AMOUNT_IS_WEIGHT><ATTENUATION>78</ATTENUATION></YEAST></YEASTS>
<MISCS>{ADDITIONS}</MISCS><EST_OG>1.050</EST_OG><EST_FG>1.011</EST_FG></RECIPE></RECIPES>"""


@pytest.fixture
def imported(on):  # noqa: F811
    got = on.post("/recipes/import/beerxml", files={"file": ("r.xml", IMPORTED.encode(), "text/xml")})
    assert got.status_code in (200, 201), got.text
    [recipe] = [r for r in on.get("/recipes").json() if r["name"] == "Imported"]
    return on.get(f"/recipes/{recipe['id']}").json()


@pytest.mark.parametrize("mode", ("update", "new"))
def test_scaling_keeps_the_ounce_and_the_teaspoon(on, fake, imported, mode):  # noqa: F811
    card = propose(on, fake, {
        "recipe_id": imported["id"], "reason": "x", "scale_to_batch_size_l": 40, "recipe": {}})

    saved = {m["name"]: (round(m["amount"], 2), m["display_amount"]) for m in accept(on, card, mode)["miscs"]}
    assert saved == {
        "Coriander": (28.35, "1 oz"), "Gypsum": (9.86, "2 tsp"),
        "Irish moss": (10, "10 g"), "Tablet": (2, "2 items"),
    }
    texts = {c["label"]: (c["before"], c["after"]) for c in card["changes"] if c["group"] == "Addition"}
    assert texts["Coriander"][1].startswith("28.35 g") and texts["Gypsum"][1].startswith("9.86 ml")


# -- what nobody asked to change (#421) ---------------------------------------

def _stored(db_session, recipe_id):
    db_session.expire_all()
    return db_session.get(models.Recipes, recipe_id)


def _with_water(db_session, recipe_id):
    recipe = _stored(db_session, recipe_id)
    recipe.source_water_profile = models.WaterProfiles(name="Tap", profile_type="source")
    recipe.target_water_profile = models.WaterProfiles(name="Pilsen", profile_type="target")
    recipe.hops[0].cohumulone = 33.0
    db_session.commit()
    return recipe.source_water_profile_id, recipe.target_water_profile_id


def _kept(recipe):
    """What only an import knows: no request has a field for it."""
    return {
        "after the boil": [f.name for f in recipe.fermentables if f.add_after_boil],
        "mash": [f.name for f in recipe.fermentables if f.recommend_mash],
        "cohumulone": [h.cohumulone for h in recipe.hops],
        "water": (recipe.source_water_profile_id, recipe.target_water_profile_id),
    }


MORE_HOPS = {"hops": [{"name": "Cascade", "amount_g": 45, "use": "Boil", "time_min": 60}]}


@pytest.mark.parametrize("mode", ("update", "new"))
def test_a_change_of_a_hop_leaves_the_rest_alone(on, fake, imported, db_session, mode):  # noqa: F811
    water = _with_water(db_session, imported["id"])

    card = propose(on, fake, {"recipe_id": imported["id"], "reason": "x", "recipe": MORE_HOPS})
    assert [c["label"] for c in card["changes"]] == ["Cascade"]
    saved = accept(on, card, mode)

    assert saved["hops"][0]["amount"] == 45
    assert _kept(_stored(db_session, saved["id"])) == {
        "after the boil": ["Honey"], "mash": ["Pale malt"], "cohumulone": [33.0], "water": water,
    }


def test_a_change_of_the_malt_counts_the_honey_as_the_recipe_page_does(on, fake, imported):  # noqa: F811
    malts = {"fermentables": [{"name": "Pale malt", "type": "Grain", "amount_kg": 4.6},
                              {"name": "Honey", "type": "Sugar", "amount_kg": 0.5}]}
    accept(on, propose(on, fake, {"recipe_id": imported["id"], "reason": "x", "recipe": MORE_HOPS}), "update")
    card = propose(on, fake, {"recipe_id": imported["id"], "reason": "x", "recipe": malts})

    recipe = on.get(f"/recipes/{imported['id']}").json()
    malt = recipe["fermentables"][0]
    by_hand = on.put(
        f"/recipes/{recipe['id']}/ingredients/fermentables/{malt['id']}",
        json={k: malt[k] for k in ("name", "type", "yield_", "color")} | {"amount": 4.6},
    )
    assert by_hand.status_code == 200, by_hand.text
    recipe = on.get(f"/recipes/{imported['id']}").json()
    assert recipe["est_og"] == pytest.approx(1.0523, abs=0.0001)
    assert card["figures"]["after"]["og"] == recipe["est_og"]


def test_the_ai_is_told_what_goes_in_after_the_boil(on, imported, db_session):  # noqa: F811
    told, failed = ai_tools.run(
        db_session, ai_tools.Context(None, 1), "get_recipe", {"recipe_id": imported["id"]})
    assert not failed and json.loads(told)["goes_in_after_the_boil"] == ["Honey"]


def _rows_to_send(recipe):
    return {
        kind: [{k: v for k, v in row.items() if k in schema.model_fields} for row in recipe[kind]]
        for kind, (_model, schema, _label) in recipe_service.RECIPE_INGREDIENTS.items()
    }


def test_a_full_save_of_a_recipe_keeps_what_it_cannot_send(on, imported, db_session):  # noqa: F811
    """``PUT /recipes/{id}`` writes the ingredient rows anew."""
    water = _with_water(db_session, imported["id"])
    rows = _rows_to_send(imported)
    body = {k: v for k, v in imported.items() if k in schemas.RecipeBase.model_fields and k not in rows} | rows
    # In another order, with more honey and a plain honey that is new.
    body["fermentables"] = [
        {"name": "Honey", "type": "Sugar", "amount": 0.6, "yield_": 80, "stage": "boil"},
        *reversed(body["fermentables"]),
    ]

    got = on.put(f"/recipes/{imported['id']}", json=body)
    assert got.status_code == 200, got.text

    recipe = _stored(db_session, imported["id"])
    assert _kept(recipe) == {
        "after the boil": ["Honey"], "mash": ["Pale malt"], "cohumulone": [33.0], "water": water,
    }
    assert [f.amount for f in recipe.fermentables if f.add_after_boil] == [0.5]


def test_make_it_mine_keeps_the_honey_after_the_boil(on, imported, db_session):  # noqa: F811
    """The same ingredients at the same size are the same beer."""
    body = {"batch_size": 20, **_rows_to_send(imported)}
    figures = on.post(f"/recipes/{imported['id']}/make-it-mine/figures", json=body).json()
    assert figures["yours"]["og"] == figures["original"]["og"]

    saved = on.post(f"/recipes/{imported['id']}/make-it-mine", json={**body, "name": "Mine", "shopping": []})
    assert saved.status_code == 201, saved.text
    mine = _stored(db_session, saved.json()["recipe"]["id"])
    assert [f.name for f in mine.fermentables if f.add_after_boil] == ["Honey"]
    assert mine.est_og == figures["yours"]["og"]


# -- a suggestion outside the usual (#450) ------------------------------------

def _new(**change):
    arguments = copy.deepcopy(NEW_BEER)
    arguments["recipe"].update(change)
    return arguments


def _hop(**change):
    return [{"name": "Goldings", "amount_g": 40, "alpha_percent": 5, "use": "Boil", "time_min": 60, **change}]


UNUSUAL = {
    "4 kg of hops": ({"hops": _hop(amount_g=4000)}, ["4000 g of hops in 20 L", "IBU is above"]),
    "a hop that boils longer than the boil": (
        {"boil_time_min": 60, "hops": _hop(time_min=600)}, ["boils for 600 minutes, but the boil takes 60"]),
    "a boil of ten hours": ({"hops": _hop(time_min=600)}, ["A boil of 600 minutes"]),
    "a dry hop in minutes": ({"hops": _hop(use="Dry Hop", time_min=4)}, ["less than half a day"]),
    "a wrong unit of salt": ({"miscs": [
        {"name": "Gypsum", "type": "Water Agent", "use": "Mash", "amount_g": 500},
        {"name": "Campden", "type": "Stabiliser", "use": "Mash", "amount_items": 200},
    ]}, ["Gypsum: 500 g in 20 L", "Campden: 200 pcs in 20 L"]),
    "sorbate before fermentation": ({"miscs": [
        {"name": "Potassium sorbate", "type": "Stabiliser", "use": "Primary", "amount_g": 4},
    ]}, ["sorbate holds the yeast back"]),
    "ale yeast at 45 degrees": (
        {"fermentation": {"primary": {"days": 14, "temperature_c": 45}}}, ["Most yeasts do not work at 45 °C"]),
    "warmer than the yeast itself says": ({
        "fermentation": {"primary": {"days": 14, "temperature_c": 26}},
        "yeasts": [{"name": "English Ale", "attenuation_percent": 72, "min_temperature_c": 18,
                    "max_temperature_c": 22}],
    }, ["English Ale works at 18 to 22 °C, but the primary is at 26 °C"]),
    "more CO2 than a bottle holds": ({"co2_volumes": 6}, ["6.0 volumes of CO2"]),
    "a very strong wort": ({"fermentables": [
        {"name": "Maris Otter", "type": "Grain", "amount_kg": 12, "yield_percent": 81},
    ]}, ["An OG of 1.1", "% alcohol is more than many yeasts"]),
}


@pytest.mark.parametrize("name", UNUSUAL)
def test_the_card_says_what_lies_outside_the_usual(on, fake, name):  # noqa: F811
    change, expected = UNUSUAL[name]
    warnings = propose(on, fake, _new(**change))["warnings"]
    for words in expected:
        assert any(words in text for text in warnings), (words, warnings)


#: What brewers do, and the app's own library advises: no warning.
USUAL = {
    "the bitter itself": {},
    "a hazy IPA": {
        "boil_time_min": 60, "fermentation": {"primary": {"days": 10, "temperature_c": 21}}, "co2_volumes": 2.5,
        "hops": [*_hop(), {"name": "Citra", "amount_g": 400, "alpha_percent": 12, "use": "Dry Hop", "days": 3}],
        "miscs": [{"name": "Gypsum", "type": "Water Agent", "use": "Mash", "amount_g": 12},
                  {"name": "Lactic acid", "type": "Water Agent", "use": "Mash", "amount_ml": 6},
                  {"name": "Mango", "type": "Flavor", "use": "Secondary", "amount_g": 4000}],
    },
    "a cold lager": {"fermentation": {"primary": {"days": 21, "temperature_c": 9}}},
    "warm kveik": {
        "fermentation": {"primary": {"days": 4, "temperature_c": 37}},
        "yeasts": [{"name": "Kveik", "attenuation_percent": 78, "min_temperature_c": 25, "max_temperature_c": 40}],
    },
    "every addition of the library at its dose": {"miscs": [
        {"name": m["name"], "type": m["type"], "use": "Stabilise" if m["use"] == "Must" else m["use"],
         f"amount_{'items' if m['amount'][1] == 'tablet' else m['amount'][1]}": m["amount"][0]}
        for m in MISCS
    ]},
}


@pytest.mark.parametrize("name", USUAL)
def test_what_is_usual_has_no_warning(on, fake, name):  # noqa: F811
    assert propose(on, fake, _new(**USUAL[name]))["warnings"] == []


def test_a_change_is_not_warned_of_what_the_recipe_was_already(on, fake):  # noqa: F811
    recipe = make(on, {**BEER, "boil_time": 30, "carbonation_used": "4 volumes CO2"})
    card = propose(on, fake, {"recipe_id": recipe["id"], "reason": "x", "recipe": {"notes": "Mash at 67."}})
    # The hop of 60 minutes is no news; a bottle that may burst is said each time.
    assert len(card["warnings"]) == 1 and "can burst" in card["warnings"][0]


# -- days are for dry hops (#450) ---------------------------------------------

def test_zero_days_beside_sixty_minutes_is_sixty_minutes(on, fake):  # noqa: F811
    recipe = make(on, {**BEER, "ibu": 30.0})
    card = propose(on, fake, {"recipe_id": recipe["id"], "reason": "x", "recipe": {"hops": [
        {"name": "Cascade", "amount_g": 40, "alpha_percent": 6, "use": "Boil", "time_min": 60, "days": 0},
        {"name": "Citra", "amount_g": 50, "alpha_percent": 12, "use": "Dry Hop", "days": 3, "time_min": 0},
    ]}})
    assert lines(card) == [("added", "Citra", None, "50 g, Dry Hop 3 days, 12% alpha")]
    saved = accept(on, card, "update")
    assert [(h["name"], h["time"]) for h in saved["hops"]] == [("Cascade", 60), ("Citra", 3)]
    assert saved["ibu"] == 30.0


def test_and_in_a_new_recipe(on, fake):  # noqa: F811
    with_days, without = (
        propose(on, fake, _new(hops=_hop(**more)))["figures"]["after"]["ibu"] for more in ({"days": 0}, {}))
    assert with_days == without > 10


# -- what was deleted since (#450) --------------------------------------------

@pytest.mark.skipif(not os.getenv("TEST_POSTGRES_URL"), reason="SQLite does not check a link")
def test_a_deleted_stock_item_or_style_does_not_keep_a_proposal_from_being_saved(pg_engine):  # noqa: F811
    with Session(pg_engine) as db:
        style = models.BeerStyle(name="Ordinary Bitter", beverage_type="beer")
        item = models.StockItem(name="Pale malt", category="fermentable", default_unit="kg")
        chat = models.AIChat(user_id=None, title="t")
        db.add_all([style, item, chat])
        db.flush()
        recipe = models.Recipes(
            name="R", batch_size=20, is_batch=False, version=1, beverage_type="beer", efficiency=72, boil_time=60,
            fermentables=[models.RecipeFermentable(
                name="Pale malt", amount=4.5, yield_=80, type="Grain", stock_item_id=item.id)],
            yeasts=[models.RecipeYeast(name="Y", attenuation=78, amount=1)],
        )
        db.add(recipe)
        db.flush()
        ids = []
        for arguments in (
            {"recipe_id": recipe.id, "reason": "x", "recipe": {"notes": "Mash at 67."}},
            _new(style="Ordinary Bitter"),
        ):
            built = proposals.build(db, proposals.parse_input(arguments))
            row = models.AIProposal(
                chat_id=chat.id, kind=built.kind, recipe_id=built.recipe_id,
                recipe_fingerprint=built.fingerprint, body=built.body, summary=built.summary)
            db.add(row)
            db.flush()
            ids.append(row.id)
        db.commit()
        stock_ledger_service.delete_stock_item(db, item.id)
        db.delete(style)
        db.commit()

        changed, new = (
            db.get(models.Recipes, proposals.accept(db, i, None, "new").saved_recipe_id) for i in ids)
        assert changed.notes == "Mash at 67." and changed.fermentables[0].stock_item_id is None
        assert new.name == "Best Bitter" and new.style_id is None


# -- a note longer than the AI is shown --------------------------------------

_LONG = "Mash at 67 °C. " + "Stir well and wait. " * 200 + "Rack on the fourth day."
_HOP_NOTE = "From the garden. " * 30 + "Weighed wet."


def _with_long_notes(client):
    return make(client, {**BEER, "notes": _LONG, "hops": [{**_cascade(20, 60), "notes": _HOP_NOTE}]})


def _shown(db_session, recipe_id):
    return ai_tools.recipe_detail(db_session.get(models.Recipes, recipe_id), None)


def test_the_end_of_a_long_note_stays_when_the_ai_sends_back_what_it_was_shown(on, fake, db_session):  # noqa: F811
    recipe = _with_long_notes(on)
    shown = _shown(db_session, recipe["id"])
    assert shown["notes"].endswith("[cut]") and shown["hops"][0]["notes"].endswith("[cut]")

    card = propose(on, fake, {"recipe_id": recipe["id"], "reason": "x", "recipe": {
        "notes": shown["notes"], "hops": [_said(25, 60, notes=shown["hops"][0]["notes"])]}})

    assert [c["label"] for c in card["changes"]] == ["Cascade"]
    saved = accept(on, card, "update")
    assert saved["notes"].strip() == _LONG and saved["hops"][0]["notes"].strip() == _HOP_NOTE


def test_a_changed_start_keeps_the_end_of_a_long_note(on, fake, db_session):  # noqa: F811
    recipe = _with_long_notes(on)
    changed = _shown(db_session, recipe["id"])["notes"].replace("67 °C", "65 °C")

    card = propose(on, fake, {"recipe_id": recipe["id"], "reason": "x", "recipe": {"notes": changed}})

    assert accept(on, card, "update")["notes"].strip() == _LONG.replace("67 °C", "65 °C")


def test_a_short_note_does_not_replace_a_long_one_unseen(on, fake):  # noqa: F811
    recipe = _with_long_notes(on)
    fake.says(
        compatible(calls=[("propose_recipe", {
            "recipe_id": recipe["id"], "reason": "x", "recipe": {"notes": "Mash at 65 °C."}})]),
        compatible("I left the notes alone."))

    assert not [e for e in events_of(ask(on)) if e["type"] == "proposal"]
    assert "longer than you were shown" in fake.posts[-1]["messages"][-1]["content"]
