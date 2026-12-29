"""The carbonation estimate over the API, and what it is built from.

- ``GET /batches/{id}/conditioning/carbonation`` answers for a kegged and a
  bottled batch, says why when there is nothing to estimate, and always gives
  the target (the maths is in
  ``tests/test_modules/test_carbonation_estimate.py``);
- it starts at the moment the batch moved into conditioning, from the CO2
  fermentation left in the beer, and follows the readings typed in since:
  a hydrometer's readings and hidden ones are not the keg's;
- ``PUT /batches/{id}`` saves the brewer's own starting figure
  (``packaged_co2_volumes``), and null goes back to the estimate;
- ``GET /batches/{id}/fermentation/readings`` can be narrowed by ``source``
  and ``since``, which is how the conditioning page asks for its readings.

``0098`` itself is proved on PostgreSQL in
``tests/test_migrations/test_packaged_co2_volumes_0098_postgres.py``.
"""

from datetime import datetime, timedelta, timezone

import pytest

import Database.Models as models
from modules import carbonation_estimate as ce
from modules.brewing_calculations import (
    PSI_TO_BAR,
    calculate_carbonation,
    co2_volumes_from_pressure,
    residual_co2_volumes,
)

UTC = timezone.utc


def create_batch(client, status="fermenting", name="Estimate Recipe"):
    response = client.post(
        "/recipes",
        json={
            "name": name,
            "version": 1,
            "type": "Ale",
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
            "batch_name": f"{name} batch",
            "batch_number": 1,
            "batch_size": 20.0,
            "brewer": "Test Brewer",
            "brew_date": (datetime.now(UTC) - timedelta(days=30)).isoformat(),
            "status": status,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def add_reading(db_session, batch_id, when, source="manual", **values):
    reading = models.FermentationReadings(
        batch_id=batch_id, timestamp=when, source=source, **values
    )
    db_session.add(reading)
    db_session.commit()
    return reading.id


def kegged(client, db_session, days_ago=2.0, **record):
    """A batch kegged ``days_ago`` days ago at 3 C and 11 psi.

    Fermented at 19.5 C until the day before, with the packaging run -- the
    record and the move into conditioning -- dated back to then.
    """
    batch = create_batch(client)
    moved = datetime.now(UTC) - timedelta(days=days_ago)
    for hours_before in (60, 48, 36, 30):
        add_reading(
            db_session,
            batch["id"],
            moved - timedelta(hours=hours_before),
            source="device",
            gravity=1.012,
            temperature=19.5,
        )
    body = {
        "packaging_date": moved.date().isoformat(),
        "package_type": "keg",
        "carbonation_method": "forced",
        "target_co2_volumes": 2.5,
        "carb_pressure_psi": 11.0,
        "carb_temp_c": 3.0,
        **record,
    }
    response = client.post(f"/batches/{batch['id']}/package", json=body)
    assert response.status_code == 200, response.text
    db_session.query(models.BatchWorkflowHistory).filter(
        models.BatchWorkflowHistory.batch_id == batch["id"],
        models.BatchWorkflowHistory.to_status == "conditioning",
    ).update({"changed_at": moved})
    db_session.commit()
    return batch["id"], moved


def estimate(client, batch_id, **params):
    response = client.get(
        f"/batches/{batch_id}/conditioning/carbonation", params=params
    )
    assert response.status_code == 200, response.text
    return response.json()


def when(text):
    parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


# ---------------------------------------------------------------------------
# nothing to estimate from
# ---------------------------------------------------------------------------


def test_an_unknown_batch_is_a_404(client):
    assert client.get("/batches/999999/conditioning/carbonation").status_code == 404


def test_without_a_packaging_record_there_is_a_target_and_no_estimate(client):
    batch = create_batch(client, status="conditioning")
    body = estimate(client, batch["id"])

    assert body["available"] is False
    assert body["reason"] == "no_packaging_record"
    assert body["curve"] == [] and body["current_volumes"] is None
    # The keg's target all the same: 2.4 volumes at 3 C until told otherwise.
    target = body["target"]
    assert (target["volumes"], target["source"]) == (2.4, "default")
    assert target["temperature_c"] == 3.0
    assert target["pressure_psi"] == pytest.approx(
        calculate_carbonation(3.0, 2.4)["psi"], abs=0.01
    )
    assert target["pressure_bar"] == pytest.approx(
        target["pressure_psi"] * PSI_TO_BAR, abs=0.001
    )


def test_the_target_is_the_batch_s_then_the_request_s(client):
    batch = create_batch(client, status="conditioning")
    asked = estimate(client, batch["id"], target_co2_volumes=2.1)["target"]
    assert (asked["volumes"], asked["source"]) == (2.1, "request")

    client.put(
        f"/batches/{batch['id']}",
        json={"target_co2_volumes": 2.6, "conditioning_temp_c": 5.0},
    )
    saved = estimate(client, batch["id"], target_co2_volumes=2.1)["target"]
    assert (saved["volumes"], saved["source"]) == (2.6, "batch")
    assert saved["temperature_c"] == 5.0

    for refused in (0, 7, "lots"):
        response = client.get(
            f"/batches/{batch['id']}/conditioning/carbonation",
            params={"target_co2_volumes": refused},
        )
        assert response.status_code == 422, refused


def test_a_beer_packaged_still_is_not_estimated(client, db_session):
    batch_id, _ = kegged(client, db_session, carbonation_method="none")
    body = estimate(client, batch_id)
    assert body["available"] is False
    assert body["reason"] == "not_carbonated"
    assert body["target"] is None


# ---------------------------------------------------------------------------
# kegs
# ---------------------------------------------------------------------------


def test_a_kegged_batch_is_estimated_from_the_move_into_conditioning(
    client, db_session
):
    batch_id, moved = kegged(client, db_session, days_ago=2.0)
    body = estimate(client, batch_id)

    assert body["available"] is True and body["method"] == "keg"
    assert when(body["started_at"]) == moved

    # It starts with what the warm beer held: 19.5 C, no pressure known.
    start = body["start"]
    assert start["source"] == "estimate"
    assert start["temperature_c"] == 19.5
    assert (start["temperature_source"], start["pressure_source"]) == (
        "readings",
        "none",
    )
    warm = co2_volumes_from_pressure(0, 19.5)
    assert start["volumes"] == start["estimated_volumes"] == pytest.approx(
        warm, abs=0.001
    )

    # Two days at the recorded 3 C and 11 psi.
    settles = co2_volumes_from_pressure(11, 3)
    expected = settles + (warm - settles) * 2.718281828 ** (-2 / 3)
    assert body["current_volumes"] == pytest.approx(expected, abs=0.005)
    assert body["percent"] == pytest.approx(expected / 2.5 * 100, abs=0.3)
    assert body["settles_at_volumes"] == pytest.approx(settles, abs=0.001)
    assert body["outcome"] == "carbonating"
    assert body["time_constant_days"] == ce.KEG_TIME_CONSTANT_DAYS
    assert body["conditions"] == {
        "temperature_c": 3.0,
        "pressure_psi": 11.0,
        "pressure_bar": pytest.approx(11 * PSI_TO_BAR, abs=0.001),
        "source": "record",
    }
    assert body["target"]["source"] == "batch"

    # Ready about eight and a half days after kegging; the curve runs there.
    ready = when(body["ready_at"])
    assert timedelta(days=8) < ready - moved < timedelta(days=9)
    curve = body["curve"]
    assert when(curve[0]["time"]) == moved
    assert curve[0]["volumes"] == start["volumes"]
    assert abs(when(curve[-1]["time"]) - ready) < timedelta(seconds=1)
    assert curve[-1]["volumes"] == pytest.approx(2.4, abs=0.001)


# ---------------------------------------------------------------------------
# kegs listed one by one
# ---------------------------------------------------------------------------

UNEVEN = [
    {"size_l": 19.0, "volume_l": 19.0},
    {"size_l": 19.0, "volume_l": 19.0},
    {"label": "Third", "size_l": 19.0, "volume_l": 9.5},
]


def test_a_batch_that_does_not_list_its_kegs_has_no_per_keg_figures(
    client, db_session
):
    batch_id, _ = kegged(client, db_session, packaged_volume_l=9.5)
    body = estimate(client, batch_id)
    assert body["kegs"] == [] and body["curves"] == []
    # One total says nothing about how full any keg is: the full keg's pace.
    assert body["time_constant_days"] == ce.KEG_TIME_CONSTANT_DAYS


def test_each_keg_is_followed_at_its_own_pace(client, db_session):
    batch_id, moved = kegged(client, db_session, days_ago=2.0, kegs=UNEVEN)
    body = estimate(client, batch_id)

    # Two fill levels, so two curves: the slowest first.
    curves = body["curves"]
    assert [(c["time_constant_days"], c["kegs"]) for c in curves] == [
        (3.0, [1, 2]),
        (1.5, [3]),
    ]
    kegs = body["kegs"]
    assert [(k["position"], k["label"], k["size_l"], k["volume_l"]) for k in kegs] == [
        (1, None, 19.0, 19.0),
        (2, None, 19.0, 19.0),
        (3, "Third", 19.0, 9.5),
    ]
    assert [(k["curve"], k["time_constant_days"]) for k in kegs] == [
        (0, 3.0),
        (0, 3.0),
        (1, 1.5),
    ]

    # Everything but the pace is shared: start, equilibrium, target.
    warm = body["start"]["volumes"]
    settles = co2_volumes_from_pressure(11, 3)
    for keg in kegs:
        tau = keg["time_constant_days"]
        expected = settles + (warm - settles) * 2.718281828 ** (-2 / tau)
        assert keg["current_volumes"] == pytest.approx(expected, abs=0.005)
        assert keg["percent"] == pytest.approx(expected / 2.5 * 100, abs=0.3)
        assert keg["outcome"] == "carbonating"
    full, _, half = kegs
    assert half["current_volumes"] > full["current_volumes"]
    # Half the beer, half the wait.
    full_wait = when(full["ready_at"]) - moved
    half_wait = when(half["ready_at"]) - moved
    assert half_wait.total_seconds() == pytest.approx(
        full_wait.total_seconds() / 2, rel=0.001
    )

    # The fields the page already read are the slowest keg's: "ready" is
    # when every keg is.
    assert body["time_constant_days"] == 3.0
    assert body["current_volumes"] == full["current_volumes"]
    assert body["ready_at"] == full["ready_at"]
    assert body["curve"] == curves[0]["points"]
    # Both curves start together and are drawn to the same end.
    for curve in curves:
        points = curve["points"]
        assert when(points[0]["time"]) == moved
        assert points[0]["volumes"] == warm
        assert abs(when(points[-1]["time"]) - when(full["ready_at"])) < timedelta(
            seconds=1
        )
    assert curves[1]["points"][-1]["volumes"] > curves[0]["points"][-1]["volumes"]


def test_a_keg_ready_before_the_others_says_so(client, db_session):
    # Five days in: the half-full keg is there, the full ones are not.
    batch_id, _ = kegged(client, db_session, days_ago=5.0, kegs=UNEVEN)
    body = estimate(client, batch_id)
    assert [k["outcome"] for k in body["kegs"]] == [
        "carbonating",
        "carbonating",
        "ready",
    ]
    assert body["outcome"] == "carbonating"


def test_kegs_equally_full_share_one_curve(client, db_session):
    batch_id, _ = kegged(client, db_session, kegs=UNEVEN[:2])
    body = estimate(client, batch_id)
    assert len(body["curves"]) == 1
    assert body["curves"][0]["kegs"] == [1, 2]
    assert [k["curve"] for k in body["kegs"]] == [0, 0]


def test_a_keg_set_too_low_is_short_in_every_keg(client, db_session):
    batch_id, _ = kegged(client, db_session, carb_pressure_psi=6.0, kegs=UNEVEN)
    body = estimate(client, batch_id)
    assert body["outcome"] == "short" and body["ready_at"] is None
    assert {k["outcome"] for k in body["kegs"]} == {"short"}
    assert all(k["ready_at"] is None for k in body["kegs"])


def test_only_readings_typed_in_since_kegging_move_the_estimate(client, db_session):
    batch_id, moved = kegged(client, db_session, days_ago=2.0)
    untouched = estimate(client, batch_id)["current_volumes"]

    # A hydrometer still reporting, a hidden reading, and one from before.
    add_reading(db_session, batch_id, moved + timedelta(hours=1), source="device",
                temperature=18.0, pressure_bar=0.0)
    hidden = add_reading(db_session, batch_id, moved + timedelta(hours=2),
                         temperature=3.0, pressure_bar=3.0)
    db_session.get(models.FermentationReadings, hidden).excluded = True
    db_session.commit()
    add_reading(db_session, batch_id, moved - timedelta(hours=1),
                temperature=3.0, pressure_bar=3.0)
    assert estimate(client, batch_id)["current_volumes"] == pytest.approx(
        untouched, abs=0.002
    )

    # The regulator turned up a day ago: faster from there, and it says so.
    add_reading(db_session, batch_id, moved + timedelta(days=1),
                pressure_bar=30 * PSI_TO_BAR)
    body = estimate(client, batch_id)
    assert body["current_volumes"] > untouched + 0.2
    assert body["conditions"]["source"] == "reading"
    assert body["conditions"]["pressure_psi"] == pytest.approx(30, abs=0.01)
    # The temperature the reading left out is still the keg's 3 C.
    assert body["conditions"]["temperature_c"] == 3.0
    assert body["outcome"] == "over"
    assert body["settles_at_volumes"] > 2.8


def test_a_reading_from_the_morning_it_was_kegged_is_not_the_keg_s(client, db_session):
    # Kegged five days ago, and written down today (#364).
    batch = create_batch(client, name="Written Down Late")
    day = (datetime.now(UTC) - timedelta(days=5)).replace(hour=0, minute=0, second=0, microsecond=0)
    add_reading(db_session, batch["id"], day + timedelta(hours=8), temperature=20.0)
    add_reading(db_session, batch["id"], day + timedelta(hours=9), gravity=1.010, temperature=20.0)
    add_reading(db_session, batch["id"], day + timedelta(hours=10), temperature=21.0)
    for row in db_session.query(models.FermentationReadings).filter_by(batch_id=batch["id"]):
        row.created_at = datetime.now(UTC) - timedelta(hours=1)
    db_session.commit()
    body = {
        "packaging_date": day.date().isoformat(), "package_type": "keg",
        "carbonation_method": "forced", "target_co2_volumes": 2.5,
        "carb_pressure_psi": 11.0, "carb_temp_c": 3.0,
    }
    assert client.post(f"/batches/{batch['id']}/package", json=body).status_code == 200
    said = estimate(client, batch["id"])
    # 11 psi at 3 °C is 2.5 volumes; at the morning's 20 °C it would be 1.44.
    assert said["conditions"]["temperature_c"] == 3.0
    assert said["settles_at_volumes"] == pytest.approx(2.5, abs=0.02)
    assert said["outcome"] == "carbonating"
    # The fermenter's readings of that morning are how warm the beer was.
    assert said["start"]["temperature_c"] == 21.0
    # One taken in the keg that evening is the keg's.
    add_reading(db_session, batch["id"], day + timedelta(hours=20), temperature=6.0,
                created_at=datetime.now(UTC) + timedelta(minutes=1))
    assert estimate(client, batch["id"])["conditions"]["temperature_c"] == 6.0


@pytest.mark.parametrize("hours_utc, zone", [
    (14, None),  # 06:00 in Los Angeles
    (26, "America/Los_Angeles"),  # 18:00 there, the next day in UTC (#443)
    (-9, "Pacific/Auckland"),  # and 04:00 there, still the day before
])
def test_the_packaging_day_is_the_brewer_s(client, db_session, hours_utc, zone):
    batch = create_batch(client)
    day = (datetime.now(UTC) - timedelta(days=6)).replace(hour=0, minute=0, second=0, microsecond=0)
    add_reading(db_session, batch["id"], day + timedelta(hours=hours_utc), gravity=1.011, temperature=20.0)
    body = {
        "packaging_date": day.date().isoformat(), "package_type": "keg",
        "carbonation_method": "forced", "target_co2_volumes": 2.5,
        "carb_pressure_psi": 11.0, "carb_temp_c": 3.0,
    }
    assert client.post(f"/batches/{batch['id']}/package", json=body).status_code == 200
    said = estimate(client, batch["id"], **({"tz": zone} if zone else {}))
    assert (said["conditions"]["temperature_c"], said["conditions"]["source"]) == (3.0, "record")
    assert said["settles_at_volumes"] == pytest.approx(2.5, abs=0.02)
    assert said["start"]["temperature_c"] == 20.0
    # Conditioning starts after that reading.
    assert when(said["started_at"]) > day + timedelta(hours=hours_utc)


def test_a_keg_set_too_low_gets_no_ready_date(client, db_session):
    batch_id, _ = kegged(client, db_session, carb_pressure_psi=7.0)
    body = estimate(client, batch_id)
    assert body["outcome"] == "short"
    assert body["ready_at"] is None
    assert body["settles_at_volumes"] == pytest.approx(
        co2_volumes_from_pressure(7, 3), abs=0.001
    )


def test_without_a_recorded_pressure_the_keg_is_taken_to_be_at_the_target(
    client, db_session
):
    batch_id, _ = kegged(client, db_session, carb_pressure_psi=None)
    body = estimate(client, batch_id)
    assert body["conditions"]["source"] == "target"
    assert body["conditions"]["pressure_psi"] == body["target"]["pressure_psi"]
    assert body["settles_at_volumes"] == pytest.approx(2.5, abs=0.002)


def test_the_start_follows_the_fermentation_plan_s_pressure(client, db_session):
    batch = create_batch(client, name="Spunded Recipe")
    profile = client.post(
        "/fermentation-profiles",
        json={
            "name": "Under pressure (estimate test)",
            "is_pressurized": True,
            "is_template": False,
            "steps": [
                {"step_order": 1, "name": "Primary", "step_type": "primary",
                 "temperature": 19, "duration_days": 40, "ramp_days": 0,
                 "pressure_psi": 10},
            ],
        },
    )
    assert profile.status_code == 201, profile.text
    pitched = datetime.now(UTC) - timedelta(days=20)
    response = client.put(
        f"/batches/{batch['id']}",
        json={
            "fermentation_profile_id": profile.json()["id"],
            "fermentation_started_at": pitched.isoformat(),
        },
    )
    assert response.status_code == 200, response.text
    add_reading(db_session, batch["id"], datetime.now(UTC) - timedelta(hours=5),
                source="device", temperature=19.5)
    response = client.post(
        f"/batches/{batch['id']}/package",
        json={
            "packaging_date": datetime.now(UTC).date().isoformat(),
            "package_type": "keg",
            "carbonation_method": "forced",
            "carb_pressure_psi": 11.0,
            "carb_temp_c": 3.0,
        },
    )
    assert response.status_code == 200, response.text

    start = estimate(client, batch["id"])["start"]
    assert (start["pressure_psi"], start["pressure_source"]) == (10.0, "plan")
    assert start["volumes"] == pytest.approx(
        co2_volumes_from_pressure(10, 19.5), abs=0.001
    )


def test_the_brewer_s_own_starting_figure_replaces_the_estimate(client, db_session):
    batch_id, _ = kegged(client, db_session)
    estimated = estimate(client, batch_id)

    response = client.put(
        f"/batches/{batch_id}", json={"packaged_co2_volumes": 1.6}
    )
    assert response.status_code == 200, response.text
    assert response.json()["packaged_co2_volumes"] == 1.6
    assert client.get(f"/batches/{batch_id}").json()["packaged_co2_volumes"] == 1.6

    body = estimate(client, batch_id)
    assert (body["start"]["volumes"], body["start"]["source"]) == (1.6, "override")
    # The estimate it replaces is still told, for the page to show beside it.
    assert body["start"]["estimated_volumes"] == estimated["start"]["volumes"]
    assert body["current_volumes"] > estimated["current_volumes"]
    assert when(body["ready_at"]) < when(estimated["ready_at"])

    for refused in (-0.1, 6.5, "flat"):
        response = client.put(
            f"/batches/{batch_id}", json={"packaged_co2_volumes": refused}
        )
        assert response.status_code == 422, refused

    # Null clears it, and the estimate is used again.
    response = client.put(
        f"/batches/{batch_id}", json={"packaged_co2_volumes": None}
    )
    assert response.json()["packaged_co2_volumes"] is None
    assert estimate(client, batch_id)["start"]["source"] == "estimate"


def test_editing_the_packaging_record_keeps_the_starting_figure(client, db_session):
    batch_id, moved = kegged(client, db_session)
    client.put(f"/batches/{batch_id}", json={"packaged_co2_volumes": 1.6})
    response = client.post(
        f"/batches/{batch_id}/package",
        json={
            "packaging_date": moved.date().isoformat(),
            "package_type": "keg",
            "carbonation_method": "forced",
            "carb_pressure_psi": 12.0,
            "carb_temp_c": 3.0,
        },
    )
    assert response.status_code == 200, response.text
    assert client.get(f"/batches/{batch_id}").json()["packaged_co2_volumes"] == 1.6


def test_a_finished_batch_s_curve_stops_where_it_left_conditioning(
    client, db_session
):
    batch_id, moved = kegged(client, db_session, days_ago=20.0)
    response = client.put(f"/batches/{batch_id}/status", json={"status": "complete"})
    assert response.status_code == 200, response.text
    finished = moved + timedelta(days=12)
    db_session.query(models.BatchWorkflowHistory).filter(
        models.BatchWorkflowHistory.batch_id == batch_id,
        models.BatchWorkflowHistory.to_status == "complete",
    ).update({"changed_at": finished})
    db_session.commit()

    body = estimate(client, batch_id)
    assert when(body["as_of"]) == finished
    assert when(body["curve"][-1]["time"]) == finished
    assert body["outcome"] == "ready"


# ---------------------------------------------------------------------------
# bottles
# ---------------------------------------------------------------------------


def test_a_bottled_batch_rises_to_what_its_sugar_gives(client, db_session):
    batch = create_batch(client, name="Bottled Recipe")
    moved = datetime.now(UTC) - timedelta(days=5)
    response = client.post(
        f"/batches/{batch['id']}/package",
        json={
            "packaging_date": moved.date().isoformat(),
            "package_type": "bottles",
            "packaged_volume_l": 19.0,
            "carbonation_method": "priming",
            "target_co2_volumes": 2.3,
            "priming_sugar_type": "table",
            "priming_sugar_g": 110.0,
            "priming_temp_c": 18.0,
        },
    )
    assert response.status_code == 200, response.text
    db_session.query(models.BatchWorkflowHistory).filter(
        models.BatchWorkflowHistory.batch_id == batch["id"],
        models.BatchWorkflowHistory.to_status == "conditioning",
    ).update({"changed_at": moved})
    db_session.commit()
    client.put(f"/batches/{batch['id']}", json={"conditioning_temp_c": 20.0})

    body = estimate(client, batch["id"])
    assert body["method"] == "bottles"
    # No pressure anywhere; the range to keep them in instead.
    target = body["target"]
    assert target["pressure_psi"] is None and target["temperature_c"] is None
    assert target["temperature_range_c"] == [18.0, 22.0]
    assert body["conditions"]["pressure_psi"] is None
    assert body["conditions"]["temperature_c"] == 20.0

    # The packaging record's own two figures: what was left in the beer, and
    # what the 110 g bring it to.
    residual = residual_co2_volumes(18)
    settles = response.json()["co2_volumes"]
    start = body["start"]
    assert start["volumes"] == pytest.approx(residual, abs=0.001)
    assert (start["temperature_source"], start["temperature_c"]) == ("bottling", 18.0)
    expected = settles + (residual - settles) * 2.718281828 ** (-5 / 5)
    assert body["current_volumes"] == pytest.approx(expected, abs=0.005)
    assert body["settles_at_volumes"] == pytest.approx(settles, abs=0.001)
    assert body["time_constant_days"] == ce.BOTTLE_TIME_CONSTANT_DAYS
    assert body["outcome"] == "carbonating"

    # Moved to a cold cellar: the yeast stops, and there is no date.
    add_reading(db_session, batch["id"], moved + timedelta(days=4), temperature=8.0)
    cold = estimate(client, batch["id"])
    assert cold["outcome"] == "too_cold"
    assert cold["ready_at"] is None
    assert cold["current_volumes"] < body["current_volumes"]


def bottled(client, db_session, days_ago=5.0, name="Primed Recipe", **record):
    """A batch bottled ``days_ago`` days ago: 19 L, primed at 20 C for 2.4."""
    batch = create_batch(client, name=name)
    moved = datetime.now(UTC) - timedelta(days=days_ago)
    body = {
        "packaging_date": moved.date().isoformat(),
        "package_type": "bottles",
        "packaged_volume_l": 19.0,
        "carbonation_method": "priming",
        "target_co2_volumes": 2.4,
        "priming_sugar_type": "table",
        "priming_sugar_g": 111.0,
        "priming_temp_c": 20.0,
        **record,
    }
    response = client.post(f"/batches/{batch['id']}/package", json=body)
    assert response.status_code == 200, response.text
    db_session.query(models.BatchWorkflowHistory).filter(
        models.BatchWorkflowHistory.batch_id == batch["id"],
        models.BatchWorkflowHistory.to_status == "conditioning",
    ).update({"changed_at": moved})
    db_session.commit()
    return batch["id"], response.json()


def test_far_too_much_sugar_is_not_a_perfect_result(client, db_session):
    # #258: 300 g in 19 L comes to 5 volumes, whatever the target was.
    batch_id, packaged = bottled(
        client, db_session, days_ago=21, priming_sugar_g=300.0
    )
    body = estimate(client, batch_id)

    assert packaged["co2_volumes"] == pytest.approx(5.0, abs=0.01)
    # The record's own figure: one formula.
    assert body["settles_at_volumes"] == pytest.approx(
        packaged["co2_volumes"], abs=0.001
    )
    assert body["outcome"] == "over"
    assert body["ready_at"] is None
    assert body["current_volumes"] > 4.8
    # The curve passes the target and goes on to where the sugar takes it.
    assert body["curve"][-1]["volumes"] > 4.8
    assert "5.0 volumes" in body["warning"]

    # Finish changes nothing about the bottles (#365). Put away, they are gone.
    for status, warned in (("complete", True), ("archived", False)):
        assert client.put(f"/batches/{batch_id}/status", json={"status": status}).status_code == 200
        assert (estimate(client, batch_id)["warning"] is not None) is warned


def test_too_little_sugar_shows_as_too_little(client, db_session):
    batch_id, packaged = bottled(client, db_session, priming_sugar_g=60.0)
    body = estimate(client, batch_id)
    assert packaged["co2_volumes"] == pytest.approx(1.69, abs=0.01)
    assert body["settles_at_volumes"] == pytest.approx(1.69, abs=0.01)
    assert body["outcome"] == "short"
    assert body["ready_at"] is None and body["warning"] is None


def test_the_right_sugar_is_ready_in_about_two_weeks(client, db_session):
    batch_id, _ = bottled(client, db_session, days_ago=21)
    body = estimate(client, batch_id)
    assert body["outcome"] == "ready"
    assert body["warning"] is None


def test_a_lager_starts_from_how_warm_it_once_was(client, db_session):
    # 16 °C until 22 days before, 1 °C since: 0.98 volumes are left, not 1.65 (#369).
    batch = create_batch(client, name="Lagered Recipe")
    now = datetime.now(UTC)
    for days_ago, temperature in [(26, 16.0), (24, 16.0), (22, 16.0)] + [
        (days_ago, 1.0) for days_ago in range(20, 0, -3)
    ]:
        add_reading(db_session, batch["id"], now - timedelta(days=days_ago),
                    gravity=1.010, temperature=temperature)
    sheet = {
        "packaging_date": now.date().isoformat(),
        "package_type": "bottles",
        "packaged_volume_l": 19.0,
        "carbonation_method": "priming",
        "target_co2_volumes": 2.4,
        "priming_sugar_type": "table",
        "priming_sugar_g": 100.0,
    }
    # 100 g adds 1.38: 2.36, which is nothing to warn about.
    said = client.post(f"/batches/{batch['id']}/packaging-check", json=sheet).json()
    assert said["carbonation_warning"] is None
    # 60 g adds 0.83: 1.81, and too flat.
    sheet["priming_sugar_g"] = 60.0
    assert client.post(f"/batches/{batch['id']}/package", json=sheet).status_code == 200
    body = estimate(client, batch["id"])
    assert body["start"]["temperature_c"] == 16.0
    assert body["start"]["volumes"] == pytest.approx(0.98, abs=0.01)
    assert body["settles_at_volumes"] == pytest.approx(1.81, abs=0.01)
    assert body["outcome"] == "short"


def test_a_reading_from_the_cellar_leaves_what_the_bottles_reached(client, db_session):
    # What the box for their temperature advises for a move (#367).
    batch_id, _ = bottled(client, db_session, days_ago=21)
    assert client.put(f"/batches/{batch_id}", json={"conditioning_temp_c": 20}).status_code == 200
    before = estimate(client, batch_id)
    add_reading(db_session, batch_id, datetime.now(UTC) - timedelta(minutes=5), temperature=8.0)
    after = estimate(client, batch_id)
    assert before["outcome"] == after["outcome"] == "ready"
    assert after["current_volumes"] == pytest.approx(before["current_volumes"], abs=0.01)


def test_a_wheat_beer_on_target_still_needs_bottles_that_hold_it(client, db_session):
    # 4.0 volumes on purpose: on target, and more than ordinary bottles hold.
    batch_id, _ = bottled(
        client, db_session, target_co2_volumes=4.0, priming_sugar_g=227.0
    )
    body = estimate(client, batch_id)
    assert body["outcome"] == "carbonating"
    assert "4.0 volumes" in body["warning"]
    # A keg holds it.
    keg_id, _ = bottled(
        client,
        db_session,
        name="Primed Keg",
        package_type="keg",
        target_co2_volumes=4.0,
        priming_sugar_g=227.0,
    )
    assert estimate(client, keg_id)["warning"] is None


def test_the_brewer_s_own_start_gets_the_sugar_on_top(client, db_session):
    # Bottled from under pressure: 1.8 volumes were in the beer already.
    batch_id, packaged = bottled(client, db_session)
    client.put(f"/batches/{batch_id}", json={"packaged_co2_volumes": 1.8})
    body = estimate(client, batch_id)
    residual = residual_co2_volumes(20)
    assert body["settles_at_volumes"] == pytest.approx(
        1.8 + packaged["co2_volumes"] - residual, abs=0.002
    )
    assert body["outcome"] == "over"
    # The batch's own figure is the same one (#368): 1.8, and 111 g in 19 L adds 1.53.
    of_the_batch = client.get(f"/batches/{batch_id}").json()["co2_volumes"]
    assert of_the_batch == pytest.approx(body["settles_at_volumes"], abs=0.001)
    assert of_the_batch == pytest.approx(3.33, abs=0.03)


@pytest.mark.parametrize("warmest", [10.0, 14.0])
def test_how_warm_the_beer_was_is_not_where_its_bottles_stand(client, db_session, warmest):
    # A lager's 10 °C is the fermenter's: nobody said where the bottles are (#366).
    batch_id, _ = bottled(client, db_session, priming_temp_c=warmest, priming_sugar_g=95.0)
    body = estimate(client, batch_id)
    assert body["conditions"]["temperature_c"] == 20.0
    assert body["conditions"]["source"] == "default"
    assert body["time_constant_days"] == ce.BOTTLE_TIME_CONSTANT_DAYS
    assert body["outcome"] == "carbonating" and body["ready_at"] is not None


@pytest.mark.parametrize("typed, kept", [(None, None), (15.0, 15.0)])
def test_a_keg_s_temperature_does_not_stay_behind_with_the_bottles(
    client, db_session, typed, kept
):
    batch_id, moved = kegged(client, db_session)
    if typed is not None:
        # One recorded for this drink apart from the keg's stays.
        db_session.get(models.Batches, batch_id).conditioning_temp_c = typed
        db_session.commit()
    body = {
        "packaging_date": moved.date().isoformat(), "package_type": "bottles",
        "packaged_volume_l": 19.0, "carbonation_method": "priming", "target_co2_volumes": 2.4,
        "priming_sugar_type": "table", "priming_sugar_g": 111.0, "priming_temp_c": 20.0,
    }
    assert client.post(f"/batches/{batch_id}/package", json=body).status_code == 200
    assert client.get(f"/batches/{batch_id}").json()["conditioning_temp_c"] == kept
    said = estimate(client, batch_id)
    assert said["outcome"] == "carbonating"
    assert said["conditions"]["temperature_c"] == (kept or 20.0)


def test_without_the_beer_s_temperature_the_fermentation_s_is_used(client, db_session):
    batch_id, packaged = bottled(client, db_session, priming_temp_c=None)
    assert packaged["co2_volumes"] is None
    body = estimate(client, batch_id)
    # Nothing to go by but the assumed 20 C, which the answer says.
    assert body["start"]["temperature_source"] == "default"
    assert body["settles_at_volumes"] == pytest.approx(2.39, abs=0.01)


@pytest.mark.parametrize(
    "gap, missing",
    [
        ({"priming_sugar_g": None}, ["priming_sugar_g"]),
        ({"packaged_volume_l": None}, ["packaged_volume_l"]),
        ({"priming_sugar_type": None}, ["priming_sugar_type"]),
        (
            {"priming_sugar_g": None, "packaged_volume_l": None},
            ["priming_sugar_g", "packaged_volume_l"],
        ),
        # Bottled, and how it was carbonated never said.
        (
            {"carbonation_method": None, "priming_sugar_g": None},
            ["priming_sugar_g"],
        ),
    ],
)
def test_without_the_sugar_there_is_no_curve(client, db_session, gap, missing):
    batch_id, _ = bottled(client, db_session, **gap)
    body = estimate(client, batch_id)
    assert body["available"] is False
    assert (body["reason"], body["missing"]) == ("no_priming_sugar", missing)
    assert body["curve"] == [] and body["ready_at"] is None
    # The page still has its target line, and the range to keep them in once
    # it is known that sugar carbonates them.
    assert body["target"]["volumes"] == 2.4
    warm = [18.0, 22.0] if "carbonation_method" not in gap else None
    assert body["target"]["temperature_range_c"] == warm


def test_no_sugar_at_all_is_an_amount(client, db_session):
    batch_id, _ = bottled(client, db_session, priming_sugar_g=0.0)
    body = estimate(client, batch_id)
    assert body["available"] is True
    assert body["settles_at_volumes"] == body["start"]["volumes"]
    assert body["outcome"] == "short"


def test_beer_carbonated_before_it_was_bottled_has_no_priming_curve(client, db_session):
    batch_id, _ = bottled(
        client,
        db_session,
        carbonation_method="forced",
        priming_sugar_type=None,
        priming_sugar_g=None,
        priming_temp_c=None,
        carb_pressure_psi=11.0,
        carb_temp_c=3.0,
    )
    body = estimate(client, batch_id)
    assert (body["available"], body["reason"]) == (False, "carbonated_before_bottling")
    assert body["target"]["temperature_range_c"] is None


@pytest.mark.parametrize(
    "additive, followed",
    [("Potassium sorbate", False), ("Campden", True), (None, False)],
)
def test_a_stabilised_cider_does_not_rise_from_its_priming_sugar(
    client, db_session, additive, followed
):
    batch_id, _ = bottled(client, db_session)
    batch = db_session.get(models.Batches, batch_id)
    batch.recipe.beverage_type = batch.beverage_type = "cider"
    db_session.add(
        models.BatchStep(
            batch_id=batch_id,
            step_key="stabilise",
            done_at=datetime.now(UTC) - timedelta(days=7),
        )
    )
    db_session.commit()
    if additive:
        row = {
            "name": additive, "type": "Stabiliser", "use": "Stabilise", "time": 0,
            "amount": 3, "batch_size": 20, "batch_id": batch_id,
        }
        assert client.post("/inventory/miscs", json=row).status_code == 201
    db_session.expire_all()

    body = estimate(client, batch_id)
    assert body["available"] is followed
    if not followed:
        assert (body["reason"], body["curve"]) == ("stabilised", [])
        assert body["warning"] is None
    assert body["target"]["temperature_range_c"] == ([18.0, 22.0] if followed else None)
    # Nor does the batch claim the 2.4 volumes that sugar would have made (#368).
    co2_volumes = client.get(f"/batches/{batch_id}").json()["co2_volumes"]
    assert (co2_volumes is not None) is followed


@pytest.mark.parametrize("status", ["conditioning", "complete"])
@pytest.mark.parametrize("method", ["priming", "forced"])
def test_bottles_that_can_ferment_again_are_not_kept_warm(client, db_session, method, status):
    batch_id, _ = bottled(client, db_session, carbonation_method=method)
    batch = db_session.get(models.Batches, batch_id)
    batch.recipe.beverage_type = batch.beverage_type = "cider"
    batch.status = status
    db_session.commit()
    juice = {
        "name": "Apple juice", "type": "Juice", "stage": "Back-sweeten", "amount": 1,
        "amount_is_weight": False, "batch_size": 20, "batch_id": batch_id,
    }
    created = client.post("/inventory/fermentables", json=juice)
    assert created.status_code == 201, created.text
    db_session.expire_all()
    assert client.get(f"/batches/{batch_id}").json()["finishing"]["refermentation_risk"]

    body = estimate(client, batch_id)
    assert (body["available"], body["ready_at"]) == (False, None)
    assert body["target"]["temperature_range_c"] is None


@pytest.mark.parametrize("fg, left", [(1.020, True), (1.001, False)])
@pytest.mark.parametrize("method", ["priming", "none"])
def test_a_sweet_cider_with_campden_alone_is_not_kept_warm(client, db_session, method, fg, left):
    # 1.000 was expected; at 1.020 the yeast has sugar left to burst the bottles with (#337).
    batch_id, _ = bottled(client, db_session, carbonation_method=method, measured_fg=fg)
    batch = db_session.get(models.Batches, batch_id)
    batch.recipe.beverage_type = batch.beverage_type = "cider"
    batch.recipe.og, batch.recipe.fg = 1.050, 1.000
    db_session.add(
        models.BatchStep(batch_id=batch_id, step_key="stabilise", done_at=datetime.now(UTC))
    )
    db_session.commit()
    row = {
        "name": "Campden", "type": "Stabiliser", "use": "Stabilise", "time": 0,
        "amount": 3, "batch_size": 20, "batch_id": batch_id,
    }
    assert client.post("/inventory/miscs", json=row).status_code == 201
    db_session.expire_all()

    body = estimate(client, batch_id)
    if left:
        assert "1.020" in body["warning"] and "cold" in body["warning"]
        assert body["available"] is False and body["ready_at"] is None
        assert body["target"] is None or body["target"]["temperature_range_c"] is None
    else:
        assert body["warning"] is None
        assert body["available"] is (method == "priming")
    client.put(f"/batches/{batch_id}/status", json={"status": "complete"})
    assert (estimate(client, batch_id)["warning"] is not None) is left


def test_the_bottles_of_kegs_and_bottles_are_warned_about_too(client, db_session):
    """Forced CO2 is worked out for the kegs, but the bottles can burst (#337)."""
    batch_id, _ = bottled(
        client, db_session, package_type="both", carbonation_method="forced", measured_fg=1.020,
        priming_sugar_g=None, priming_sugar_type=None, carb_pressure_psi=11,
    )
    batch = db_session.get(models.Batches, batch_id)
    batch.recipe.beverage_type = batch.beverage_type = "cider"
    batch.recipe.og, batch.recipe.fg = 1.050, 1.000
    db_session.commit()

    body = estimate(client, batch_id)
    assert (body["available"], body["method"]) == (True, "keg")
    assert "1.020" in body["warning"] and "cold" in body["warning"]
    batch.package_type = "keg"
    db_session.commit()
    assert estimate(client, batch_id)["warning"] is None


# ---------------------------------------------------------------------------
# the readings list, narrowed
# ---------------------------------------------------------------------------


def test_the_readings_list_can_be_narrowed_by_source_and_time(client, db_session):
    batch = create_batch(client, name="Narrowed Recipe")
    base = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)
    device = add_reading(db_session, batch["id"], base, source="device",
                         gravity=1.012, temperature=19.0)
    early = add_reading(db_session, batch["id"], base + timedelta(days=1),
                        gravity=1.011)
    late = add_reading(db_session, batch["id"], base + timedelta(days=3),
                       temperature=3.0, pressure_bar=0.75)
    url = f"/batches/{batch['id']}/fermentation/readings"

    def ids(**params):
        response = client.get(url, params=params)
        assert response.status_code == 200, response.text
        return [r["id"] for r in response.json()]

    assert ids() == [device, early, late]
    assert ids(source="manual") == [early, late]
    assert ids(source="device") == [device]
    since = (base + timedelta(days=2)).isoformat()
    assert ids(since=since) == [late]
    assert ids(source="manual", since=(base + timedelta(days=1)).isoformat()) == [
        early,
        late,
    ]
    # A time without a zone is read as UTC.
    assert ids(since="2026-03-04T12:00:00") == [late]
    assert ids(since="2026-03-04T12:00:01") == []
    assert client.get(url, params={"source": "sensor"}).status_code == 422
