"""The same batch or settings open on two devices (#212, #235, #284).

A save that says in ``base`` what its page had loaded writes only what the
brewer changed there, and never over a newer figure of somebody else's. One
without ``base`` comes from an older installed app and is still taken whole.
"""

import pytest

import Database.Models as models
from modules.brewing_calculations import calculate_abv
from tests.test_endpoints.test_batch_packaging import create_batch


def put(client, batch_id, body):
    response = client.put(f"/batches/{batch_id}", json=body)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def batch_id(client, db_session):
    return create_batch(client, db_session)["id"]


# --- the brew day (#212) -----------------------------------------------------


def test_two_devices_tick_two_tasks_and_both_are_kept(client, batch_id):
    put(client, batch_id, {"brew_day_state": {"init": {"heatWater": False, "grindGrains": False}}})
    tick = lambda key: {  # noqa: E731
        "brew_day_state": {"init": {key: True}}, "base": {"brew_day_state": {"init": {key: False}}}
    }
    put(client, batch_id, tick("heatWater"))
    saved = put(client, batch_id, tick("grindGrains"))
    assert saved["brew_day_state"]["init"] == {"heatWater": True, "grindGrains": True}


def test_the_same_reading_on_both_is_answered_with_the_first(client, batch_id):
    reading = lambda ph: {"brew_day_state": {"mashPh": ph}, "base": {"brew_day_state": {"mashPh": None}}}  # noqa: E731
    put(client, batch_id, reading(5.4))
    saved = put(client, batch_id, {
        "brew_day_state": {"mashPh": 5.5, "mashStartedAt": "2026-12-06T10:00:00Z"},
        "base": {"brew_day_state": {"mashPh": None, "mashStartedAt": None}},
    })
    # The reading is for the brewer to decide; the timer beside it is saved.
    assert saved["brew_day_state"] == {"mashPh": 5.4, "mashStartedAt": "2026-12-06T10:00:00Z"}
    # "Keep mine": the page has seen 5.4 now.
    saved = put(client, batch_id, {"brew_day_state": {"mashPh": 5.5}, "base": {"brew_day_state": {"mashPh": 5.4}}})
    assert saved["brew_day_state"]["mashPh"] == 5.5


def test_an_older_app_sends_the_whole_brew_day(client, batch_id):
    put(client, batch_id, {"brew_day_state": {"mashPh": 5.4, "init": {"heatWater": True}}})
    saved = put(client, batch_id, {"brew_day_state": {"mashPh": 5.3}})
    assert saved["brew_day_state"] == {"mashPh": 5.3}


def test_a_measurement_does_not_replace_a_newer_one(client, batch_id):
    put(client, batch_id, {"measured_og": 1.050, "base": {"measured_og": None}})
    saved = put(client, batch_id, {
        "measured_og": 1.052, "pre_boil_volume_l": 27.0,
        "base": {"measured_og": None, "pre_boil_volume_l": None},
    })
    assert (saved["measured_og"], saved["pre_boil_volume_l"]) == (1.050, 27.0)


def test_a_spill_is_the_litres_and_the_step_together(client, batch_id):
    put(client, batch_id, {"spilled_volume_l": 1.0, "spilled_step": "mash"})
    put(client, batch_id, {"spilled_volume_l": 2.0})
    saved = put(client, batch_id, {
        "spilled_volume_l": 3.0, "spilled_step": "boil",
        "base": {"spilled_volume_l": 1.0, "spilled_step": "mash"},
    })
    assert (saved["spilled_volume_l"], saved["spilled_step"]) == (2.0, "mash")


def test_a_date_is_compared_as_a_date(client, batch_id):
    saved = put(client, batch_id, {"fermentation_started_at": "2026-12-06T18:45:00+01:00"})
    saved = put(client, batch_id, {
        "fermentation_started_at": "2026-12-06T19:00:00Z",
        "base": {"fermentation_started_at": saved["fermentation_started_at"]},
    })
    assert saved["fermentation_started_at"].startswith("2026-12-06T19:00:00")


@pytest.mark.parametrize("base", [{"no_such_field": 1}, {"measured_og": "high"}])
def test_a_base_that_is_not_a_batch_is_refused(client, batch_id, base):
    response = client.put(f"/batches/{batch_id}", json={"measured_og": 1.05, "base": base})
    assert response.status_code == 422


