"""Worked brews: every figure of about twenty recipes and batches, worked out outside the app.

``tests/fixtures/worked_brews.json`` holds the brews. Its figures were worked
out from the published formulas, with the working beside each and the source of
each formula at the top, and not one was copied from the app. This file holds
the server to them; ``test/lib/workedBrews.spec.ts`` holds the pages to the
same file, for what the pages work out themselves.

The second half is about one figure in many places. Which page shows what, and
where it gets it:

============================  =========================================================
shown on                      comes from
============================  =========================================================
recipe page and its list      ``og``/``fg``/``abv`` typed, else ``est_*``; ``ibu`` and
                              ``est_color`` (``recipe_service.refresh_figures``)
scaling window                ``POST /recipes/{id}/scale``: ``metrics``
shared recipe page            ``shared_recipe_format.calculated_figures``
AI chat                       ``ai_chat.proposals.figures``
planning, list of batches     ``planned_figures`` of the batch, else its recipe copy
planned beside the result     ``as_brewed``, column ``planned``
water card's OG hint          ``planned_og_basis``
strength and attenuation      ``as_brewed`` (results), ``measured_abv`` (batch card),
after brew day                chart-data (fermentation), ``dashboard_summary``
============================  =========================================================
"""

import json
from datetime import date
from pathlib import Path

import pytest

import Database.Models as models
from api import ai_tools
from modules.dashboard_summary import abv_pct, attenuation_pct
from modules.shared_recipe_format import document_from_recipe
from modules.unit_conversions import plato_to_sg

BOOK = json.loads(
    (Path(__file__).resolve().parents[1] / "fixtures" / "worked_brews.json").read_text(encoding="utf-8")
)
BREWS = {brew["name"]: brew for brew in BOOK["brews"]}
EBC_PER_SRM = 1.97
#: A page prints this many decimals, so two places may differ by half of the last.
SHOWN = {"og": 3, "fg": 3, "abv": 1, "ibu": 0, "ebc": 1}


def having(part):
    return pytest.mark.parametrize("name", [name for name, brew in BREWS.items() if part in brew])


def ok(response):
    assert response.status_code in (200, 201), response.text
    return response.json()


def close(actual, figure, what):
    assert actual is not None, f"{what}: nothing given, worked out as {figure['is']}"
    assert actual == pytest.approx(figure["is"], abs=figure["within"]), f"{what}: {figure.get('how', '')}"


def ask(client, calculator, question, *not_asked):
    """The calculator's answer to a brew's numbers, without its answers and labels."""
    body = {k: v for k, v in question.items() if not isinstance(v, dict) and k not in not_asked}
    return ok(client.post(f"/calculators/{calculator}", json=body))


def make_recipe(client, brew, **changes):
    """The recipe as the pages make it: its card first, then each ingredient."""
    body = {**brew["recipe"], **changes}
    ingredients = {kind: body.pop(kind) for kind in ("fermentables", "hops", "yeasts")}
    made = ok(client.post("/recipes", json={"version": 1, **body}))
    for kind, rows in ingredients.items():
        for row in rows:
            ok(client.post(f"/recipes/{made['id']}/ingredients/{kind}", json=row))
    return ok(client.get(f"/recipes/{made['id']}"))


def make_batch(client, recipe, **fields):
    return ok(client.post("/batches", json={
        "recipe_id": recipe["id"], "batch_name": recipe["name"], "batch_number": 1,
        "batch_size": recipe["batch_size"], "brewer": "Tester", "brew_date": "2026-12-01", **fields,
    }))


def on_the_page(recipe):
    """The figures as every page reads them off a recipe (``lib/recipeVitals``)."""
    colour = recipe.get("est_color")
    return {
        "og": recipe.get("og") or recipe.get("est_og"),
        "fg": recipe.get("fg") or recipe.get("est_fg"),
        "abv": recipe.get("abv") if recipe.get("abv") is not None else recipe.get("est_abv"),
        "ibu": recipe.get("ibu"),
        "ebc": None if colour is None else colour * EBC_PER_SRM,
    }


def rows_of(batch):
    return {row["key"]: row for row in batch["as_brewed"]["figures"]}


def same_as_shown(figures, expected, where, **further_off):
    for key, value in figures.items():
        if key in expected and value is not None:
            within = further_off.get(key, 0.51 * 10 ** -SHOWN[key])
            assert value == pytest.approx(expected[key], abs=within), f"{where}: {key}"


