"""A BeerXML recipe comes with its mash, water, style and equipment (#276).

Profiles are shared, so a second import, or a second recipe with the same pot,
must not add a second one. What a recipe has no place for is named.
"""

import io
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

import pytest

import Database.Models as models

EQUIPMENT = """<EQUIPMENT><NAME>Example Kettle 40 L</NAME><VERSION>1</VERSION>
<BOIL_SIZE>27.5</BOIL_SIZE><BATCH_SIZE>20</BATCH_SIZE><TUN_VOLUME>38.5 L</TUN_VOLUME>
<TUN_WEIGHT>9</TUN_WEIGHT><TUN_SPECIFIC_HEAT>0.12</TUN_SPECIFIC_HEAT><TOP_UP_WATER>0</TOP_UP_WATER>
<TRUB_CHILLER_LOSS>1.5</TRUB_CHILLER_LOSS><EVAP_RATE>9</EVAP_RATE><BOIL_TIME>60</BOIL_TIME>
<CALC_BOIL_VOLUME>TRUE</CALC_BOIL_VOLUME><LAUTER_DEADSPACE>0.8</LAUTER_DEADSPACE>
<HOP_UTILIZATION>100</HOP_UTILIZATION><NOTES>On the balcony</NOTES></EQUIPMENT>"""
WATER = """<WATER><NAME>Example Tap</NAME><VERSION>1</VERSION><AMOUNT>30</AMOUNT>
<CALCIUM>52,5</CALCIUM><BICARBONATE>120</BICARBONATE><SULFATE>40</SULFATE><CHLORIDE>25</CHLORIDE>
<SODIUM>11</SODIUM><MAGNESIUM>8</MAGNESIUM><PH>7.4</PH><NOTES>In spring</NOTES></WATER>"""
WATERS = f"<WATERS>{WATER}</WATERS>"
MASH = """<MASH><NAME>Example Two Steps</NAME><VERSION>1</VERSION><GRAIN_TEMP>20</GRAIN_TEMP>
<SPARGE_TEMP>76</SPARGE_TEMP><PH>5.4</PH><MASH_STEPS>
<MASH_STEP><NAME>Rest</NAME><VERSION>1</VERSION><TYPE>Infusion</TYPE>
<INFUSE_AMOUNT>13.5</INFUSE_AMOUNT><STEP_TEMP>66.5</STEP_TEMP><STEP_TIME>60</STEP_TIME>
<END_TEMP>66.5</END_TEMP><DESCRIPTION>Add 13.5 l of water at 73 C</DESCRIPTION></MASH_STEP>
<MASH_STEP><NAME>Out</NAME><VERSION>1</VERSION><TYPE>Temperature</TYPE><RAMP_TIME>5</RAMP_TIME>
<STEP_TEMP>76</STEP_TEMP><STEP_TIME>10</STEP_TIME></MASH_STEP></MASH_STEPS></MASH>"""
STYLE = """<STYLE><NAME>Example Bitter</NAME><VERSION>1</VERSION><CATEGORY>British Bitter</CATEGORY>
<CATEGORY_NUMBER>11</CATEGORY_NUMBER><STYLE_LETTER>A</STYLE_LETTER><STYLE_GUIDE>BJCP</STYLE_GUIDE>
<TYPE>Ale</TYPE><OG_MIN>1.030</OG_MIN><OG_MAX>1.039</OG_MAX><FG_MIN>1.007</FG_MIN>
<FG_MAX>1.011</FG_MAX><IBU_MIN>25</IBU_MIN><IBU_MAX>35</IBU_MAX><COLOR_MIN>8</COLOR_MIN>
<COLOR_MAX>14</COLOR_MAX><NOTES>For a long evening</NOTES></STYLE>"""
EVERYTHING = STYLE + EQUIPMENT + WATERS + MASH
PROFILES = (models.EquipmentProfiles, models.WaterProfiles, models.MashProfiles)


def _recipe(inside=EVERYTHING, name="Whole Recipe"):
    return (
        f"<RECIPE><NAME>{name}</NAME><VERSION>1</VERSION><TYPE>All Grain</TYPE>"
        f"<BATCH_SIZE>20</BATCH_SIZE><BOIL_SIZE>27.5</BOIL_SIZE><BOIL_TIME>60</BOIL_TIME>"
        f"<FERMENTABLES><FERMENTABLE><NAME>Pale</NAME><VERSION>1</VERSION><TYPE>Grain</TYPE>"
        f"<AMOUNT>4</AMOUNT></FERMENTABLE></FERMENTABLES>{inside}</RECIPE>"
    )


