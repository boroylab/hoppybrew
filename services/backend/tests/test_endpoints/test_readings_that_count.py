"""What a hydrometer or a slip of the pen cannot make the current figure.

#312: gravity 0, 8.5, 30.5 or -1.2, and -127 or 85 °C, are kept as they came but
are no value for the chart, the latest figures or the advice. #313: a reading
dated in the future counts from then on. ``modules/readings_that_count`` decides.
"""

from datetime import datetime, timedelta, timezone

import pytest

import Database.Models as models
from modules.co2_at_packaging import estimated_start
from tests.test_endpoints.test_carbonation_estimate_api import add_reading, estimate, kegged
from tests.test_endpoints.test_packaging_check import check, make_batch

UTC = timezone.utc
NOW = datetime.now(UTC).replace(microsecond=0)


@pytest.fixture
def batch(client, db_session):
    batch = make_batch(client, db_session, og=1.050, fg=1.010)
    batch.measured_og = 1.050
    db_session.commit()
    return batch


@pytest.fixture
def device(db_session, batch):
    device = models.Device(
        name="Float A", device_type="ispindel", is_active=True, batch_id=batch.id,
        last_seen_at=NOW, configuration={"gravity_unit": "sg"},
    )
    db_session.add(device)
    db_session.commit()
    return device


def sent(db_session, device, hours_ago, gravity=1.020, temperature=19.0, **raw):
    """A reading as the device's ingest stores it."""
    return add_reading(
        db_session, device.batch_id, NOW - timedelta(hours=hours_ago), source="device",
        device_id=device.id, gravity=gravity, temperature=temperature,
        raw={"angle": 45.0, "interval": 900, "battery": 4.1, "gravity_unit": "sg", **raw},
    )


def chart(client, batch):
    return client.get(f"/batches/{batch.id}/fermentation/chart-data").json()


def listed(client, batch):
    rows = client.get(f"/batches/{batch.id}/fermentation/readings").json()
    return {row["id"]: row for row in rows}


def tile(client):
    body = client.get("/dashboard/summary").json()
    return body["vessels"][0], [item for item in body["attention"] if item["device_id"]]


@pytest.mark.parametrize("gravity", [0, 8.5, 30.5, -1.2])
def test_an_impossible_gravity_is_kept_but_is_no_figure(client, db_session, batch, device, gravity):
    good = sent(db_session, device, 2)
    bad = sent(db_session, device, 1, gravity=gravity)

    data = chart(client, batch)
    assert data["reading_id"] == [good, bad]
    assert data["gravity"] == [1.020, None]
    assert (data["attenuation"][0], data["attenuation"][1], data["abv"][1]) == (60.0, None, None)
    # What was measured with it is still good, and the page can say what was not.
    assert data["temperature"] == [19.0, 19.0]
    assert data["impossible_gravity"] == [{"reading_id": bad, "value": gravity}]

    row = listed(client, batch)[bad]
    assert (row["gravity"], row["impossible"]) == (gravity, ["gravity"])
    assert listed(client, batch)[good]["impossible"] == []

    vessel, attention = tile(client)
    assert (vessel["gravity"], vessel["attenuation_pct"]) == (1.020, 60.0)
    assert [item["kind"] for item in attention] == ["suspicious_reading"]
    assert "cannot be right" in attention[0]["title"]


@pytest.mark.parametrize("temperature", [-127.0, 85.0])
def test_a_failed_thermometer_leaves_the_gravity_good(client, db_session, batch, device, temperature):
    sent(db_session, device, 2)
    bad = sent(db_session, device, 1, gravity=1.018, temperature=temperature)

    data = chart(client, batch)
    assert (data["gravity"], data["temperature"]) == ([1.020, 1.018], [19.0, None])
    assert data["impossible_temperature"] == [{"reading_id": bad, "value": temperature}]
    assert data["impossible_gravity"] == []

    vessel, attention = tile(client)
    assert (vessel["gravity"], vessel["temperature_c"]) == (1.018, 19.0)
    assert [item["kind"] for item in attention] == ["suspicious_reading"]
    assert f"{temperature:.1f} °C" in attention[0]["detail"]


def test_the_strongest_and_the_driest_drink_are_possible(client, db_session, batch, device):
    sent(db_session, device, 3, gravity=1.180, temperature=-1.0)
    sent(db_session, device, 2, gravity=0.984, temperature=42.0)
    data = chart(client, batch)
    assert (data["gravity"], data["temperature"]) == ([1.180, 0.984], [-1.0, 42.0])
    assert data["impossible_gravity"] == data["impossible_temperature"] == []


