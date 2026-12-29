"""The water figures typed on the planning page are saved with the batch (#280)."""

import pytest

from tests.test_endpoints.test_batch_packaging import create_batch


@pytest.fixture
def batch_id(client, db_session):
    return create_batch(client, db_session)["id"]


def read(client, batch_id):
    return client.get(f"/batches/{batch_id}").json()


def test_what_was_typed_is_there_after_a_reload_and_nothing_else(client, batch_id):
    assert read(client, batch_id)["water_plan"] is None
    typed = {"mash_water_l": 18.5, "batch_size_l": 20.0, "evap_rate_pct_per_h": 0.0}
    answer = client.put(f"/batches/{batch_id}", json={"water_plan": typed})
    assert answer.status_code == 200, answer.text
    assert read(client, batch_id)["water_plan"] == typed


def test_a_later_save_replaces_it_and_null_takes_it_out(client, batch_id):
    client.put(f"/batches/{batch_id}", json={"water_plan": {"mash_water_l": 18.5}})
    client.put(f"/batches/{batch_id}", json={"water_plan": {"trub_loss_l": 1.5}})
    assert read(client, batch_id)["water_plan"] == {"trub_loss_l": 1.5}
    # Another field's save leaves it alone.
    client.put(f"/batches/{batch_id}", json={"notes": "Soft water"})
    assert read(client, batch_id)["water_plan"] == {"trub_loss_l": 1.5}
    client.put(f"/batches/{batch_id}", json={"water_plan": None})
    assert read(client, batch_id)["water_plan"] is None


def test_scaling_does_not_change_the_litres_somebody_typed(client, batch_id):
    client.put(f"/batches/{batch_id}", json={"water_plan": {"mash_water_l": 18.5, "batch_size_l": 20.0}})
    answer = client.post(f"/batches/{batch_id}/scale", json={"target_batch_size": 40})
    assert answer.status_code == 200, answer.text
    assert answer.json()["batch_size"] == 40
    assert answer.json()["water_plan"] == {"mash_water_l": 18.5, "batch_size_l": 20.0}


@pytest.mark.parametrize("plan", [
    {"mash_water_l": -1}, {"mash_thickness_l_per_kg": 0}, {"evap_rate_pct_per_h": 101}, {"mash_water": 12},
])
def test_an_impossible_figure_is_refused(client, batch_id, plan):
    assert client.put(f"/batches/{batch_id}", json={"water_plan": plan}).status_code == 422
    assert read(client, batch_id)["water_plan"] is None
