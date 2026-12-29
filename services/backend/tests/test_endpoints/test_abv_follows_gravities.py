"""An ABV HoppyBrew worked out follows a corrected OG or FG; a typed one stays (#225)."""

from datetime import timedelta

import pytest

import Database.Models as models
from modules.batch_abv import is_worked_out
from modules.brewing_calculations import ABV_FACTOR
from tests.test_endpoints import test_cider_finishing as cider
from tests.test_endpoints.test_batch_packaging import FORCED, create_batch


def _package(client, batch_id, **body):
    response = client.post(f"/batches/{batch_id}/package", json={**FORCED, **body})
    assert response.status_code == 200, response.text
    return response.json()["batch"]


def _put(client, batch_id, **body):
    response = client.put(f"/batches/{batch_id}", json=body)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def batch_id(client, db_session):
    return create_batch(client, db_session)["id"]


def test_a_worked_out_abv_follows_the_og(client, batch_id):
    packaged = _package(client, batch_id, measured_og=1.050, measured_fg=1.010)
    assert packaged["measured_abv"] == pytest.approx(5.25)
    assert packaged["measured_abv_worked_out"] is True

    corrected = _put(client, batch_id, measured_og=1.055)
    assert corrected["measured_abv"] == pytest.approx(5.90625)
    assert corrected["measured_abv_worked_out"] is True

    # Back again, and an edit that has nothing to do with it.
    assert _put(client, batch_id, measured_og=1.050)["measured_abv"] == pytest.approx(5.25)
    assert _put(client, batch_id, notes="Clear")["measured_abv"] == pytest.approx(5.25)


def test_an_abv_that_was_typed_stays(client, batch_id):
    packaged = _package(
        client, batch_id, measured_og=1.050, measured_fg=1.010, measured_abv=5.3
    )
    assert packaged["measured_abv_worked_out"] is False
    assert _put(client, batch_id, measured_og=1.055)["measured_abv"] == 5.3


def test_a_typed_abv_that_is_nearly_the_formula_s_stays(client, batch_id):
    """The formula gives 5.250000000000004; 5.25 is what a person writes."""
    packaged = _package(
        client, batch_id, measured_og=1.050, measured_fg=1.010, measured_abv=5.25
    )
    assert packaged["measured_abv_worked_out"] is False
    assert _put(client, batch_id, measured_og=1.055)["measured_abv"] == 5.25


def test_an_og_corrected_from_below_the_fg_gives_the_abv_it_lacked(client, batch_id):
    assert _package(client, batch_id, measured_og=1.005, measured_fg=1.010)["measured_abv"] is None
    assert _put(client, batch_id, measured_og=1.050)["measured_abv"] == pytest.approx(5.25)


def test_the_og_of_a_batch_that_is_not_packaged_makes_no_abv(client, db_session, batch_id):
    db_session.get(models.Batches, batch_id).measured_fg = 1.010
    db_session.commit()
    assert _put(client, batch_id, measured_og=1.050)["measured_abv"] is None


@pytest.mark.parametrize(
    "og, fg, abv",
    [
        (None, None, 5.6),
        (1.050, None, 5.6),
        (1.050, 1.010, 5.2),
        (1.050, 1.010, None),
        # Even one with the formula's own decimals.
        (1.050, 1.010, (1.050 - 1.010) * ABV_FACTOR),
    ],
)
def test_an_imported_batch_keeps_the_abv_it_came_with(client, db_session, batch_id, og, fg, abv):
    packaged = _package(client, batch_id)
    assert packaged["measured_abv"] is None
    batch = db_session.get(models.Batches, batch_id)
    batch.measured_og, batch.measured_fg, batch.measured_abv = og, fg, abv
    batch.brewfather_data = {"measured": {"measuredOg": og, "measuredFg": fg, "measuredAbv": abv}}
    db_session.commit()

    corrected = _put(client, batch_id, measured_og=1.055)
    assert corrected["measured_abv"] == abv
    assert corrected["measured_abv_worked_out"] is False


def test_an_abv_left_behind_by_an_older_version_is_known(client, db_session, batch_id):
    """Its gravities were corrected, and the old figure was sent back with them.

    It is left alone until something about the gravities is saved again.
    """
    _package(client, batch_id, measured_og=1.050, measured_fg=1.010)
    left = _package(
        client, batch_id, measured_og=1.050, measured_fg=1.005,
        measured_abv=(1.050 - 1.010) * ABV_FACTOR,
    )
    assert left["measured_abv_worked_out"] is True
    assert _put(client, batch_id, notes="Clear")["measured_abv"] == pytest.approx(5.25)
    again = _package(client, batch_id, measured_og=1.050, measured_fg=1.005)
    assert again["measured_abv"] == pytest.approx(5.90625)


# --- back-sweetened ciders -----------------------------------------------------


def _sweetened(client, **packaging):
    batch_id = cider.fermenting_cider(client)["id"]
    cider.stabilise(client, batch_id)
    cider.sweeten(client, batch_id)
    cider.back_sweeten(client, batch_id)
    cider.package(client, batch_id, **packaging)
    return batch_id