# --- the plan (#427) ----------------------------------------------------------


def test_an_older_water_plan_does_not_replace_a_newer_one(client, db_session):
    batch_id = create_batch(client, db_session, status="planning")["id"]
    put(client, batch_id, {"water_plan": {"mash_water_l": 18, "sparge_water_l": 12}})
    late = {"water_plan": {"mash_water_l": 14}, "base": {"water_plan": None, "status": "planning"}}
    assert put(client, batch_id, late)["water_plan"] == {"mash_water_l": 18, "sparge_water_l": 12}
    # The brewer has seen it now, and types 14 again.
    late["base"]["water_plan"] = {"sparge_water_l": 12, "mash_water_l": 18}
    assert put(client, batch_id, late)["water_plan"] == {"mash_water_l": 14}


def test_a_plan_from_before_the_brew_day_does_not_go_into_it(client, batch_id, db_session):
    batch = db_session.get(models.Batches, batch_id)
    batch.status = "brewing"
    db_session.commit()
    late = {
        "water_plan": {"mash_water_l": 14}, "batch_name": "Dry stout",
        "base": {"water_plan": None, "batch_name": batch.batch_name, "status": "planning"},
    }
    saved = put(client, batch_id, late)
    assert (saved["water_plan"], saved["batch_name"]) == (None, "Dry stout")
    # Typed on the brew day itself, it does.
    late["base"] = {"water_plan": None, "status": "brewing"}
    assert put(client, batch_id, late)["water_plan"] == {"mash_water_l": 14}


def test_a_style_does_not_replace_a_newer_one(client, batch_id, db_session):
    styles = [models.BeerStyle(name=name) for name in ("Stout", "Porter")]
    db_session.add_all(styles)
    db_session.commit()
    stout, porter = (style.id for style in styles)
    before = client.get(f"/batches/{batch_id}").json()["recipe"]["style_id"]
    choose = lambda style, base: put(client, batch_id, {"style_id": style, "base": {"style_id": base}})  # noqa: E731
    assert choose(stout, before)["recipe"]["style_id"] == stout
    assert choose(porter, before)["recipe"]["style_id"] == stout
    assert choose(porter, stout)["recipe"]["style_id"] == porter


# --- the packaging record (#235) --------------------------------------------

RECORD = {
    "packaging_date": "2026-12-20", "package_type": "keg",
    "measured_og": 1.050, "measured_fg": 1.010, "carbonation_method": "forced",
    "carb_pressure_psi": 12.0, "carb_temp_c": 4.0,
    "kegs": [{"label": "Left", "size_l": 19.0, "volume_l": 18.5}],
}
# What a page loaded before any of that has, and sends when it is saved.
NOTHING = {
    "packaged_volume_l": None, "measured_og": None, "measured_fg": None, "measured_abv": None,
    "carbonation_method": None, "target_co2_volumes": None, "priming_sugar_type": None,
    "priming_sugar_g": None, "priming_temp_c": None, "priming_pressure_psi": None,
    "carb_pressure_psi": None,
    "carb_temp_c": None, "ready_to_drink_date": None, "kegs": [],
}
OLD_PAGE = {**NOTHING, "packaging_date": None, "package_type": None}


def package(client, batch_id, body):
    return client.post(f"/batches/{batch_id}/package", json=body)


def test_saving_an_old_sheet_keeps_the_gravities_and_the_kegs(client, batch_id):
    recorded = package(client, batch_id, RECORD).json()["batch"]
    assert recorded["measured_abv"] is not None
    sheet = {**NOTHING, "packaging_date": "2026-12-20", "package_type": "keg", "target_co2_volumes": 2.4}
    response = package(client, batch_id, {**sheet, "base": OLD_PAGE})
    assert response.status_code == 200, response.text
    saved = response.json()["batch"]
    for field in ("measured_og", "measured_fg", "measured_abv", "packaged_volume_l", "carb_pressure_psi",
                  "carbonation_method", "conditioning_temp_c"):
        assert saved[field] == recorded[field], field
    assert [(k["label"], k["volume_l"]) for k in saved["kegs"]] == [("Left", 18.5)]
    assert saved["target_co2_volumes"] == 2.4