def test_plato_is_a_hint_and_never_converted(client, db_session, batch, device):
    sent(db_session, device, 2, gravity=0)
    assert chart(client, batch)["plato_device_id"] == []

    sent(db_session, device, 1, gravity=8.5)
    data = chart(client, batch)
    assert data["plato_device_id"] == [device.id]
    assert data["gravity"] == [None, None]

    # The unit is put right: nothing left to check, and what came before stays out.
    device.configuration = {"gravity_unit": "plato"}
    db_session.commit()
    data = chart(client, batch)
    assert (data["plato_device_id"], data["gravity"]) == ([], [None, None])


def test_a_device_lying_flat_is_said_once_and_does_not_hold_up_the_packaging(
    client, db_session, batch, device
):
    sent(db_session, device, 72, gravity=1.010)
    sent(db_session, device, 24, gravity=1.010)
    flat = sent(db_session, device, 1, gravity=8.5, angle=89.0)
    data = chart(client, batch)
    assert (data["flat_reading_id"], data["impossible_gravity"]) == ([flat], [])
    assert data["plato_device_id"] == []
    assert tile(client)[1] == []

    # 1.140 lying on the bench is a possible gravity, but not this beer's.
    sent(db_session, device, 0.5, gravity=1.140, angle=89.0)
    assert check(client, batch)["fermentation_warning"] is None


def test_a_reading_without_a_gravity_is_no_0_percent(client, db_session, batch):
    add_reading(db_session, batch.id, NOW - timedelta(hours=1), ph=4.4)
    data = chart(client, batch)
    assert (data["abv"], data["attenuation"]) == ([None], [None])


def test_without_an_og_there_is_no_attenuation(client, db_session, batch, device):
    batch.measured_og = batch.recipe.og = batch.recipe.est_og = None
    db_session.commit()
    sent(db_session, device, 1)
    data = chart(client, batch)
    assert (data["gravity"], data["abv"], data["attenuation"]) == ([1.020], [None], [None])


def test_a_future_reading_is_not_the_latest(client, db_session, batch, device):
    now = sent(db_session, device, 1)
    later = add_reading(
        db_session, batch.id, NOW + timedelta(days=4), device_id=device.id,
        gravity=1.008, temperature=4.0,
    )

    data = chart(client, batch)
    assert (data["reading_id"], data["future_reading_id"]) == ([now], [later])
    rows = listed(client, batch)
    assert (rows[now]["in_future"], rows[later]["in_future"]) == (False, True)

    vessel, attention = tile(client)
    assert (vessel["gravity"], vessel["temperature_c"], vessel["interval_s"]) == (1.020, 19.0, 900)
    assert attention == []
    # The device's own page: its interval is still the one it sent.
    shown = client.get(f"/devices/{device.id}").json()
    assert shown["reported_interval_seconds"] == 900


def test_a_phone_a_little_ahead_of_the_server_has_not_typed_in_the_future(client, batch):
    created = client.post(
        f"/batches/{batch.id}/fermentation/readings",
        json={"timestamp": (datetime.now(UTC) + timedelta(minutes=3)).isoformat(), "gravity": 1.012},
    ).json()
    assert (created["in_future"], created["impossible"]) == (False, [])
    assert chart(client, batch)["gravity"] == [1.012]


def test_the_carbonation_is_not_worked_out_from_a_wrong_reading(client, db_session):
    batch_id, _ = kegged(client, db_session)
    before = estimate(client, batch_id)
    add_reading(db_session, batch_id, NOW + timedelta(days=4), temperature=20.0, pressure_bar=0.2)
    add_reading(db_session, batch_id, NOW - timedelta(hours=1), temperature=85.0)
    after = estimate(client, batch_id)
    for figure in ("conditions", "outcome", "settles_at_volumes"):
        assert after[figure] == before[figure]


@pytest.mark.parametrize("hours_ago, gravity, angle", [
    (1, 1.150, 88.0),   # lying flat, though 1.150 is a gravity
    (1, 8.5, 45.0),
    (-48, 1.012, 45.0),  # dated the day after tomorrow
])
def test_a_reading_that_does_not_count_is_no_recorded_gravity(
    client, db_session, batch, device, hours_ago, gravity, angle
):
    sent(db_session, device, hours_ago, gravity=gravity, angle=angle)
    assert "No gravity is recorded" in check(client, batch)["no_gravity_warning"]

    sent(db_session, device, 2, gravity=1.012)
    assert check(client, batch)["no_gravity_warning"] is None


def test_a_temperature_measured_out_of_the_beer_is_not_the_fermentation_s(client, db_session, batch, device):
    # Rinsed in water of 46 °C before the packaging (#436).
    for hours_ago in range(2, 100, 6):
        sent(db_session, device, hours_ago)
    sent(db_session, device, 0.5, temperature=46.0, angle=88.0)
    start = estimated_start(db_session, batch, "bottles", NOW, None)
    assert (start.temperature_c, start.temperature_source) == (19.0, "readings")