# --- the figures against the worked ones -------------------------------------


@having("figures")
def test_the_recipe(client, name):
    brew = BREWS[name]
    recipe = make_recipe(client, brew)
    shown = {**on_the_page(recipe), "og": recipe["est_og"], "fg": recipe["est_fg"]}
    for key, figure in brew["figures"].items():
        if key == "ebc" and recipe["beverage_type"] == "cider":
            continue
        close(shown[key], figure, f"{name}, {key}")


@having("strike")
def test_the_strike_water(client, name):
    strike = BREWS[name]["strike"]
    answer = ask(client, "strike-water", strike)
    close(answer["volume_l"], strike["volume_l"], f"{name}, litres")
    close(answer["temperature_c"], strike["temperature_c"], f"{name}, temperature")


@having("mash_ph")
def test_the_mash_ph(client, name):
    mash = BREWS[name]["mash_ph"]
    answer = ok(client.post("/calculators/water-chemistry", json={
        "water_profile": {"sodium": 0, "chloride": 0, "sulfate": 0, **mash["water"]},
        "grist": mash["grist"], "color_unit": "srm", "mash_water_l": mash["mash_water_l"],
    }))
    close(answer["estimated_ph"], mash["ph"], f"{name}, mash pH")


@having("yeast")
def test_the_yeast(client, name):
    yeast = BREWS[name]["yeast"]
    answer = ask(client, "yeast-starter", yeast)
    close(answer["cells_needed_billions"], yeast["cells_billion"], f"{name}, cells")
    for key, field in (("grams", "dry_yeast_g"), ("starter_ml", "starter_size_ml")):
        if key in yeast:
            close(answer[field], yeast[key], f"{name}, {key}")


@having("priming")
def test_the_priming_sugar_and_back(client, name):
    priming = BREWS[name]["priming"]
    grams = ask(client, "priming-sugar", priming, "into")["grams"]
    close(grams, priming["grams"], f"{name}, sugar")
    # What the packaging record says of the same sugar.
    back = ok(client.post("/calculators/co2-volumes-from-priming", json={
        "volume_l": priming["volume_l"], "sugar_g": grams,
        "temp_c": priming["temp_c"], "sugar_type": priming["sugar_type"],
    }))
    assert back["co2_volumes"] == pytest.approx(priming["carbonation_level"], abs=0.005)


@having("priming")
def test_primed_bottles_are_said_to_hold_what_was_asked(client, name):
    """On the batch's packaging record and on the Conditioning page."""
    brew = BREWS[name]
    if "recipe" not in brew:
        pytest.skip("only sums, no recipe to brew")
    priming = brew["priming"]
    batch = make_batch(client, make_recipe(client, brew))
    url = f"/batches/{batch['id']}"
    for status in ("brewing", "fermenting"):
        ok(client.put(f"{url}/status", json={"status": status}))
    ok(client.post(f"{url}/package", json={
        "packaging_date": "2026-12-20", "package_type": "bottles", "packaged_volume_l": priming["volume_l"],
        "carbonation_method": "priming", "priming_sugar_type": priming["sugar_type"],
        "priming_sugar_g": priming["grams"]["is"], "priming_temp_c": priming["temp_c"],
    }))
    record = ok(client.get(url))["co2_volumes"]
    conditioning = ok(client.get(f"{url}/conditioning/carbonation"))["settles_at_volumes"]
    for volumes in (record, conditioning):
        assert volumes == pytest.approx(priming["carbonation_level"], abs=0.02)


@having("pressure")
def test_the_keg_pressure_and_back(client, name):
    for keg in BREWS[name]["pressure"]:
        answer = ask(client, "carbonation", keg)
        close(answer["psi"], keg["psi"], f"{name}, psi at {keg['temp_c']} C")
        close(answer["bar"], keg["bar"], f"{name}, bar at {keg['temp_c']} C")
        back = ok(client.post(
            "/calculators/co2-volumes-from-pressure", json={"psi": answer["psi"], "temp_c": keg["temp_c"]}
        ))
        assert back["co2_volumes"] == pytest.approx(keg["co2_volumes"], abs=0.005)


@having("sweetened")
def test_the_back_sweetening(client, name):
    question = BREWS[name]["sweetened"]
    answer = ask(client, "back-sweeten", question)
    for key in ("juice_l", "abv_now", "abv_after"):
        close(answer[key], question[key], f"{name}, {key}")


