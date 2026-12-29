"""``POST /batches/{id}/packaging-check``: the save's warnings, before the save.

When there is a warning is held in ``tests/test_modules/test_packaging_checks.py``;
here: that the check and the save say the same, write nothing before the
save, and read the right readings and the right expected FG.
"""

from datetime import datetime, timedelta, timezone

import pytest

import Database.Models as models

UTC = timezone.utc


def make_batch(client, db_session, og=1.050, fg=1.010, beverage_type="beer"):
    response = client.post(
        "/recipes",
        json={
            "name": "Check Recipe",
            "version": 1,
            "type": "All Grain",
            "beverage_type": beverage_type,
            "brewer": "Tester",
            "batch_size": 20.0,
            "boil_size": 25.0,
            "boil_time": 60,
        },
    )
    assert response.status_code == 201, response.text
    response = client.post(
        "/batches",
        json={
            "recipe_id": response.json()["id"],
            "batch_name": "Check batch",
            "batch_number": 1,
            "batch_size": 20.0,
            "brewer": "Test Brewer",
            "brew_date": (datetime.now(UTC) - timedelta(days=30)).isoformat(),
            "status": "fermenting",
        },
    )
    assert response.status_code == 201, response.text
    batch = db_session.get(models.Batches, response.json()["id"])
    batch.recipe.og, batch.recipe.fg = og, fg
    db_session.commit()
    return batch


def read(db_session, batch, days_ago, gravity, **values):
    db_session.add(
        models.FermentationReadings(
            batch_id=batch.id,
            timestamp=datetime.now(UTC) - timedelta(days=days_ago),
            gravity=gravity,
            **values,
        )
    )
    db_session.commit()


def check(client, batch, **sheet):
    response = client.post(f"/batches/{batch.id}/packaging-check", json=sheet)
    assert response.status_code == 200, response.text
    return response.json()


