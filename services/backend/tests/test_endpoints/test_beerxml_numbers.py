"""BeerXML figures with decimals, units and commas (#224)."""

import io
import xml.etree.ElementTree as ET

import pytest

import Database.Models as models
from modules.beerxml_exporter import _export_hop
from modules.beerxml_parser import _parse_hop, _read_number
from modules.brewing_calculations import hop_use_kind


def _recipe(recipe="", hops="", name="Numbers"):
    return f"""<?xml version="1.0" encoding="utf-8"?>
<RECIPES><RECIPE><NAME>{name}</NAME><VERSION>1</VERSION><TYPE>All Grain</TYPE>
 {recipe}<HOPS>{hops}</HOPS>
</RECIPE></RECIPES>"""


def _import(client, xml):
    resp = client.post(
        "/recipes/import/beerxml",
        files={"file": ("r.xml", io.BytesIO(xml.encode()), "application/xml")},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    [recipe_id] = body["recipe_ids"]
    return client.get(f"/recipes/{recipe_id}").json(), body["errors"]


def test_figures_with_decimals_and_units_are_imported(client):
    recipe, errors = _import(client, _recipe("""
        <BATCH_SIZE>20.0000000</BATCH_SIZE><BOIL_TIME>60.0000000</BOIL_TIME>
        <PRIMARY_AGE>14.0000000</PRIMARY_AGE><AGE>30.0000000 days</AGE>
        <OG>1.056 SG</OG><FG>1.012 SG</FG><IBU>35.2 IBUs</IBU>
        <EST_COLOR>7.4 SRM</EST_COLOR><EST_ABV>5.6 %</EST_ABV><ABV>5,6 %</ABV>
    """))
    assert errors == []
    assert {key: recipe[key] for key in (
        "batch_size", "boil_time", "primary_age", "age", "og", "fg", "ibu",
        "est_color", "est_abv", "abv",
    )} == {
        "batch_size": 20, "boil_time": 60, "primary_age": 14, "age": 30, "og": 1.056,
        "fg": 1.012, "ibu": 35.2, "est_color": 7.4, "est_abv": 5.6, "abv": 5.6,
    }


def test_the_import_says_what_it_could_not_read(client):
    recipe, errors = _import(client, _recipe(
        "<BOIL_TIME>60-90</BOIL_TIME><FG>n/a</FG><BATCH_SIZE>20,000</BATCH_SIZE><IBU></IBU>",
        "<HOP><NAME>Cascade</NAME><VERSION>1</VERSION><AMOUNT>1 oz</AMOUNT><ALPHA>5.5</ALPHA></HOP>",
    ))
    assert (recipe["boil_time"], recipe["fg"], recipe["batch_size"]) == (None, None, None)
    assert [(hop["amount"], hop["alpha"]) for hop in recipe["hops"]] == [(None, 5.5)]
    assert sorted(errors) == [
        'Numbers, Cascade: could not read the amount "1 oz", so it is left empty.',
        'Numbers: could not read the batch size "20,000", so it is left empty.',
        'Numbers: could not read the boil time "60-90", so it is left empty.',
    ]


def test_figures_the_file_does_not_have_stay_empty(client):
    recipe, errors = _import(client, _recipe())
    assert errors == []
    assert [recipe[key] for key in ("og", "fg", "abv", "ibu", "est_color", "boil_time")] == [None] * 6


def test_the_stock_of_another_program_does_not_stop_the_import(client):
    """ "0.0 oz" in INVENTORY went into a number column and the recipe was refused."""
    recipe, errors = _import(client, _recipe(hops="""
        <HOP><NAME>A</NAME><VERSION>1</VERSION><INVENTORY>0.0 oz</INVENTORY></HOP>
        <HOP><NAME>B</NAME><VERSION>1</VERSION><INVENTORY>4.5</INVENTORY></HOP>
    """))
    assert errors == []
    assert [hop["inventory"] for hop in recipe["hops"]] == [None, 4.5]


@pytest.mark.parametrize(
    "tag, text, number",
    [
        ("IBU", "35.2", 35.2),
        ("PRIMARY_TEMP", "-1.5E+00", -1.5),
        ("IBU", "35,2", 35.2),
        ("BATCH_SIZE", "0,500", 0.5),
        ("BATCH_SIZE", "19,3750", 19.375),
        ("BATCH_SIZE", "1.234,5", 1234.5),
        ("BATCH_SIZE", "1,234.5", 1234.5),
        ("BATCH_SIZE", "1,234,567", 1234567),
        ("BATCH_SIZE", "20.000", 20),
        ("BATCH_SIZE", "20 L", 20),
        # 20 or 20 thousand; nobody can say.
        ("BATCH_SIZE", "20,000", None),
        ("BATCH_SIZE", "1,23,4", None),
        ("BATCH_SIZE", "1 234", None),
        ("BATCH_SIZE", "5 gal", None),
        ("OG", "1,056", 1.056),
        ("OG", "1.056SG", 1.056),
        ("OG", "10.0 °P", 1.04),
        ("OG", "5.6 %", None),
        ("OG", "1.050 - 1.060", None),
        ("ABV", "5.6 % vol", 5.6),
        ("EST_COLOR", "19.7 EBC", 10),
        ("COLOR", "19.7 EBC", None),
        ("BOIL_TIME", "1.5 hours", 90),
        ("PRIMARY_AGE", "2 weeks", 14),
        ("PRIMARY_TEMP", "68 °F", 20),
        ("AMOUNT", "0.05 kg", 0.05),
        ("AMOUNT", "50 g", 0.05),
        ("IBU", "nan", None),
        ("IBU", "1e999", None),
        ("IBU", "~35", None),
    ],
)
def test_reading_one_number(tag, text, number):
    element = ET.fromstring(f"<HOP><{tag}>{text}</{tag}></HOP>")
    assert _read_number(element, tag) == (None if number is None else pytest.approx(number))


def test_a_misc_says_elsewhere_whether_it_is_weighed():
    element = ET.fromstring("<MISC><AMOUNT>5 g</AMOUNT></MISC>")
    assert _read_number(element, "AMOUNT") is None


@pytest.mark.parametrize("use, word", [
    ("Whirlpool", "Aroma"), ("Hopstand", "Aroma"), ("Flameout", "Aroma"), ("Aroma", "Aroma"),
    ("Boil", "Boil"), ("First Wort", "First Wort"), ("Dry Hop", "Dry Hop"), ("Mash", "Mash"),
])
def test_a_hop_s_use_is_one_of_the_format_s_own_words(use, word):
    """It wrote "Whirlpool", which other programs do not know."""
    parent = ET.Element("HOPS")
    _export_hop(parent, models.RecipeHop(name="Citra", amount=30, time=20, use=use))
    assert parent.findtext("HOP/USE") == word
    back = _parse_hop(parent.find("HOP"))
    assert hop_use_kind(back.use) == hop_use_kind(use)
    assert back.use == ("Whirlpool" if word == "Aroma" else word)


def test_a_figure_that_cannot_be(client):
    """A weight below nothing or an OG of 46 went into the recipe as it was."""
    recipe, errors = _import(client, _recipe(
        "<OG>46</OG><EST_OG>1.052</EST_OG><FG>0.000</FG><EFFICIENCY>720</EFFICIENCY>"
        "<PRIMARY_AGE>1e30</PRIMARY_AGE><PRIMARY_TEMP>-2</PRIMARY_TEMP>",
        "<HOP><NAME>Below</NAME><VERSION>1</VERSION><AMOUNT>-0.03</AMOUNT><ALPHA>1200</ALPHA></HOP>"
        "<HOP><NAME>Above</NAME><VERSION>1</VERSION><AMOUNT>1e300</AMOUNT><TIME>1e30</TIME></HOP>",
    ))
    assert [recipe[key] for key in ("og", "est_og", "fg", "efficiency", "primary_age", "primary_temp")] == [
        None, 1.052, None, None, None, -2
    ]
    assert [(hop["amount"], hop["alpha"], hop["time"]) for hop in recipe["hops"]] == [(None,) * 3] * 2
    # "0.000" is a gravity nobody measured, so nothing is missing.
    assert sorted(line.split("could not read the ")[1] for line in errors) == [
        'OG "46", so it is left empty.',
        'alpha acid "1200", so it is left empty.',
        'amount "-0.03", so it is left empty.',
        'amount "1e300", so it is left empty.',
        'days of the first stage "1e30", so it is left empty.',
        'efficiency "720", so it is left empty.',
        'time "1e30", so it is left empty.',
    ]


def test_recipes_without_a_name_are_all_imported(client):
    """The first came in as "", and the second was refused: that name was taken."""
    nameless = "<RECIPE><NAME></NAME><VERSION>1</VERSION></RECIPE><RECIPE><VERSION>1</VERSION></RECIPE>"
    body = client.post(
        "/recipes/import/beerxml",
        files={"file": ("r.xml", io.BytesIO(f"<RECIPES>{nameless}</RECIPES>".encode()), "application/xml")},
    ).json()
    assert body["imported_count"] == 2
    assert [client.get(f"/recipes/{i}").json()["name"] for i in body["recipe_ids"]] == [
        "Unnamed recipe", "Unnamed recipe (2)"
    ]


def _yeasts(client, *yeasts):
    rows = "".join(
        f"<YEAST><NAME>Y{i}</NAME><VERSION>1</VERSION>{fields}</YEAST>" for i, fields in enumerate(yeasts)
    )
    recipe, errors = _import(client, _recipe(f"<YEASTS>{rows}</YEASTS>"))
    return recipe, {y["name"]: (y["amount"], y["amount_is_weight"]) for y in recipe["yeasts"]}, errors


def test_yeast_in_litres_is_no_number_of_packs(client):
    """125 ml of liquid yeast became 0.125 packs, shown as 0.13 g."""
    _, yeasts, errors = _yeasts(
        client,
        "<FORM>Liquid</FORM><AMOUNT>0.125</AMOUNT>",
        "<FORM>Liquid</FORM><AMOUNT>0.125</AMOUNT><DISPLAY_AMOUNT>1.0 pkg</DISPLAY_AMOUNT>",
        "<FORM>Liquid</FORM><AMOUNT>2</AMOUNT>",
        "<FORM>Dry</FORM><AMOUNT>0.0115</AMOUNT>",
        "<FORM>Dry</FORM><AMOUNT>0.0115</AMOUNT><AMOUNT_IS_WEIGHT>TRUE</AMOUNT_IS_WEIGHT>",
        "<FORM>Dry</FORM>",
    )
    assert yeasts == {
        "Y0": (None, None), "Y1": (1, False), "Y2": (2, False),
        "Y3": (11.5, True), "Y4": (11.5, True), "Y5": (None, None),
    }
    assert errors == [
        "Numbers, Y0: the amount is 125 ml. HoppyBrew counts yeast in packs or grams, "
        "so it is left empty. Fill in how many packs it is."
    ]


@pytest.mark.parametrize("amount, weighed", [(2, False), (0.5, False), (11.5, True)])
def test_a_yeast_comes_back_from_an_export_as_it_was(client, db_session, amount, weighed):
    made = client.post("/recipes", json={
        "name": "There and back", "batch_size": 20, "fermentables": [], "hops": [], "miscs": [],
        "yeasts": [{"name": "Y", "form": "Liquid", "amount": amount, "amount_is_weight": weighed}],
    })
    assert made.status_code in (200, 201), made.text
    xml = client.get(f"/recipes/{made.json()['id']}/export/beerxml").text
    recipe, errors = _import(client, xml.replace("There and back", "Again"))
    assert [(y["amount"], y["amount_is_weight"]) for y in recipe["yeasts"]] == [(amount, weighed)]
    assert errors == []


_TWO_SETS = (
    "<OG>1.046</OG><FG>1.010</FG><ABV>4.7 %</ABV><DISPLAY_OG>1.046 SG</DISPLAY_OG>"
    "<DISPLAY_FG>1.010 SG</DISPLAY_FG><EST_OG>1.056 SG</EST_OG><EST_FG>1.016 SG</EST_FG>"
)


def test_a_recipe_has_the_gravities_it_is_planned_with(client):
    """(1.056 - 1.016) x 131.25 = 5.25 %. It showed, and planned with, 1.046 (#390)."""
    recipe, errors = _import(client, _recipe(_TWO_SETS))
    assert [recipe[key] for key in ("og", "fg", "abv", "display_og", "display_fg")] == [None] * 5
    assert [recipe[key] for key in ("est_og", "est_fg", "est_abv")] == [1.056, 1.016, 5.25]
    assert errors == [
        "Numbers: the file also has gravities measured once, OG 1.046 and FG 1.010. "
        "The recipe uses the planned ones, OG 1.056 and FG 1.016."
    ]
    batch = client.post("/batches", json={
        "recipe_id": recipe["id"], "batch_name": "B", "batch_number": 1, "batch_size": 20,
        "brewer": "Me", "brew_date": "2026-12-27T10:00:00",
    }).json()
    assert client.get(f"/batches/{batch['id']}").json()["planned_og_basis"]["og"] == 1.056


@pytest.mark.parametrize("planned", [
    "",  # the file has one set
    "<EST_OG>1.056</EST_OG><EST_FG>1.016</EST_FG>",  # HoppyBrew's own: OG is the target
    "<EST_OG>1.046 SG</EST_OG><EST_FG>1.010 SG</EST_FG>",  # the same figures
    "<EST_OG>1.046 SG</EST_OG>",
    "<EST_OG>1.056</EST_OG>",
])
def test_the_file_s_only_or_own_gravities_stay(client, planned):
    recipe, errors = _import(client, _recipe(
        "<OG>1.0462</OG><FG>1.0101</FG><ABV>4.7</ABV>" + planned
    ))
    assert (recipe["og"], recipe["fg"], recipe["abv"]) == (1.0462, 1.0101, 4.7)
    assert errors == []


@pytest.mark.parametrize("figures, shown, note", [
    # (1.046 - 1.010) x 131.25 = 4.73 %, and not the 5.3 % of the planned 1.056.
    ("<OG>1.046</OG><FG>1.010</FG><EST_OG>1.056 SG</EST_OG><EST_ABV>5.3 %</EST_ABV>",
     (1.046, 1.010, None, 4.73), "a planned OG of 1.056. The recipe uses the one that was measured, 1.046."),
    ("<OG>1.046</OG><FG>1.010</FG><ABV>4.7 %</ABV><EST_FG>1.016 SG</EST_FG>",
     (1.046, 1.010, 4.7, None), "a planned FG of 1.016. The recipe uses the one that was measured, 1.010."),
    ("<OG>1.046</OG><EST_OG>1.056 SG</EST_OG><EST_FG>1.016 SG</EST_FG>",
     (1.046, None, None, 3.94), "a planned OG of 1.056. The recipe uses the one that was measured, 1.046."),
])
def test_a_measured_gravity_that_stays_is_named(client, figures, shown, note):
    """One of the four figures was missing, and nothing said which one the recipe got (#390)."""
    recipe, errors = _import(client, _recipe(figures))
    assert tuple(recipe[key] for key in ("og", "fg", "abv", "est_abv")) == shown
    assert errors == ["Numbers: the file also has " + note]


@pytest.mark.parametrize("figures, abv", [
    # (1.046 - 1.010) x 131.25 = 4.725
    ("<OG>1.046</OG><FG>1.010</FG>", 4.73),
    ("<EST_OG>1.046</EST_OG><EST_FG>1.010</EST_FG>", 4.73),
    ("<OG>1.046</OG><FG>1.010</FG><EST_ABV>4.9</EST_ABV>", 4.9),  # the file's own stays
    ("<OG>1.046</OG>", None),
    ("<OG>1.010</OG><FG>1.046</FG>", None),
])
def test_the_abv_a_file_leaves_out_is_worked_out(client, figures, abv):
    """It showed "--" beside an OG and an FG (#415)."""
    recipe, errors = _import(client, _recipe(figures))
    assert (recipe["abv"], recipe["est_abv"]) == (None, abv)
    assert errors == []


@pytest.mark.parametrize("said, kept", [
    ("<CARBONATION>2.3</CARBONATION><CARBONATION_USED>Bottle with 113 g corn sugar</CARBONATION_USED>",
     "2.3 volumes CO2; Bottle with 113 g corn sugar"),
    ("<CARBONATION>2.3</CARBONATION>", "2.3 volumes CO2"),
    ("<CARBONATION>2.4</CARBONATION><CARBONATION_USED>2.4 volumes CO2; in kegs</CARBONATION_USED>",
     "2.4 volumes CO2; in kegs"),
    ("<CARBONATION>0</CARBONATION><CARBONATION_USED>Keg</CARBONATION_USED>", "Keg"),
])
def test_the_volumes_of_carbonation_are_kept(client, said, kept):
    """A text beside them made them disappear without a word (#392)."""
    recipe, errors = _import(client, _recipe(said))
    assert (recipe["carbonation_used"], errors) == (kept, [])