def _measured_batch(client, brew, measured):
    """A batch with what was measured: on brew day, then at packaging if the FG was."""
    batch = make_batch(client, make_recipe(client, brew))
    url = f"/batches/{batch['id']}"
    ok(client.put(f"{url}/status", json={"status": "brewing"}))
    at_packaging = {key: measured[key] for key in ("measured_fg", "packaged_volume_l") if key in measured}
    ok(client.put(url, json={key: value for key, value in measured.items() if key not in at_packaging}))
    if at_packaging:
        ok(client.put(f"{url}/status", json={"status": "fermenting"}))
        ok(client.post(f"{url}/package", json={
            "packaging_date": "2026-12-20", "package_type": "keg", "packaged_volume_l": 18,
            "carbonation_method": "none", "measured_og": measured["measured_og"], **at_packaging,
        }))
    return ok(client.get(url))


@having("brewed")
def test_the_beer_as_brewed(client, name):
    brewed = BREWS[name]["brewed"]
    rows = rows_of(_measured_batch(client, BREWS[name], brewed["measured"]))
    for key, row in (("fg", "fg"), ("abv", "abv"), ("attenuation", "attenuation"), ("ibu", "ibu"), ("ebc", "colour")):
        if key in brewed:
            close(rows[row]["value"], brewed[key], f"{name}, {key}")
    assert rows["fg"]["status"] == ("measured" if "measured_fg" in brewed["measured"] else "expected")


@having("volumes")
def test_from_kettle_to_package(client, name):
    volumes = BREWS[name]["volumes"]
    losses = _measured_batch(client, BREWS[name], volumes["measured"])["brew_losses"]
    steps = {step["key"]: step for step in losses["steps"]}
    for key in ("mash", "boil", "kettle", "ferment"):
        close(steps[key]["loss_l"], volumes[key], f"{name}, {key}")
    close(steps["boil"]["rate_pct_per_h"], volumes["boil_pct_per_h"], f"{name}, evaporation")
    close(steps["mash"]["rate_l_per_kg"], volumes["absorption_l_per_kg"], f"{name}, absorption")
    for key in ("mash_efficiency", "brewhouse_efficiency"):
        close(losses[key]["pct"], volumes[key], f"{name}, {key}")


# --- one figure, the same wherever it is shown -------------------------------


@having("figures")
def test_a_recipe_has_the_same_figures_on_every_page(client, db_session, name):
    recipe = make_recipe(client, BREWS[name])
    page = on_the_page(recipe)

    listed = next(row for row in ok(client.get("/recipes")) if row["id"] == recipe["id"])
    assert on_the_page(listed) == page

    window = ok(client.post(f"/recipes/{recipe['id']}/scale", json={"target_batch_size": recipe["batch_size"]}))
    metrics = window["metrics"]
    same_as_shown({"abv": metrics["abv"], "ibu": metrics["ibu"]}, page, "scaling window")
    if recipe["beverage_type"] == "beer":
        same_as_shown({"ebc": metrics["srm"] * EBC_PER_SRM}, page, "scaling window")

    row = db_session.get(models.Recipes, recipe["id"])
    chat = ai_tools.recipe_brief(row, None)
    same_as_shown({**{k: chat.get(k) for k in ("og", "fg", "abv", "ibu")}, "ebc": chat.get("colour_ebc")}, page, "chat")

    public = document_from_recipe(
        row, author="Tester", description="Worked out.", brewed=False, today=date(2026, 12, 27)
    ).calculated.model_dump()
    # The file keeps a malt's colour to a tenth of an EBC, so the beer's can differ by a tenth.
    same_as_shown({
        "og": public["og"] if recipe["og"] is None else None, "fg": public["fg"] if recipe["fg"] is None else None,
        "abv": public["abv_percent"], "ibu": public["ibu"], "ebc": public["colour_ebc"],
    }, page, "shared page", ebc=0.15)

    batch = make_batch(client, recipe)
    assert batch["planned_figures"] is None
    planned = {key: row["planned"] for key, row in rows_of(batch).items()}
    for key in ("og", "fg", "abv", "ibu"):
        if page[key] is not None:
            assert planned[key] is not None, f"planned {key} is missing beside the result"
    same_as_shown({key: planned.get(key) for key in ("og", "fg", "abv", "ibu")}, page, "as brewed, planned")
    assert batch["planned_og_basis"]["og"] == page["og"]