def save(client, batch, **sheet):
    response = client.post(
        f"/batches/{batch.id}/package",
        json={
            "packaging_date": datetime.now(UTC).date().isoformat(),
            "package_type": "bottles",
            "measured_og": 1.050,
            **sheet,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["warnings"]


def test_a_beer_above_its_fg_is_said_before_the_save_and_with_it(client, db_session):
    batch = make_batch(client, db_session)
    read(db_session, batch, 1, 1.020)

    said = check(client, batch, package_type="bottles")["fermentation_warning"]
    assert "1.020" in said and "1.010" in said
    # Nothing was written, and nothing stops the save.
    db_session.refresh(batch)
    assert (batch.status, batch.packaging_date) == ("fermenting", None)
    assert said in save(client, batch)
    db_session.refresh(batch)
    assert batch.status == "conditioning"


def test_a_falling_gravity_needs_no_expected_fg(client, db_session):
    batch = make_batch(client, db_session, og=None, fg=None)
    read(db_session, batch, 2, 1.016)
    read(db_session, batch, 0, 1.012)
    assert "falling" in check(client, batch)["fermentation_warning"]


def test_a_finished_beer_an_empty_sheet_and_no_readings_say_nothing(client, db_session):
    batch = make_batch(client, db_session)
    nothing = {
        "fermentation_warning": None,
        "no_gravity_warning": None,
        "carbonation_warning": None,
        "fermentation_pressure_psi": None,
    }
    # Without a reading there is nothing to judge by, and that is said apart.
    unknown = check(client, batch)
    assert unknown.pop("fermentation")["key"] == "no_reading"
    assert "No gravity is recorded" in unknown.pop("no_gravity_warning")
    assert set(unknown.values()) == {None}
    read(db_session, batch, 3, 1.011)
    read(db_session, batch, 0, 1.010)
    finished = check(client, batch)
    assert finished.pop("fermentation")["key"] == "finished"
    assert finished == nothing
    assert save(client, batch, measured_fg=1.010) == []


def test_the_expected_fg_follows_the_measured_og(client, db_session):
    # 80 % from 1.080 ends at 1.016, not at the recipe's 1.010.
    batch = make_batch(client, db_session)
    read(db_session, batch, 0, 1.017)
    assert check(client, batch)["fermentation_warning"] is not None
    assert check(client, batch, measured_og=1.080)["fermentation_warning"] is None


def test_hidden_readings_and_impossible_ones_do_not_count(client, db_session):
    batch = make_batch(client, db_session)
    read(db_session, batch, 0.2, 1.030, excluded=True)
    read(db_session, batch, 0.1, 0.0)
    assert check(client, batch)["fermentation_warning"] is None


def test_readings_after_the_packaging_date_are_not_this_beer(client, db_session):
    batch = make_batch(client, db_session)
    read(db_session, batch, 10, 1.010)
    read(db_session, batch, 1, 1.030)
    bottled = (datetime.now(UTC) - timedelta(days=9)).date().isoformat()
    assert check(client, batch, packaging_date=bottled)["fermentation_warning"] is None
    assert check(client, batch)["fermentation_warning"] is not None


def test_too_much_sugar_is_said_before_the_save(client, db_session):
    batch = make_batch(client, db_session)
    sheet = {
        "package_type": "bottles",
        "packaged_volume_l": 19.0,
        "carbonation_method": "priming",
        "priming_sugar_type": "table",
        "priming_sugar_g": 300.0,
        "priming_temp_c": 20.0,
        "target_co2_volumes": 2.4,
    }
    said = check(client, batch, **sheet)["carbonation_warning"]
    assert "5.0 volumes" in said
    assert said in save(client, batch, **sheet)


def test_too_much_sugar_is_said_without_the_temperature_too(client, db_session):
    # The conditioning page counts with 20 °C and warned after the save (#297).
    batch = make_batch(client, db_session)
    sheet = {
        "package_type": "bottles",
        "packaged_volume_l": 10.0,
        "carbonation_method": "priming",
        "priming_sugar_type": "table",
        "priming_sugar_g": 200.0,
    }
    said = check(client, batch, **sheet)["carbonation_warning"]
    assert "temperature is not filled in" in said
    assert "was 20 °C" in said and "about 6.1 volumes" in said

    # An ordinary amount is nothing to warn about, whatever the temperature.
    ordinary = {**sheet, "priming_sugar_g": 60.0}
    assert check(client, batch, **ordinary)["carbonation_warning"] is None
    # In a keg only the target says that it is too much.
    keg = {**sheet, "package_type": "keg", "target_co2_volumes": 2.4}
    assert "well above your target of 2.4" in check(client, batch, **keg)["carbonation_warning"]

    # How warm it was is read where it was measured, as the page does.
    read(db_session, batch, 1, 1.010, temperature=12.0)
    said = check(client, batch, **sheet)["carbonation_warning"]
    assert "was 12 °C" in said and "about 6.4 volumes" in said
    assert said in save(client, batch, **sheet)
    page = client.get(f"/batches/{batch.id}/conditioning/carbonation").json()
    assert page["settles_at_volumes"] == pytest.approx(6.4, abs=0.05)
    # Nothing was made up on the record.
    assert client.get(f"/batches/{batch.id}").json()["co2_volumes"] is None


def step(db_session, batch, step_key, days_ago=0.0, **values):
    db_session.add(
        models.BatchStep(
            batch_id=batch.id,
            step_key=step_key,
            done_at=datetime.now(UTC) - timedelta(days=days_ago),
            **values,
        )
    )
    db_session.commit()
    db_session.refresh(batch)


def additive(client, db_session, batch, name):
    row = {
        "name": name, "type": "Stabiliser", "use": "Stabilise", "time": 0,
        "amount": 3, "batch_size": 20, "batch_id": batch.id,
    }
    added = client.post("/inventory/miscs", json=row)
    assert added.status_code == 201, added.text
    db_session.refresh(batch)


def sweetener(client, db_session, batch):
    row = {
        "name": "Xylitol", "type": "Sugar", "stage": "Back-sweeten", "amount": 0.5,
        "not_fermentable": True, "batch_size": 20, "batch_id": batch.id,
    }
    added = client.post("/inventory/fermentables", json=row)
    assert added.status_code == 201, added.text
    db_session.refresh(batch)


@pytest.mark.parametrize("stabilised", [False, True])
def test_a_cider_stopped_on_purpose_is_not_unfinished(client, db_session, stabilised):
    batch = make_batch(client, db_session, fg=1.000, beverage_type="cider")
    read(db_session, batch, 3, 1.010)
    read(db_session, batch, 0, 1.010)
    if stabilised:
        step(db_session, batch, "stabilise")
    said = check(client, batch)["fermentation_warning"]
    assert (said is None) is stabilised


@pytest.mark.parametrize("name,said", [("Potassium sorbate", False), ("Campden", True)])
def test_campden_alone_does_not_make_a_sweet_cider_finished(client, db_session, name, said):
    # 1.020 for six days, and 1.000 expected (#337).
    batch = make_batch(client, db_session, fg=1.000, beverage_type="cider")
    for days_ago in (6, 3, 0):
        read(db_session, batch, days_ago, 1.020)
    before = check(client, batch)["fermentation_warning"]
    assert "1.020" in before and "1.000" in before
    additive(client, db_session, batch, name)
    step(db_session, batch, "stabilise")

    after = check(client, batch, package_type="bottles")["fermentation_warning"]
    assert after == (before if said else None)
    saved = save(client, batch, measured_fg=1.020)
    assert (before in saved) is said


def test_a_sweetener_the_yeast_leaves_alone_hides_no_unfinished_cider(client, db_session):
    batch = make_batch(client, db_session, fg=1.000, beverage_type="cider")
    sweetener(client, db_session, batch)
    step(db_session, batch, "back_sweeten", 1, gravity_before=1.020, gravity_after=1.030)
    read(db_session, batch, 0, 1.030)
    said = check(client, batch)["fermentation_warning"]
    assert "1.020" in said and "1.000 was expected" in said
    # It was dry, and is sweet from the xylitol alone.
    batch.steps[0].gravity_before, batch.steps[0].gravity_after = 1.000, 1.010
    db_session.commit()
    assert check(client, batch, measured_fg=1.010)["fermentation_warning"] is None


def test_without_a_gravity_before_the_last_reading_before_it_counts(client, db_session):
    batch = make_batch(client, db_session, fg=1.000, beverage_type="cider")
    read(db_session, batch, 9, 1.020)
    sweetener(client, db_session, batch)
    step(db_session, batch, "back_sweeten", 8)
    read(db_session, batch, 0, 1.030)
    assert "1.020 before" in check(client, batch)["fermentation_warning"]


@pytest.mark.parametrize(
    "points, asked",
    [
        ([], True),  # Never measured.
        ([(1, 1.030)], True),  # Measured once.
        ([(3, 1.030), (1, 1.024)], True),  # Still going down.
        ([(9, 1.030), (5, 1.022)], True),  # It was, when last measured.
        ([(8, 1.020), (5, 1.020)], False),  # The same three days apart.
        ([(1, 1.001)], False),  # Dry: nothing left to ferment.
    ],
)
def test_sorbate_does_not_stand_in_for_a_gravity_that_holds_still(
    client, db_session, points, asked
):
    batch = make_batch(client, db_session, fg=1.000, beverage_type="cider")
    for days_ago, gravity in points:
        read(db_session, batch, days_ago, gravity)
    additive(client, db_session, batch, "Potassium sorbate")
    step(db_session, batch, "stabilise")
    answer = check(client, batch, package_type="bottles")
    said = answer["fermentation_warning"] or answer["no_gravity_warning"]
    assert (said is not None and "two or three days apart" in said) is asked


def test_an_unknown_batch_is_a_404(client):
    assert client.post("/batches/999999/packaging-check", json={}).status_code == 404


def test_a_stabilised_cider_is_not_told_two_things_about_its_sugar(client, db_session):
    batch = make_batch(client, db_session, fg=1.000, beverage_type="cider")
    sheet = {
        "package_type": "bottles",
        "packaged_volume_l": 19.0,
        "carbonation_method": "priming",
        "priming_sugar_type": "table",
        "priming_sugar_g": 300.0,
        "priming_temp_c": 20.0,
    }
    assert check(client, batch, **sheet)["carbonation_warning"] is not None
    db_session.add(
        models.BatchStep(
            batch_id=batch.id, step_key="stabilise", done_at=datetime.now(UTC)
        )
    )
    db_session.commit()
    db_session.refresh(batch)
    assert batch.finishing["priming_warning"]
    assert check(client, batch, **sheet)["carbonation_warning"] is None


def test_a_gravity_that_is_known_is_not_called_missing(client, db_session):
    batch = make_batch(client, db_session)
    # Hidden or impossible: still not known.
    read(db_session, batch, 0.2, 1.030, excluded=True)
    read(db_session, batch, 0.1, 0.0)
    assert check(client, batch)["no_gravity_warning"] is not None
    assert check(client, batch, measured_fg=1.010)["no_gravity_warning"] is None
    read(db_session, batch, 5, 1.010)
    assert check(client, batch)["no_gravity_warning"] is None


@pytest.mark.parametrize("name,sorbate", [("Potassium sorbate", True), ("Campden", False)])
def test_no_stabiliser_makes_up_for_a_missing_gravity(client, db_session, name, sorbate):
    batch = make_batch(client, db_session, beverage_type="cider")
    additive(client, db_session, batch, name)
    step(db_session, batch, "stabilise")
    said = check(client, batch)["no_gravity_warning"]
    assert ("sorbate does not stop" in said) is sorbate
    assert ("No gravity is recorded" in said) is not sorbate


def test_the_pressure_it_fermented_under_counts(client, db_session):
    # 117 g is right for 20 L from an airlock. From 1 bar it gives 3.2.
    batch = make_batch(client, db_session)
    sheet = {
        "package_type": "bottles",
        "packaged_volume_l": 20.0,
        "carbonation_method": "priming",
        "priming_sugar_type": "table",
        "priming_sugar_g": 117.0,
        "priming_temp_c": 20.0,
        "target_co2_volumes": 2.4,
    }
    said = check(client, batch, **sheet)
    assert (said["carbonation_warning"], said["fermentation_pressure_psi"]) == (None, None)

    typed = {**sheet, "priming_pressure_psi": 14.5}
    assert "about 3.2 volumes" in check(client, batch, **typed)["carbonation_warning"]

    # Read from the gauge instead: offered to the sheet, and counted without it.
    read(db_session, batch, 1, 1.010, temperature=20.0, pressure_bar=1.0)
    said = check(client, batch, **sheet)
    assert said["fermentation_pressure_psi"] == pytest.approx(14.5, abs=0.01)
    assert "about 3.2 volumes" in said["carbonation_warning"]
    # Vented long before, and said so.
    vented = {**sheet, "priming_pressure_psi": 0}
    assert check(client, batch, **vented)["carbonation_warning"] is None

    saved = client.post(
        f"/batches/{batch.id}/package",
        json={**typed, "packaging_date": datetime.now(UTC).date().isoformat()},
    ).json()
    assert saved["batch"]["priming_pressure_psi"] == 14.5
    assert saved["co2_volumes"] == pytest.approx(3.2, abs=0.03)
    page = client.get(f"/batches/{batch.id}/conditioning/carbonation").json()
    assert page["settles_at_volumes"] == pytest.approx(saved["co2_volumes"], abs=0.002)
    assert page["start"]["pressure_source"] == "bottling"


def test_a_deleted_hydrometer_does_not_count_as_a_reading_by_hand(client, db_session):
    # The broken one said 1.009, the one that works says 1.022 (#336).
    batch = make_batch(client, db_session, og=1.050, fg=1.011)
    works, broken = (
        client.post(
            "/devices", json={"name": name, "device_type": "ispindel", "batch_id": batch.id}
        ).json()["id"]
        for name in ("Works", "Broken")
    )
    for days_ago in (4, 3, 2, 1, 0):
        read(db_session, batch, days_ago, 1.022, device_id=works, source="device")
        read(db_session, batch, days_ago, 1.009, device_id=broken, source="device")
    before = check(client, batch)["fermentation_warning"]
    assert "1.022" in before

    assert client.delete(f"/devices/{broken}").status_code == 204
    assert check(client, batch)["fermentation_warning"] == before

    # One read with a glass hydrometer still decides.
    read(db_session, batch, 0, 1.011)
    assert check(client, batch)["fermentation_warning"] is None


def test_devices_deleted_before_their_name_was_kept_are_no_readings_by_hand(client, db_session):
    batch = make_batch(client, db_session, og=1.050, fg=1.011)
    for name, gravity in (("A", 1.022), ("B", 1.009)):
        read(db_session, batch, 0, gravity, source="device", raw={"device_name": name})
    assert "1.022" in check(client, batch)["fermentation_warning"]


@pytest.mark.parametrize("deleted_since", [False, True])
@pytest.mark.parametrize("with_fermenter", [False, True])
def test_a_sample_counts_before_the_hydrometer_in_the_fermenter(
    client, db_session, with_fermenter, deleted_since
):
    # The page asks for the fermenter, so nearly every sample names one (#419).
    batch = make_batch(client, db_session)
    device = client.post(
        "/devices", json={"name": "A", "device_type": "ispindel", "batch_id": batch.id}
    ).json()["id"]

    def sample(days_ago, gravity):
        body = {
            "timestamp": (datetime.now(UTC) - timedelta(days=days_ago)).isoformat(),
            "gravity": gravity,
            "device_id": device if with_fermenter else None,
        }
        response = client.post(f"/batches/{batch.id}/fermentation/readings", json=body)
        assert response.status_code == 201, response.text

    for days_ago in (4, 3, 2, 1, 0):
        read(db_session, batch, days_ago, 1.010, device_id=device, source="device")
    assert check(client, batch)["fermentation_warning"] is None
    sample(0.1, 1.024)
    if deleted_since:
        assert client.delete(f"/devices/{device}").status_code == 204
    assert "1.024" in check(client, batch)["fermentation_warning"]


def test_two_samples_that_agree_beat_a_stuck_hydrometer(client, db_session):
    batch = make_batch(client, db_session)
    device = client.post(
        "/devices", json={"name": "A", "device_type": "ispindel", "batch_id": batch.id}
    ).json()["id"]
    for days_ago in (4, 3, 2, 1, 0):
        read(db_session, batch, days_ago, 1.020, device_id=device, source="device")
    assert "1.020" in check(client, batch)["fermentation_warning"]
    for days_ago in (2.5, 0.1):
        read(db_session, batch, days_ago, 1.010, device_id=device)
    assert check(client, batch)["fermentation_warning"] is None
