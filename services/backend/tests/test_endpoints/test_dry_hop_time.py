"""A dry hop is timed in days here and in minutes in BeerXML (#222)."""

import io
import re
from types import SimpleNamespace

import pytest

import Database.Models as models
from modules import brew_again
from modules.dry_hop_time import dry_hop_days, hop_time


def _file(time, shown=None, name="Dry hopped"):
    display = f"<DISPLAY_TIME>{shown}</DISPLAY_TIME>" if shown else ""
    return f"""<?xml version="1.0" encoding="utf-8"?>
<RECIPES><RECIPE><NAME>{name}</NAME><VERSION>1</VERSION><TYPE>All Grain</TYPE>
 <BATCH_SIZE>20</BATCH_SIZE><BOIL_SIZE>25</BOIL_SIZE><BOIL_TIME>60</BOIL_TIME>
 <HOPS>
  <HOP><NAME>Early</NAME><VERSION>1</VERSION><ALPHA>12</ALPHA><AMOUNT>0.02</AMOUNT>
   <USE>Boil</USE><TIME>60</TIME></HOP>
  <HOP><NAME>Late</NAME><VERSION>1</VERSION><ALPHA>12</ALPHA><AMOUNT>0.05</AMOUNT>
   <USE>Dry Hop</USE><TIME>{time}</TIME>{display}</HOP>
 </HOPS>
</RECIPE></RECIPES>"""


def _import(client, xml):
    resp = client.post(
        "/recipes/import/beerxml",
        files={"file": ("r.xml", io.BytesIO(xml.encode()), "application/xml")},
    )
    assert resp.status_code == 200, resp.text
    recipe_id = resp.json()["recipe_ids"][0]
    hops = client.get(f"/recipes/{recipe_id}").json()["hops"]
    return recipe_id, {hop["name"]: hop["time"] for hop in hops}


def test_a_dry_hop_goes_in_and_out_of_beerxml_with_its_days(client):
    recipe_id, times = _import(client, _file(4320.0))
    assert times == {"Early": 60, "Late": 3}

    xml = client.get(f"/recipes/{recipe_id}/export/beerxml").text
    assert [float(t) for t in re.findall(r"<TIME>([^<]+)</TIME>", xml)] == [60, 4320]
    assert "<DISPLAY_TIME>3 days</DISPLAY_TIME>" in xml

    assert _import(client, xml.replace("Dry hopped", "Again"))[1] == times


@pytest.mark.parametrize("days", [0, 0.02, 0.0417, 0.5, 1, 3.5, 14, 90])
def test_out_and_in_again_keeps_the_time(client, db_session, days):
    recipe = models.Recipes(name="Out", version=1, batch_size=20)
    recipe.hops.append(models.RecipeHop(name="Late", use="Dry Hop", amount=50, time=days))
    db_session.add(recipe)
    db_session.commit()

    xml = client.get(f"/recipes/{recipe.id}/export/beerxml").text

    again = _import(client, xml.replace("<NAME>Out<", "<NAME>In<"))[1]["Late"]
    assert again == pytest.approx(days, abs=0.0004)


@pytest.mark.parametrize(
    "time, shown, days",
    [
        (4320, "3.0 Days", 3),
        (720, None, 0.5),
        (60, None, 0.0417),
        (30, "30 min", 0.0208),
        # Files made by HoppyBrew 2.17.0 and older hold days.
        (3, None, 3),
        (21, None, 21),
        (90, "90 days", 90),
        (0.5, "12 hours", 0.5),
        # A text that has nothing to do with the number is not listened to.
        (4320, "5 days", 3),
        (4320, "at the end", 3),
    ],
)
def test_the_days_of_a_dry_hop_in_a_file(client, time, shown, days):
    assert _import(client, _file(time, shown))[1]["Late"] == pytest.approx(days)


@pytest.mark.parametrize(
    "time, shown, days",
    [
        (5, None, 5),
        (90, None, 90),  # typed here, where the box asks for days
        (365, None, 365),
        (4320, None, 3),  # imported before the times were converted
        (720, None, 0.5),
        (120, "2 hours", 0.0833),
        (None, None, None),
    ],
)
def test_the_days_of_a_stored_dry_hop(time, shown, days):
    assert dry_hop_days(time, shown) == (None if days is None else pytest.approx(days))
    hop = SimpleNamespace(use="Dry Hop", time=time, display_time=shown)
    assert hop_time(hop) == dry_hop_days(time, shown)


def test_other_hops_keep_their_minutes():
    assert hop_time(SimpleNamespace(use="Boil", time=4320, display_time=None)) == 4320


def test_brew_again_sees_no_change_between_three_days_and_4320_minutes():
    def recipe(time):
        hop = models.RecipeHop(name="Late", use="Dry Hop", amount=50.0, alpha=12.0, time=time)
        return models.Recipes(batch_size=20, hops=[hop])

    assert brew_again.changes(recipe(3), recipe(4320)) == []
    [change] = brew_again.changes(recipe(5), recipe(4320))
    assert (change.planned.time, change.brewed.time) == (5, 3)