def test_the_final_abv_of_a_sweetened_cider_follows_its_own_rule(client):
    batch_id = _sweetened(client)
    assert cider.get(client, batch_id)["measured_abv"] == pytest.approx(cider.FINAL)

    thinned = ABV_FACTOR * 19 / 20
    corrected = _put(client, batch_id, measured_og=1.055)
    assert corrected["measured_abv"] == pytest.approx(0.055 * thinned)

    # The gravity before the sweetener is corrected on the step.
    cider.record(client, batch_id, "back_sweeten", gravity_before=1.002)
    batch = cider.get(client, batch_id)
    assert batch["measured_abv"] == pytest.approx(0.053 * thinned)
    assert batch["measured_abv_worked_out"] is True


def _agrees_with_finishing(batch):
    assert batch["measured_abv_worked_out"] is True
    assert batch["finishing"]["final_abv"] == pytest.approx(batch["measured_abv"], abs=0.0051)


def test_recalculating_the_hydrometer_moves_the_abv_of_a_sweetened_cider(client, db_session):
    """#437: the gravity before the sweetener is a reading, and that one changed."""
    batch_id = cider.fermenting_cider(client)["id"]
    device = models.Device(name="Float", device_type="ispindel", batch_id=batch_id)
    db_session.add(device)
    db_session.flush()
    db_session.add(
        models.FermentationReadings(
            batch_id=batch_id, device_id=device.id, source="device", gravity=1.008,
            timestamp=cider.now() - timedelta(days=30), raw={"angle": 30, "gravity_received": 1.008},
        )
    )
    db_session.commit()
    cider.stabilise(client, batch_id)
    cider.sweeten(client, batch_id)
    cider.back_sweeten(client, batch_id, gravity_before=None, gravity_after=1.012)
    cider.package(client, batch_id, measured_fg=1.012)
    before = cider.get(client, batch_id)
    _agrees_with_finishing(before)

    points = [{"angle": 25, "gravity_sg": 0.996}, {"angle": 60, "gravity_sg": 1.066}]
    cider.ok(client.put(f"/devices/{device.id}/calibration", json={"points": points}))
    cider.ok(client.post(f"/devices/{device.id}/calibration/apply"))
    after = cider.get(client, batch_id)
    # 1.006 before the sweetener and not 1.008.
    assert after["measured_abv"] > before["measured_abv"] + 0.2
    _agrees_with_finishing(after)


def test_removing_the_back_sweeten_step_of_a_packaged_cider(client):
    """The stored ABV stayed while the finishing figures said another."""
    batch_id = _sweetened(client)
    [step] = [s for s in cider.ok(client.get(f"/batches/{batch_id}/steps"))
              if s["step_key"] == "back_sweeten"]
    assert client.delete(f"/batches/{batch_id}/steps/{step['id']}").status_code == 204

    batch = cider.get(client, batch_id)
    assert batch["measured_abv"] == pytest.approx(0.046 * ABV_FACTOR)
    _agrees_with_finishing(batch)


def test_a_cider_sweetened_in_the_keg_gets_its_final_abv(client):
    batch_id = cider.fermenting_cider(client)["id"]
    packaged = cider.package(
        client, batch_id, measured_fg=1.000, packaging_date=cider.now().date().isoformat()
    )["batch"]
    assert packaged["measured_abv"] == pytest.approx(cider.FERMENTED)

    # In the keg means after packaging. The helper's own time, a day ago, is
    # before today's packaging day for half of every day (00:00 to 12:00 UTC).
    cider.sweeten(client, batch_id)
    cider.back_sweeten(client, batch_id, done_at=cider.now())
    batch = cider.get(client, batch_id)
    assert batch["measured_abv"] == pytest.approx(cider.FINAL)
    _agrees_with_finishing(batch)


def test_a_typed_abv_of_a_sweetened_cider_stays(client):
    batch_id = _sweetened(client, measured_abv=6.0)
    cider.record(client, batch_id, "back_sweeten", gravity_before=1.002)
    assert _put(client, batch_id, measured_og=1.055)["measured_abv"] == 6.0


def test_a_batch_that_was_never_packaged_has_no_worked_out_abv(db_session):
    assert is_worked_out(models.Batches(measured_og=1.050, measured_fg=1.010)) is False


def test_the_litres_added_at_sweetening_are_in_the_final_abv(client):
    batch_id = _sweetened(client)
    [row] = [r for r in cider.get(client, batch_id)["inventory_fermentables"]
             if r["amount_is_weight"] is False and r["amount"] == 1.0
             and r["name"] == cider.SWEET_JUICE["name"]]

    def abv():
        batch = cider.get(client, batch_id)
        _agrees_with_finishing(batch)
        return batch["measured_abv"]

    twice = {**cider.SWEET_JUICE, "amount": 2.0}
    assert client.put(f"/inventory/fermentables/{row['id']}", json=twice).status_code == 200
    assert abv() == pytest.approx(cider.FERMENTED * 19 / 21)

    assert client.delete(f"/inventory/fermentables/{row['id']}").status_code == 204
    assert abv() == pytest.approx(cider.FERMENTED)

    cider.sweeten(client, batch_id)
    assert abv() == pytest.approx(cider.FINAL)