@pytest.mark.parametrize("here", [{}, {"measured_fg": 1.012}])
def test_a_worked_out_abv_follows_the_gravities_of_both(client, batch_id, here):
    """Not a figure either device typed: it can be neither old nor in conflict."""
    before = package(client, batch_id, RECORD).json()["batch"]
    loaded = {key: before[key] for key in OLD_PAGE} | {"measured_abv": None, "kegs": RECORD["kegs"]}
    put(client, batch_id, {"measured_og": RECORD["measured_og"] + 0.006})
    response = package(client, batch_id, {**loaded, **here, "base": loaded})
    assert response.status_code == 200, response.text
    saved = response.json()["batch"]
    assert saved["measured_og"] == pytest.approx(RECORD["measured_og"] + 0.006)
    assert saved["measured_abv"] == pytest.approx(
        calculate_abv(saved["measured_og"], saved["measured_fg"]), abs=0.01
    )
    assert saved["measured_abv"] != before["measured_abv"]


def test_a_figure_changed_on_both_is_refused_and_nothing_is_written(client, batch_id, db_session):
    package(client, batch_id, RECORD)
    sheet = {**NOTHING, "packaging_date": "2026-12-20", "package_type": "keg", "measured_fg": 1.012,
             "target_co2_volumes": 2.4}
    response = package(client, batch_id, {**sheet, "base": OLD_PAGE})
    assert response.status_code == 409
    assert "measured fg" in response.json()["detail"]
    batch = client.get(f"/batches/{batch_id}").json()
    assert (batch["measured_fg"], batch["target_co2_volumes"]) == (1.010, None)
    # Seen by now, so the brewer's own figure goes in.
    response = package(client, batch_id, {**sheet, "base": {**OLD_PAGE, "measured_fg": 1.010}})
    assert response.json()["batch"]["measured_fg"] == 1.012


def test_other_kegs_on_both_are_refused_and_other_kegs_here_are_taken(client, batch_id):
    package(client, batch_id, RECORD)
    kegs = [{"label": None, "size_l": 19.0, "volume_l": 19.0}, {"label": None, "size_l": 9.5, "volume_l": 9.5}]
    sheet = {**NOTHING, "packaging_date": "2026-12-20", "package_type": "keg", "kegs": kegs}
    assert package(client, batch_id, {**sheet, "packaged_volume_l": 28.5, "base": OLD_PAGE}).status_code == 409
    saved = package(client, batch_id, {
        **sheet, "packaged_volume_l": 28.5,
        "base": {**OLD_PAGE, "packaged_volume_l": 18.5, "kegs": RECORD["kegs"]},
    }).json()["batch"]
    assert saved["packaged_volume_l"] == 28.5
    assert len(saved["kegs"]) == 2


def test_an_older_app_sends_the_whole_record(client, batch_id, db_session):
    package(client, batch_id, RECORD)
    response = package(client, batch_id, {**NOTHING, "packaging_date": "2026-12-21", "package_type": "keg"})
    assert response.status_code == 200
    assert response.json()["batch"]["measured_og"] is None
    assert db_session.query(models.BatchKeg).count() == 0


# --- the settings (#284) -----------------------------------------------------


def patch(client, changes, base):
    response = client.patch("/settings", json={"changes": changes, "base": base})
    assert response.status_code == 200, response.text
    return response.json()


def test_a_changed_setting_leaves_the_others(client):
    client.put("/settings", json={"vatRate": None, "pressureUnit": "psi"})
    patch(client, {"vatRate": 23}, {"vatRate": None})
    assert patch(client, {"pressureUnit": "bar"}, {"pressureUnit": "psi"}) == {"vatRate": 23, "pressureUnit": "bar"}
    assert client.get("/settings").json() == {"vatRate": 23, "pressureUnit": "bar"}


def test_a_setting_changed_on_both_keeps_the_first_and_says_so(client):
    patch(client, {"vatRate": 23}, {"vatRate": None})
    assert patch(client, {"vatRate": 20}, {"vatRate": None}) == {"vatRate": 23}
    assert patch(client, {"vatRate": 20}, {"vatRate": 23}) == {"vatRate": 20}


def test_clearing_the_rate_is_stored_as_none(client):
    patch(client, {"vatRate": 23}, {})
    assert patch(client, {"vatRate": None}, {"vatRate": 23}) == {"vatRate": None}


def test_a_rate_that_is_none_is_refused_here_too(client):
    assert client.patch("/settings", json={"changes": {"vatRate": 101}}).status_code == 422
