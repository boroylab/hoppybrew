"""A batch keeps the fermentation plan it was started with (#359)."""

from datetime import datetime, timedelta, timezone

import pytest

import Database.Models as models
from tests.test_endpoints.test_fermentation_plan_api import PROFILE, create_batch, with_profile


def _plan(client, batch):
    response = client.get(f"/batches/{batch['id']}/fermentation/plan")
    assert response.status_code == 200, response.text
    return response.json()


def _steps(plan):
    return [(s["name"], s["temperature_c"], s["hold_days"]) for s in plan["steps"]]


def _first_step(client, batch):
    return client.get(f"/fermentation-profiles/{batch['fermentation_profile_id']}/steps").json()[0]


def _change(client, batch, **fields):
    step = _first_step(client, batch)
    response = client.put(f"/fermentation-steps/{step['id']}", json=fields)
    assert response.status_code == 200, response.text


@pytest.mark.parametrize("status", ["fermenting", "conditioning", "complete", "archived"])
def test_a_started_batch_keeps_its_plan_through_every_change(client, db_session, status):
    batch = with_profile(client, db_session, status=status, name=f"Kept {status}")
    before = _plan(client, batch)
    url = f"/fermentation-profiles/{batch['fermentation_profile_id']}"

    _change(client, batch, temperature=12, duration_days=14)
    assert client.post(f"{url}/steps", json={
        "step_order": 4, "name": "Keg", "step_type": "conditioning", "temperature": 3, "duration_days": 1,
    }).status_code == 201
    client.delete(f"/fermentation-steps/{_first_step(client, batch)['id']}")
    client.put(url, json={"is_pressurized": False, "name": "For the next one"})
    after = _plan(client, batch)
    assert after["steps"] == before["steps"] and after["profile"] == before["profile"]
    # A finished beer has nothing left to change its plan for.
    assert after["profile_changed"] is (status in ("fermenting", "conditioning"))

    assert client.delete(url).status_code == 204
    gone = _plan(client, batch)
    assert gone["steps"] == before["steps"] and gone["profile"]["name"] == PROFILE["name"]
    assert gone["profile_changed"] is False
    kept = client.get(f"/batches/{batch['id']}").json()
    assert kept["fermentation_profile_id"] is None
    assert [s["name"] for s in kept["fermentation_plan"]["steps"]] == [s["name"] for s in PROFILE["steps"]]


@pytest.mark.parametrize("status", ["planning", "brewing"])
def test_a_batch_that_has_not_started_follows_the_profile(client, db_session, status):
    batch = with_profile(client, db_session, status=status, name=f"Follows {status}")
    _change(client, batch, temperature=12)
    plan = _plan(client, batch)
    assert plan["steps"][0]["temperature_c"] == 12 and plan["profile_changed"] is False
    client.delete(f"/fermentation-profiles/{batch['fermentation_profile_id']}")
    assert _plan(client, batch)["status"] == "no_profile"


def test_the_changed_plan_can_be_taken_over_and_is_kept_from_then_on(client, db_session):
    batch = with_profile(client, db_session, name="Taken over")
    pitched = datetime.now(timezone.utc) - timedelta(days=1)
    client.put(f"/batches/{batch['id']}", json={"fermentation_started_at": pitched.isoformat()})
    _change(client, batch, duration_days=6)
    assert _plan(client, batch)["steps"][0]["hold_days"] == 4

    taken = client.post(f"/batches/{batch['id']}/fermentation/plan/take-over")
    assert taken.status_code == 200, taken.text
    assert taken.json()["steps"][0]["hold_days"] == 6 and taken.json()["profile_changed"] is False

    _change(client, batch, duration_days=9)
    plan = _plan(client, batch)
    assert plan["steps"][0]["hold_days"] == 6 and plan["profile_changed"] is True


def test_saving_the_profile_as_it_is_offers_nothing(client, db_session):
    """The profile's page saves every step with its button."""
    batch = with_profile(client, db_session, name="Unchanged")
    url = f"/fermentation-profiles/{batch['fermentation_profile_id']}"
    step = _first_step(client, batch)
    fields = {k: v for k, v in step.items() if k not in ("id", "fermentation_profile_id", "created_at", "updated_at")}
    client.put(f"/fermentation-steps/{step['id']}", json=fields)
    client.put(url, json={"name": "Another name", "is_pressurized": True})
    assert _plan(client, batch)["profile_changed"] is False
    # And back again: the same plan.
    _change(client, batch, temperature=12)
    assert _plan(client, batch)["profile_changed"] is True
    _change(client, batch, temperature=18)
    assert _plan(client, batch)["profile_changed"] is False


def test_choosing_another_profile_ends_the_copy_and_the_same_one_does_not(client, db_session):
    batch = with_profile(client, db_session, name="Chosen again")
    old = batch["fermentation_profile_id"]
    _change(client, batch, temperature=12)
    client.put(f"/batches/{batch['id']}", json={"fermentation_profile_id": old, "brewer": "Me"})
    assert _plan(client, batch)["steps"][0]["temperature_c"] == 18

    other = client.post("/fermentation-profiles", json={**PROFILE, "name": "Lager", "steps": [
        {"step_order": 1, "name": "Cold", "step_type": "primary", "temperature": 10, "duration_days": 20},
    ]}).json()
    client.put(f"/batches/{batch['id']}", json={"fermentation_profile_id": other["id"]})
    assert _steps(_plan(client, batch)) == [("Cold", 10, 20)]
    client.put(f"/batches/{batch['id']}", json={"fermentation_profile_id": None})
    assert _plan(client, batch)["status"] == "no_profile"


def test_nothing_to_take_over_without_a_profile(client, db_session):
    batch = create_batch(client, db_session, name="None")
    assert client.post(f"/batches/{batch['id']}/fermentation/plan/take-over").status_code == 409
    assert client.post("/batches/999999/fermentation/plan/take-over").status_code == 404


def test_the_co2_in_the_bottles_is_not_the_next_brews(client, db_session):
    """Primed for 2.4 volumes and shown 2.8 after the profile went from 20 to 8 °C."""
    batch = with_profile(client, db_session, name="Bottled")
    client.put(f"/batches/{batch['id']}", json={
        "fermentation_started_at": (datetime.now(timezone.utc) - timedelta(days=9)).isoformat()})

    def dissolved():
        return client.post(f"/batches/{batch['id']}/packaging-check", json={}).json()

    before = dissolved()
    for step in client.get(f"/fermentation-profiles/{batch['fermentation_profile_id']}/steps").json():
        client.put(f"/fermentation-steps/{step['id']}", json={"temperature": 8, "pressure_psi": 1})
    assert dissolved() == before


def test_another_batchs_plan_is_its_own(client, db_session):
    first = with_profile(client, db_session, name="First")
    second = create_batch(client, db_session, status="planning", name="Second")
    client.put(f"/batches/{second['id']}", json={"fermentation_profile_id": first["fermentation_profile_id"]})
    _change(client, first, temperature=12)
    assert _plan(client, first)["steps"][0]["temperature_c"] == 18
    assert _plan(client, second)["steps"][0]["temperature_c"] == 12
    rows = db_session.query(models.Batches).filter(models.Batches.fermentation_plan.isnot(None)).all()
    assert [row.id for row in rows] == [first["id"]]
