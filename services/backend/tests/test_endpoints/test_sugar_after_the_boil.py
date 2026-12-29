"""Sugar that goes in after the boil is not in the OG, but its alcohol is in the beer (#453).

One recipe through every place that works out an ABV. By hand, in 20 L at 74 %:

    4.5 kg malt    4.5 x 37 x 8.3454 x 0.74 / 20 = 51.4 points, the OG
    0.5 kg honey   0.5 x 35 x 8.3454 / 20        =  7.3 points on top of it
    FG at 75 %     58.7 x 0.25                   = 14.7 points
    ABV            58.7 x 0.75 x 0.13125         =  5.78 %, and 4.82 % without the honey
"""

import io

import pytest

import Database.Models as models
from tests.test_endpoints.test_batch_packaging import FORCED
from tests.test_endpoints.test_shared_recipes import site  # noqa: F401
from tests.test_endpoints.test_shared_recipes import copy, share

COUNTS = "The ABV counts what went in after the boil: Honey. The OG is from before it."
LEAVES_OUT = "The ABV leaves out what went in after the boil: Honey."

FILE = """<?xml version="1.0"?>
<RECIPES><RECIPE>
  <NAME>Honey Ale {late}</NAME><VERSION>1</VERSION><TYPE>All Grain</TYPE><BREWER>B</BREWER>
  <BATCH_SIZE>20</BATCH_SIZE><BOIL_SIZE>25</BOIL_SIZE><BOIL_TIME>60</BOIL_TIME>
  <EFFICIENCY>74</EFFICIENCY>{figures}
  <FERMENTABLES>
    <FERMENTABLE><NAME>Pale malt</NAME><VERSION>1</VERSION><TYPE>Grain</TYPE><AMOUNT>4.5</AMOUNT>
      <YIELD>80.43</YIELD><COLOR>3</COLOR></FERMENTABLE>
    <FERMENTABLE><NAME>Honey</NAME><VERSION>1</VERSION><TYPE>Sugar</TYPE><AMOUNT>0.5</AMOUNT>
      <YIELD>76.09</YIELD><COLOR>1</COLOR><ADD_AFTER_BOIL>{late}</ADD_AFTER_BOIL></FERMENTABLE>
  </FERMENTABLES>
  <YEASTS><YEAST><NAME>Ale yeast</NAME><VERSION>1</VERSION><TYPE>Ale</TYPE><FORM>Dry</FORM><AMOUNT>0.011</AMOUNT>
    <AMOUNT_IS_WEIGHT>TRUE</AMOUNT_IS_WEIGHT><ATTENUATION>75</ATTENUATION></YEAST></YEASTS>
  <HOPS/><MISCS/>
</RECIPE></RECIPES>"""


def brew_file(client, late="TRUE", figures=""):
    before = {row["id"] for row in client.get("/recipes").json()}
    text = FILE.format(late=late, figures=figures)
    answer = client.post(
        "/recipes/import/beerxml", files={"file": ("a.xml", io.BytesIO(text.encode()), "application/xml")}
    )
    assert answer.status_code in (200, 201), answer.text
    return next(row for row in client.get("/recipes").json() if row["id"] not in before)


def estimated(client, late="TRUE"):
    """The recipe with the app's own figures, which any change of it brings."""
    recipe = brew_file(client, late=late)
    answer = client.patch(f"/recipes/{recipe['id']}", json={"efficiency": 70})
    assert answer.status_code == 200, answer.text
    return client.patch(f"/recipes/{recipe['id']}", json={"efficiency": 74}).json()


def make_batch(client, recipe, og=None):
    answer = client.post("/batches", json={
        "recipe_id": recipe["id"], "batch_name": "B", "batch_number": 1, "batch_size": 20,
        "brewer": "Me", "brew_date": "2026-10-01T10:00:00", "status": "fermenting",
    })
    assert answer.status_code == 201, answer.text
    return client.put(f"/batches/{answer.json()['id']}", json={"measured_og": og}).json()


def figure(batch, key):
    return next(row for row in batch["as_brewed"]["figures"] if row["key"] == key)


def test_the_recipe_counts_it_as_if_it_had_been_boiled(client):
    late, boiled = estimated(client), estimated(client, late="FALSE")

    assert late["est_og"] == pytest.approx(1.0514, abs=0.0001)
    assert late["est_fg"] == pytest.approx(1.0147, abs=0.0001)
    assert late["est_abv"] == pytest.approx(5.78, abs=0.01)
    assert late["abv_note"] == COUNTS

    assert boiled["est_og"] == pytest.approx(1.0587, abs=0.0001)
    assert (boiled["est_fg"], boiled["est_abv"]) == pytest.approx((late["est_fg"], late["est_abv"]), abs=0.01)
    assert boiled["abv_note"] is None


def test_a_file_with_gravities_and_no_abv_gets_it_too(client):
    recipe = brew_file(client, figures="<OG>1.051</OG><FG>1.012</FG>")
    assert recipe["est_abv"] == pytest.approx((51 + 7.3 - 12) * 0.13125, abs=0.01)
    assert recipe["abv_note"] == COUNTS


def test_a_figure_of_before_says_that_it_leaves_it_out(client, db_session):
    recipe = brew_file(client, figures="<OG>1.051</OG><FG>1.012</FG>")
    db_session.get(models.Recipes, recipe["id"]).est_abv = 5.12
    db_session.commit()
    assert client.get(f"/recipes/{recipe['id']}").json()["abv_note"] == LEAVES_OUT


def test_an_abv_somebody_typed_is_not_explained(client):
    recipe = brew_file(client, figures="<OG>1.051</OG><FG>1.012</FG><ABV>5.9</ABV>")
    assert (recipe["abv"], recipe["abv_note"]) == (5.9, None)


