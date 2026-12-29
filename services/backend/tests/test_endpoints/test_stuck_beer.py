"""A beer that stopped too high is not finished, however equal its readings are.

A brewer with an OG of 1.044 measured 1.020 three times, two days apart, and
about 1.010 was expected. The app asked for two equal readings, so the brewer
bottled it with the full amount of sugar. What was left in the beer could still
make about five volumes of CO2.
"""

from datetime import datetime, timedelta, timezone

import pytest

from tests.test_endpoints.test_packaging_check import check, make_batch, read, save

UTC = timezone.utc

SUGAR = {
    "package_type": "bottles",
    "packaged_volume_l": 20.0,
    "carbonation_method": "priming",
    "priming_sugar_type": "table",
    "priming_sugar_g": 125.0,
    "priming_temp_c": 20.0,
    "target_co2_volumes": 2.5,
}


@pytest.fixture
def stuck(client, db_session):
    batch = make_batch(client, db_session, og=1.044, fg=1.010)
    for days_ago in (4, 2, 0):
        read(db_session, batch, days_ago, 1.020)
    return batch


def state(client, batch):
    response = client.get(f"/batches/{batch.id}/fermentation-state")
    assert response.status_code == 200, response.text
    return response.json()


def say_right(client, batch, gravity):
    return client.put(f"/batches/{batch.id}/right-final-gravity", json={"gravity": gravity})


def page(client, batch):
    return client.get(f"/batches/{batch.id}/conditioning/carbonation").json()


def test_equal_readings_do_not_make_a_stuck_beer_finished(client, stuck):
    now = state(client, stuck)
    assert (now["key"], now["warning"], now["can_be_right"]) == ("stopped_high", True, True)
    assert "1.020" in now["says"] and "1.010" in now["says"] and "5.0 volumes" in now["says"]
    # Nothing in it lets equal readings pass, and it says what to do.
    assert "are the same" not in now["says"]
    for word in ("hydrometer", "refractometer", "warm", "stir", "measure again"):
        assert word in now["advice"].replace("Then warm", "warm")

    said = check(client, stuck, **SUGAR)
    # One function: the page and the packaging sheet cannot disagree.
    assert said["fermentation_warning"] == now["says"] == said["fermentation"]["says"]


def test_what_is_left_in_the_beer_counts_with_the_sugar(client, stuck):
    said = check(client, stuck, **SUGAR)["carbonation_warning"]
    assert "about 2.5 volumes" in said and "about 7.5." in said and "burst" in said
    warnings = save(client, stuck, measured_og=1.044, **SUGAR)
    assert said in warnings
    assert any("has stopped at 1.020" in warning for warning in warnings)


def test_it_is_too_much_before_any_sugar_is_typed(client, stuck):
    said = check(client, stuck, package_type="bottles")["carbonation_warning"]
    assert "5.9 volumes" in said and "without any sugar" in said
    # A keg has a valve: what is left is said, bottles are not.
    keg = check(client, stuck, package_type="keg")
    assert keg["carbonation_warning"] is None and keg["fermentation_warning"]


def test_the_warning_stays_while_the_bottles_stand(client, stuck):
    save(client, stuck, measured_og=1.044, **SUGAR)
    body = page(client, stuck)
    assert "1.020" in body["warning"] and "7.5 volumes" in body["warning"]
    assert "cold" in body["warning"]
    # No curve that ends on the target, and no advice to keep them warm.
    assert (body["available"], body["reason"]) == (False, "can_ferment_again")
    assert body["target"].get("temperature_range_c") is None


def test_a_brewer_who_knows_says_so_once(client, db_session, stuck):
    said = say_right(client, stuck, 1.020)
    assert said.status_code == 200, said.text
    assert (said.json()["key"], said.json()["right_fg"]) == ("finished", 1.020)
    assert "1.020 is right for this beer" in said.json()["says"]

    after = check(client, stuck, **SUGAR)
    assert (after["fermentation_warning"], after["carbonation_warning"]) == (None, None)
    assert save(client, stuck, measured_og=1.044, measured_fg=1.020, **SUGAR) == []
    assert page(client, stuck)["warning"] is None
    # On the timeline, where it can be seen.
    notes = client.get(f"/batches/{stuck.id}/annotations").json()
    [note] = [n for n in notes if "right final gravity" in n["title"]]
    assert note["title"] == "1.020 is the right final gravity"

    # Deleted there, or taken back: the warning is back too.
    assert client.delete(f"/batches/{stuck.id}/annotations/{note['id']}").status_code == 204
    assert "7.5 volumes" in page(client, stuck)["warning"]
    assert say_right(client, stuck, 1.020).status_code == 200
    assert page(client, stuck)["warning"] is None
    assert client.delete(f"/batches/{stuck.id}/right-final-gravity").status_code == 204
    assert page(client, stuck)["warning"] is not None