def _import(client, *recipes, xml=None):
    content = xml or f"<RECIPES>{''.join(recipes)}</RECIPES>"
    response = client.post(
        "/recipes/import/beerxml",
        files={"file": ("recipes.xml", io.BytesIO(content.encode()), "application/xml")},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _saved(db_session, name="Whole Recipe"):
    db_session.expire_all()
    return db_session.query(models.Recipes).filter(models.Recipes.name == name).one()


def _counts(db_session):
    return [db_session.query(model).count() for model in PROFILES]


def _export(client, recipe):
    response = client.get(f"/recipes/{recipe.id}/export/beerxml")
    assert response.status_code == 200, response.text
    return response.text


def test_the_recipe_gets_all_there_is_a_place_for(client, db_session):
    said = _import(client, _recipe())["errors"]
    recipe = _saved(db_session)

    pot = recipe.equipment
    assert (pot.name, pot.max_volume, pot.tun_volume, pot.evap_rate, pot.hop_utilization) == (
        "Example Kettle 40 L", 40, 38.5, 9, 100
    )
    assert pot.calc_boil_volume is True and pot.notes == "On the balcony"

    water = recipe.source_water_profile
    assert (water.name, water.description) == ("Example Tap", "In spring")
    assert [float(getattr(water, ion)) for ion in ("calcium", "bicarbonate", "ph")] == [52.5, 120, 7.4]
    assert recipe.target_water_profile is None

    style = recipe.style_profile
    assert (style.name, style.og_min, style.ibu_max, style.notes) == (
        "Example Bitter", "1.03", "35", "For a long evening"
    )

    mash = db_session.query(models.MashProfiles).filter_by(name="Example Two Steps").one()
    assert (mash.grain_temp, mash.sparge_temp, mash.ph) == (20, 76, 5.4)
    assert [(s.type, s.step_temp, s.step_time, s.ramp_time, s.description) for s in mash.steps] == [
        ("Infusion", 66.5, 60, None, None), ("Temperature", 76, 10, 5, None)
    ]
    assert any('"Example Two Steps" is in your mash profiles' in line for line in said)
    assert any("the water of the mash steps (13.5 L) is left out" in line for line in said)
    assert len(said) == 2
    # The recipe page reads it.
    shown = client.get(f"/recipes/{recipe.id}").json()
    assert shown["equipment"]["name"] == "Example Kettle 40 L"
    assert [w["name"] for w in shown["water_profiles"]] == ["Example Tap"]


def test_profiles_that_are_here_are_used_not_copied(client, db_session):
    _import(client, _recipe(name="One"))
    before = _counts(db_session)
    # The volumes are another recipe's: the same pot, and the same mash.
    other = EVERYTHING.replace("<BATCH_SIZE>20<", "<BATCH_SIZE>38<").replace(">13.5<", ">25<")
    other = other.replace("<NAME>Example Two Steps<", "<NAME>Default<")

    said = _import(client, _recipe(other, "Two"), _recipe(other, "Three"))["errors"]

    assert _counts(db_session) == before
    one, two = _saved(db_session, "One"), _saved(db_session, "Two")
    assert one.equipment_id == two.equipment_id
    assert one.source_water_profile_id == two.source_water_profile_id
    assert any('"Example Two Steps" is in your mash profiles' in line for line in said)


def test_another_figure_is_another_profile(client, db_session):
    _import(client, _recipe(name="One"))
    before = _counts(db_session)
    other = EVERYTHING.replace(">52,5<", ">60<").replace(">1.5<", ">3<").replace(">66.5<", ">64<")

    _import(client, _recipe(other, "Two"))

    assert _counts(db_session) == [count + 1 for count in before]
    assert _saved(db_session, "Two").equipment.name == "Example Kettle 40 L (2)"
    assert _saved(db_session, "One").equipment.trub_chiller_loss == 1.5


def test_the_installed_style_is_chosen_by_its_name(client, db_session):
    source = models.StyleGuidelineSource(name="BJCP 2021")
    style = models.BeerStyle(name="Example Bitter", guideline_source=source)
    db_session.add(style)
    db_session.commit()

    _import(client, _recipe(), _recipe(STYLE.replace("Example Bitter", "Unheard Of"), "Other"))

    assert _saved(db_session).style_id == style.id
    other = _saved(db_session, "Other")
    assert other.style_id is None and other.style_profile.name == "Unheard Of"


def test_a_recipe_written_and_read_again_is_the_same(client, db_session):
    flags = _recipe().replace(
        "<AMOUNT>4</AMOUNT>",
        "<AMOUNT>4</AMOUNT><NOT_FERMENTABLE>TRUE</NOT_FERMENTABLE>"
        "<EXCLUDE_FROM_TOTAL>TRUE</EXCLUDE_FROM_TOTAL>",
    )
    _import(client, flags)
    recipe = _saved(db_session)
    recipe.target_water_profile = models.WaterProfiles(
        name="Example Target", profile_type="target", sulfate=150
    )
    recipe.carbonation_used = "2.4 volumes CO2"
    brewed = models.Recipes(name=recipe.name, is_batch=True, origin_recipe_id=recipe.id)
    db_session.add(brewed)
    db_session.flush()
    db_session.add(
        models.Batches(
            batch_name="First", batch_number=1, batch_size=20, brewer="A",
            brew_date=datetime(2026, 1, 1, tzinfo=timezone.utc), recipe_id=brewed.id,
            mash_profile_id=db_session.query(models.MashProfiles.id)
            .filter_by(name="Example Two Steps").scalar(),
        )
    )
    db_session.commit()
    before = _counts(db_session)

    first = _export(client, recipe)
    tree = ET.fromstring(first).find("RECIPE")
    assert tree.findtext("EQUIPMENT/BATCH_SIZE") == "20.0"
    assert tree.findtext("CARBONATION") == "2.4"
    assert [w.findtext("AMOUNT") for w in tree.findall("WATERS/WATER")] == ["27.5", "0"]

    _import(client, xml=first.replace("<NAME>Whole Recipe<", "<NAME>Copy<"))

    copy = _saved(db_session, "Copy")
    assert _counts(db_session) == before
    for column in (
        "equipment_id", "source_water_profile_id", "target_water_profile_id", "style_id",
        "carbonation_used",
    ):
        assert getattr(copy, column) == getattr(recipe, column), column
    assert copy.style_profile.og_max == recipe.style_profile.og_max
    malt = copy.fermentables[0]
    assert malt.not_fermentable is True and malt.exclude_from_total is True


def test_the_loss_and_the_dead_space_stay_two_figures(client, db_session):
    """LAUTER_DEADSPACE is a loss there; ours reaches the kettle (#310)."""
    _import(client, _recipe())
    pot = _saved(db_session).equipment
    assert (pot.mash_tun_loss, pot.lauter_deadspace) == (0.8, None)

    # The all-in-one of a Brewfather import: 10 L under the malt pipe, nothing lost.
    pot.mash_tun_loss, pot.lauter_deadspace = None, 10
    db_session.commit()
    noted = _export(client, _saved(db_session))
    assert "<LAUTER_DEADSPACE>" not in noted

    pot.mash_tun_loss = 2.5
    db_session.commit()
    both = _export(client, _saved(db_session))
    assert "<LAUTER_DEADSPACE>2.5<" in both and "<MASH_TUN_DEADSPACE>10.0<" in both

    # On an install that has neither pot, and then once more.
    for name, xml, kept in (("Noted", noted, (None, 10)), ("Both", both, (2.5, 10))):
        xml = xml.replace("Example Kettle 40 L", f"{name} 40 L")
        _import(client, xml=xml.replace("<NAME>Whole Recipe<", f"<NAME>{name}<"))
        read = _saved(db_session, name)
        assert (read.equipment.mash_tun_loss, read.equipment.lauter_deadspace) == kept
        before = _counts(db_session)
        _import(client, xml=_export(client, read).replace(f"<NAME>{name}<", f"<NAME>{name} again<"))
        assert _counts(db_session) == before
        assert _saved(db_session, f"{name} again").equipment_id == read.equipment_id


def test_what_there_is_no_place_for_is_named(client, db_session):
    more = (
        "<DATE>3 Dec 04</DATE><PRIMING_SUGAR_NAME>Corn Sugar</PRIMING_SUGAR_NAME>"
        "<CARBONATION>2,4</CARBONATION><CARBONATION_TEMP>20</CARBONATION_TEMP>"
        f"<WATERS>{WATER}{WATER.replace('Example Tap', 'Spring').replace('>30<', '>50<')}</WATERS>"
    )
    said = _import(client, _recipe(more))["errors"]
    assert said == [
        'Whole Recipe: the water "Example Tap" is left out, because a recipe has one water to brew with.',
        "Whole Recipe: the brewing date (3 Dec 04) is left out, because a recipe has no place for it.",
        "Whole Recipe: the priming sugar (Corn Sugar) is left out, because a recipe has no place for it.",
        "Whole Recipe: the carbonation temperature (20) is left out, because a recipe has no place for it.",
    ]
    recipe = _saved(db_session)
    assert recipe.source_water_profile.name == "Spring"
    assert recipe.carbonation_used == "2.4 volumes CO2"


@pytest.mark.parametrize(
    "inside, named",
    [
        (EQUIPMENT.replace(">9<", ">-9<", 1), "tun weight"),
        (WATERS.replace(">120<", ">1e9<"), "bicarbonate"),
        (WATERS.replace(">7.4<", ">74<"), 'the pH "74.0"'),
        (MASH.replace(">66.5<", ">-300<"), "step temperature"),
        (EQUIPMENT.replace(">0.8<", ">-8<"), "lauter deadspace"),
        (EQUIPMENT.replace(">1.5<", ">a lot, 3 or 4<"), "loss to trub and chiller"),
    ],
)
def test_a_figure_that_cannot_be_right_is_left_empty(client, db_session, inside, named):
    answer = _import(client, _recipe(inside))
    assert answer["imported_count"] == 1
    assert any("could not read" in line and named in line for line in answer["errors"]), answer
    for path in ("/equipment", "/water-profiles", "/mash", "/recipes"):
        assert client.get(path).status_code == 200


def test_names_of_any_length_and_empty_profiles_are_no_trouble(client, db_session):
    before = _counts(db_session)
    empty = "<STYLE/><EQUIPMENT/><WATERS/><MASH><NAME>x</NAME><MASH_STEPS/></MASH>"
    assert _import(client, _recipe(empty))["errors"] == []
    assert _counts(db_session) == before

    long = EVERYTHING.replace("Example", "Long " * 200)
    assert _import(client, _recipe(long, "Long"))["imported_count"] == 1
    assert len(_saved(db_session, "Long").equipment.name) <= 240


def test_a_copied_shared_recipe_is_written_with_its_mash_and_water(client, db_session):
    recipe = models.Recipes(
        name="Copied", version=1, batch_size=20,
        shared_source={
            "mash": {"steps": [{"name": "Rest", "type": "Infusion", "temperature_c": 67, "time_min": 45}]},
            "water": {"sulfate_ppm": 90},
        },
    )
    db_session.add(recipe)
    db_session.commit()
    tree = ET.fromstring(_export(client, recipe)).find("RECIPE")
    assert tree.findtext("MASH/MASH_STEPS/MASH_STEP/STEP_TEMP") == "67"
    assert tree.findtext("WATERS/WATER/SULFATE") == "90"
    assert tree.findtext("WATERS/WATER/PROFILE_TYPE") == "target"


def test_our_own_words_leave_as_the_formats_and_come_back(client, db_session):
    additives = [
        ("Gypsum", "Water Treatment", "Mash", "Water Agent", "Mash"),
        ("Yeast nutrient", "Nutrient", "Whirlpool", "Other", "Boil"),
        ("Ascorbic acid", "Stabiliser", "Stabilise", "Other", "Secondary"),
        ("Glucoamylase", "Enzyme", "Must", "Other", "Primary"),
        ("Orange peel", "Spice", "Whirlpool", "Spice", "Boil"),
        ("Gelatine", "fining", "Primary", "Fining", "Primary"),
    ]
    recipe = models.Recipes(name="Spiced", batch_size=20)
    recipe.miscs = [
        models.RecipeMisc(name=name, type=kind, use=use, amount=5, amount_is_weight=True)
        for name, kind, use, _, _ in additives
    ]
    db_session.add(recipe)
    db_session.commit()

    written = _export(client, recipe)
    tree = ET.fromstring(written).find("RECIPE")
    assert {
        (m.findtext("NAME"), m.findtext("TYPE"), m.findtext("USE"))
        for m in tree.findall("MISCS/MISC")
    } == {(name, kind, use) for name, _, _, kind, use in additives}

    _import(client, xml=written.replace("<NAME>Spiced<", "<NAME>Copy<"))
    copy = _saved(db_session, "Copy")
    assert {(m.name, m.type.lower(), m.use) for m in copy.miscs} == {
        (name, kind.lower(), use) for name, kind, use, _, _ in additives
    }


def test_the_efficiency_of_the_gear_goes_along(client, db_session):
    """5 kg x 37 x 8.3454 x 0.65 / 20 = 50.2 points, and at the usual 75 % it became 57.9 on the next change."""
    pot = models.EquipmentProfiles(name="Example Kettle", brewhouse_efficiency=65)
    db_session.add(pot)
    db_session.commit()
    malt = {"name": "Pale", "type": "Grain", "amount": 5, "potential": 1.037}
    recipe = client.post("/recipes", json={
        "name": "Of the gear", "batch_size": 20, "equipment_id": pot.id, "fermentables": [malt],
    }).json()
    xml = client.get(f"/recipes/{recipe['id']}/export/beerxml").text
    again = _import(client, xml=xml.replace("Of the gear", "Elsewhere"))["recipe_ids"][0]
    client.patch(f"/recipes/{again}", json={"batch_size": 40})
    client.patch(f"/recipes/{again}", json={"batch_size": 20})
    assert client.get(f"/recipes/{again}").json()["est_og"] == pytest.approx(1.0502, abs=0.0001)