@having("scaled_to")
def test_a_scaled_recipe_is_the_same_beer(client, name):
    brew = BREWS[name]
    recipe = make_recipe(client, brew)
    smaller = ok(client.post(
        f"/recipes/{recipe['id']}/scale/apply", json={"target_batch_size": brew["scaled_to"]}
    ))
    assert smaller["batch_size"] == brew["scaled_to"]
    for key, figure in brew["figures"].items():
        close(on_the_page(smaller)[key], figure, f"{name}, {key} after scaling")


@having("planned_from_kg")
def test_a_batch_planned_with_other_malt_has_its_own_figures_everywhere(client, db_session, name):
    brew = BREWS[name]
    malt = brew["recipe"]["fermentables"][0]
    recipe = make_recipe(client, brew, fermentables=[{**malt, "amount": brew["planned_from_kg"]}])
    batch = make_batch(client, recipe)
    row = batch["inventory_fermentables"][0]
    planned = ok(client.patch(
        f"/batches/{batch['id']}/ingredients/fermentables/{row['id']}", json={"amount": malt["amount"]}
    ))
    page = on_the_page(planned["planned_figures"])
    for key, figure in brew["figures"].items():
        close(page[key], figure, f"{name}, {key} while planning")
    same_as_shown(
        {k: r["planned"] for k, r in rows_of(planned).items() if k in SHOWN}, page, "as brewed, planned"
    )
    db_session.expire_all()
    chat = ai_tools.batch_detail(
        db_session, db_session.get(models.Batches, batch["id"]), ai_tools.Context(None, 0)
    )["planned_figures"]
    same_as_shown({**{k: chat[k] for k in ("og", "fg", "abv", "ibu")}, "ebc": chat["colour_ebc"]}, page, "chat")


@having("brewed")
def test_strength_and_attenuation_are_the_same_on_every_page(client, name):
    """Results, the fermentation chart, the dashboard and the packaging record."""
    brew = BREWS[name]
    batch = _measured_batch(client, brew, {"measured_og": brew["brewed"]["measured"]["measured_og"]})
    og, fg = batch["measured_og"], brew["brewed"]["fg"]["is"]
    ok(client.put(f"/batches/{batch['id']}/status", json={"status": "fermenting"}))
    ok(client.post(f"/batches/{batch['id']}/fermentation/readings", json={
        "timestamp": "2026-12-14T10:00:00Z", "gravity": fg, "temperature": 20,
    }))
    chart = ok(client.get(f"/batches/{batch['id']}/fermentation/chart-data"))
    packaged = ok(client.post(f"/batches/{batch['id']}/package", json={
        "packaging_date": "2026-12-20", "package_type": "keg", "packaged_volume_l": 18,
        "carbonation_method": "none", "measured_og": og, "measured_fg": fg,
    }))
    batch = packaged.get("batch", packaged)
    rows = rows_of(batch)
    expected = brew["brewed"]
    for where, abv in (
        ("chart", chart["abv"][-1]), ("dashboard", abv_pct(og, fg)),
        ("results", rows["abv"]["value"]), ("batch card", batch["measured_abv"]),
    ):
        close(abv, expected["abv"], f"{name}, ABV, {where}")
    for where, attenuation in (
        ("chart", chart["attenuation"][-1]), ("dashboard", attenuation_pct(og, fg)),
        ("results", rows["attenuation"]["value"]),
    ):
        close(attenuation, expected["attenuation"], f"{name}, attenuation, {where}")
    assert rows["fg"]["value"] == pytest.approx(fg)
    # Measured by the brewer, not worked back from the strength.
    assert (rows["fg"]["status"], rows["fg"]["note"]) == ("measured", None)


@having("at_efficiency")
def test_how_much_of_the_gravity_is_sugar(client, name):
    """What planning needs to say the OG at the pot's own efficiency."""
    brew = BREWS[name]
    basis = make_batch(client, make_recipe(client, brew))["planned_og_basis"]
    close(basis["kettle_sugar_share"], brew["at_efficiency"]["sugar_share"], name)
    assert basis["efficiency_pct"] == brew["recipe"]["efficiency"]


@having("juice_brix")
def test_a_juice_in_brix(name):
    juice = BREWS[name]["juice_brix"]
    close(plato_to_sg(juice["brix"]), juice["gravity"], name)