def test_the_word_is_for_that_gravity_only(client, db_session, stuck):
    say_right(client, stuck, 1.014)
    assert state(client, stuck)["key"] == "stopped_high"
    # The later word replaces it, and a gravity that falls warns whatever was said.
    assert say_right(client, stuck, 1.020).json()["right_fg"] == 1.020
    read(db_session, stuck, -0.001, 1.016)
    read(db_session, stuck, 0, 1.016)
    assert state(client, stuck)["key"] == "working"


def test_a_cider_is_not_finished_because_somebody_says_so(client, db_session):
    cider = make_batch(client, db_session, fg=1.000, beverage_type="cider")
    for days_ago in (4, 2, 0):
        read(db_session, cider, days_ago, 1.020)
    assert (state(client, cider)["key"], state(client, cider)["can_be_right"]) == (
        "stopped_high", False,
    )
    assert say_right(client, cider, 1.020).status_code == 422
    assert state(client, cider)["right_fg"] is None


@pytest.mark.parametrize("gravity", [0.5, 1.6, None, "x"])
def test_only_a_gravity_can_be_right(client, stuck, gravity):
    assert say_right(client, stuck, gravity).status_code == 422
    assert client.get("/batches/999999/fermentation-state").status_code == 404


def test_milk_sugar_is_in_what_is_expected(client, db_session, stuck):
    # A forecast that knows of the lactose ends high by itself: nothing to say.
    stuck.recipe.fg = 1.019
    db_session.commit()
    assert state(client, stuck)["key"] == "finished"


def test_an_unknown_expected_fg_is_said(client, db_session):
    batch = make_batch(client, db_session, og=None, fg=None)
    for days_ago in (4, 2, 0):
        read(db_session, batch, days_ago, 1.020)
    now = state(client, batch)
    assert (now["key"], now["warning"], now["can_be_right"]) == ("end_not_known", False, True)
    assert "no final gravity is known" in now["says"]
    assert say_right(client, batch, 1.020).json()["key"] == "finished"


def test_a_healthy_beer_is_told_when_it_can_be_bottled(client, db_session):
    batch = make_batch(client, db_session)
    assert state(client, batch)["key"] == "no_reading"
    read(db_session, batch, 5.5, 1.030)
    assert state(client, batch)["key"] == "above_expected"
    read(db_session, batch, 2.5, 1.011)
    now = state(client, batch)
    assert now["key"] == "working"
    batch.fermentation_readings[0].excluded = True
    db_session.commit()
    # One low reading is not enough, and the page says when to look again.
    now = state(client, batch)
    assert (now["key"], now["warning"]) == ("measure_again", False)
    again = datetime.fromisoformat(now["measure_again_at"].replace("Z", "+00:00"))
    assert abs(again - (datetime.now(UTC) - timedelta(hours=12))) < timedelta(hours=1)
    read(db_session, batch, 0, 1.010)
    now = state(client, batch)
    assert (now["key"], now["measure_again_at"]) == ("finished", None)
    assert "safe" not in now["says"]
    # And nothing is in the way of its bottles.
    assert save(client, batch, measured_fg=1.010, **SUGAR) == []
    assert page(client, batch)["available"] is True


def test_a_reading_filled_in_is_not_a_second_one(client, db_session):
    batch = make_batch(client, db_session)
    read(db_session, batch, 3, 1.020)
    typed = check(client, batch, measured_fg=1.020)["fermentation"]["key"]
    filled_in = check(client, batch, measured_fg=1.020, fg_is_last_reading=True)
    assert (typed, filled_in["fermentation"]["key"]) == ("stopped_high", "above_expected")


def test_two_equal_readings_far_apart_are_two(client, db_session):
    batch = make_batch(client, db_session)
    read(db_session, batch, 12, 1.010)
    read(db_session, batch, 0, 1.010)
    assert state(client, batch)["key"] == "finished"


def test_a_hydrometer_in_the_fermenter_says_it_by_itself(client, db_session):
    batch = make_batch(client, db_session, og=1.044, fg=1.010)
    device = client.post(
        "/devices", json={"name": "A", "device_type": "ispindel", "batch_id": batch.id}
    ).json()["id"]
    for hours in range(0, 96, 6):
        read(db_session, batch, hours / 24, 1.020, device_id=device, source="device")
    assert state(client, batch)["key"] == "stopped_high"