def test_the_scaled_and_the_shared_recipe_agree(client, site, db_session):  # noqa: F811
    recipe = brew_file(client, figures="<OG>1.051</OG><FG>1.012</FG>")
    scaled = client.post(f"/recipes/{recipe['id']}/scale", json={"target_batch_size": 40}).json()
    assert scaled["metrics"]["abv"] == pytest.approx(recipe["est_abv"], abs=0.01)

    preview = share(client, recipe["id"], author="T", description="D")
    assert preview["document"], preview
    assert preview["document"]["calculated"]["abv_percent"] == pytest.approx(recipe["est_abv"], abs=0.01)
    copied = db_session.get(models.Recipes, copy(client, site.publish(preview["text"]))["id"])
    assert copied.est_abv == pytest.approx(recipe["est_abv"], abs=0.01)
    assert copied.abv_note == COUNTS


def test_the_batch_does_not_lose_it(client, db_session):
    """Measured 1.055 before the honey, 1.012 at the end: (55 + 7.3 - 12) x 0.13125 = 6.60 %."""
    batch = make_batch(client, estimated(client), og=1.055)
    expected = figure(batch, "abv")
    assert expected["planned"] == pytest.approx(5.8)
    assert (expected["status"], expected["note"]) == ("expected", COUNTS)

    for gravity, hour in ((1.055, "08"), (1.012, "20")):
        answer = client.post(f"/batches/{batch['id']}/fermentation/readings", json={
            "timestamp": f"2026-10-02T{hour}:00:00Z", "gravity": gravity,
        })
        assert answer.status_code == 201, answer.text
    chart = client.get(f"/batches/{batch['id']}/fermentation/chart-data").json()
    assert chart["abv"] == [0.0, pytest.approx(6.60, abs=0.01)]

    record = {**FORCED, "measured_og": 1.055, "measured_fg": 1.012}
    packaged = client.post(f"/batches/{batch['id']}/package", json=record).json()["batch"]
    assert packaged["measured_abv"] == pytest.approx(6.60, abs=0.01)
    assert packaged["measured_abv_worked_out"] is True
    assert figure(packaged, "abv")["value"] == 6.6
    assert figure(packaged, "abv")["note"] == COUNTS

    # In 25 L the honey is 5.8 points, and without it there is nothing to add.
    more = client.put(f"/batches/{batch['id']}", json={"fermenter_volume_l": 25}).json()
    assert more["measured_abv"] == pytest.approx((55 + 5.84 - 12) * 0.13125, abs=0.01)
    honey = db_session.query(models.InventoryFermentable).filter_by(batch_id=batch["id"], name="Honey").one()
    assert client.delete(f"/inventory/fermentables/{honey.id}").status_code in (200, 204)
    without = client.get(f"/batches/{batch['id']}").json()
    assert without["measured_abv"] == pytest.approx(43 * 0.13125)
    assert figure(without, "abv")["note"] is None


def test_a_batch_packaged_before_says_so_until_it_is_saved_again(client, db_session):
    batch = make_batch(client, brew_file(client))
    record = {**FORCED, "measured_og": 1.055, "measured_fg": 1.012}
    client.post(f"/batches/{batch['id']}/package", json=record)
    stored = db_session.get(models.Batches, batch["id"])
    stored.measured_abv = (1.055 - 1.012) * 131.25
    db_session.commit()

    old = client.put(f"/batches/{batch['id']}", json={"notes": "Clear"}).json()
    assert old["measured_abv"] == pytest.approx(5.64, abs=0.01)
    assert old["measured_abv_worked_out"] is True
    assert figure(old, "abv")["note"] == LEAVES_OUT
    again = client.post(f"/batches/{batch['id']}/package", json=record).json()["batch"]
    assert again["measured_abv"] == pytest.approx(6.60, abs=0.01)


def test_the_dashboard_agrees(client, db_session):
    batch = make_batch(client, estimated(client), og=1.055)
    device = models.Device(name="Tilt", device_type="ispindel", batch_id=batch["id"], is_active=True)
    db_session.add(device)
    db_session.flush()
    from Database.Models.fermentation_readings import utcnow

    db_session.add(models.FermentationReadings(
        batch_id=batch["id"], device_id=device.id, source="device", timestamp=utcnow(), gravity=1.012,
    ))
    db_session.commit()
    vessel = client.get("/dashboard/summary").json()["vessels"][0]
    assert vessel["abv_pct"] == pytest.approx(6.60, abs=0.01)


def test_fruit_whose_sugar_nobody_stated_is_named_and_not_guessed(client, db_session):
    recipe = client.post("/recipes", json={
        "name": "Fruit", "type": "All Grain", "batch_size": 20, "boil_time": 60, "efficiency": 74,
        "og": 1.051, "fg": 1.012,
        "fermentables": [
            {"name": "Pale malt", "type": "Grain", "amount": 4.5, "potential": 1.037},
            {"name": "Zzz berries", "type": "Adjunct", "amount": 2},
        ],
        "hops": [], "yeasts": [], "miscs": [],
    }).json()
    db_session.query(models.RecipeFermentable).filter_by(name="Zzz berries").update({"add_after_boil": True})
    db_session.commit()
    recipe = client.patch(f"/recipes/{recipe['id']}", json={"fg": 1.013}).json()
    recipe = client.patch(f"/recipes/{recipe['id']}", json={"fg": 1.012}).json()
    assert recipe["est_abv"] == pytest.approx(5.12, abs=0.01)
    assert recipe["abv_note"] == "The ABV leaves out what went in after the boil: Zzz berries."
