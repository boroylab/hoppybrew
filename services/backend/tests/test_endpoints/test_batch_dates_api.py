"""``GET /batch-dates`` and the dashboard's "Next up" read the same days (#241)."""

from datetime import date, datetime, timedelta, timezone

import Database.Models as models
from tests.test_endpoints.test_dashboard_summary import _batch, _profile

TODAY = date(2026, 12, 26)


def dated(client, batch, **params):
    response = client.get("/batch-dates", params={"today": TODAY.isoformat(), **params})
    assert response.status_code == 200, response.text
    return response.json()[str(batch.id)]


def test_the_profile_and_the_dry_hop_are_the_batch_s_own(client, db_session):
    # Four days, then a day's ramp and a day: out on the 31st.
    batch = _batch(
        db_session, "Hazy", "fermenting", datetime(2026, 12, 25),
        fermentation_profile_id=_profile(db_session).id,
    )
    db_session.add_all([
        models.InventoryHop(batch_id=batch.id, name="Mosaic", use="Dry Hop", time=2),
        models.InventoryHop(batch_id=batch.id, name="Magnum", use="Boil", time=60),
    ])
    db_session.commit()

    body = dated(client, batch)
    assert [(d["type"], d["date"], d["estimated"], d["task_id"]) for d in body["dates"]] == [
        ("brew_day", "2026-12-25", False, None),
        ("dry_hop", "2026-12-29", True, None),
        ("keg_day", "2026-12-31", True, None),
    ]
    assert body["phases"][1] == {
        "key": "fermentation", "start": "2026-12-25", "end": "2026-12-31",
        "estimated": True, "current": True,
    }

    summary = client.get("/dashboard/summary", params={"today": TODAY.isoformat()}).json()
    assert [(u["title"], u["date"], u["estimated"], u["task_id"]) for u in summary["upcoming"]] == [
        ("Dry Hop", "2026-12-29", True, None), ("Package / Keg", "2026-12-31", True, None),
    ]


def test_a_brew_day_is_the_brewer_s_day(client, db_session):
    batch = _batch(
        db_session, "Late", "planning", datetime(2026, 12, 29, 2, 0, tzinfo=timezone.utc)
    )
    assert dated(client, batch, tz="America/New_York")["dates"][0]["date"] == "2026-12-28"
    assert dated(client, batch, tz="Europe/Bratislava")["dates"][0]["date"] == "2026-12-29"


def test_a_task_left_behind_goes_by_the_batch_s_brew_date_on_the_dashboard(client, db_session):
    batch = _batch(db_session, "Moved", "planning", datetime(2027, 1, 5))
    db_session.add(models.BatchTask(
        batch_id=batch.id, title="Brew Day", is_milestone=True, milestone_type="brew_day",
        scheduled_date=TODAY - timedelta(days=1),
    ))
    db_session.commit()

    summary = client.get("/dashboard/summary", params={"today": TODAY.isoformat()}).json()
    assert [(u["title"], u["date"]) for u in summary["upcoming"]] == [("Brew Day", "2027-01-05")]
    assert not [i for i in summary["attention"] if i["kind"].startswith("task_")]


def test_the_yeast_went_in_on_the_brewer_s_day_at_midnight_utc_too(client, db_session):
    """Seven in the evening of the 24th in New York (#315)."""
    batch = _batch(
        db_session, "Evening", "fermenting", datetime(2026, 12, 24),
        fermentation_started_at=datetime(2026, 12, 25, 0, 0, tzinfo=timezone.utc),
    )

    def started(tz):
        phases = dated(client, batch, tz=tz)["phases"]
        return next(p["start"] for p in phases if p["key"] == "fermentation")

    assert started("America/New_York") == "2026-12-24"
    assert started("Europe/Bratislava") == "2026-12-25"


# --- a new day for a task is the batch's own date (#393) -----------------------


def _milestone(db, batch, milestone_type, day, title="Task"):
    task = models.BatchTask(
        batch_id=batch.id, title=title, is_milestone=True, milestone_type=milestone_type,
        scheduled_date=day,
    )
    db.add(task)
    db.commit()
    return task


def _move(client, batch, task, day, tz="Europe/Bratislava"):
    return client.patch(
        f"/batches/{batch.id}/tasks/{task.id}", params={"tz": tz},
        json={"title": task.title, "scheduled_date": day},
    )


def _day_of(client, batch, kind, **params):
    return next(d["date"] for d in dated(client, batch, **params)["dates"] if d["type"] == kind)


def test_a_new_day_for_brew_day_is_the_brew_date_everywhere(client, db_session):
    batch = _batch(db_session, "Planned", "planning", datetime(2026, 12, 30, tzinfo=timezone.utc))
    task = _milestone(db_session, batch, "brew_day", date(2026, 12, 30))

    assert _move(client, batch, task, "2027-01-08").status_code == 200

    assert client.get(f"/batches/{batch.id}").json()["brew_date"].startswith("2027-01-08T00:00:00")
    assert _day_of(client, batch, "brew_day") == "2027-01-08"
    summary = client.get("/dashboard/summary", params={"today": TODAY.isoformat()}).json()
    assert [u["date"] for u in summary["upcoming"]] == ["2027-01-08"]


def test_a_planned_hour_of_the_brew_day_stays(client, db_session):
    """Nine in the morning in New York, before and after."""
    batch = _batch(db_session, "Hour", "planning", datetime(2026, 12, 30, 14, 0, tzinfo=timezone.utc))
    task = _milestone(db_session, batch, "brew_day", date(2026, 12, 30))

    assert _move(client, batch, task, "2027-01-08", tz="America/New_York").status_code == 200

    db_session.refresh(batch)
    moved = batch.brew_date
    assert (moved if moved.tzinfo else moved.replace(tzinfo=timezone.utc)) == datetime(
        2027, 1, 8, 14, 0, tzinfo=timezone.utc
    )


def test_a_brew_that_happened_keeps_its_day(client, db_session):
    batch = _batch(db_session, "Brewed", "fermenting", datetime(2026, 12, 20, tzinfo=timezone.utc))
    task = _milestone(db_session, batch, "brew_day", date(2026, 12, 18))

    refused = _move(client, batch, task, "2027-01-08")

    assert refused.status_code == 409
    db_session.expire_all()
    assert task.scheduled_date == date(2026, 12, 18)
    # To the day it was brewed on is what the batch page offers after that day changed.
    assert _move(client, batch, task, "2026-12-20").status_code == 200
    # And a new name for it is no new day.
    assert client.patch(
        f"/batches/{batch.id}/tasks/{task.id}", json={"title": "Brewed", "scheduled_date": "2026-12-20"}
    ).status_code == 200


def test_a_new_keg_day_is_the_planned_one_until_it_is_packaged(client, db_session):
    batch = _batch(
        db_session, "Keg", "fermenting", datetime(2026, 12, 20, tzinfo=timezone.utc),
        planned_packaging_date=date(2027, 1, 20),
    )
    task = _milestone(db_session, batch, "keg_day", date(2027, 1, 20))

    assert _move(client, batch, task, "2027-01-06").status_code == 200
    db_session.expire_all()
    assert batch.planned_packaging_date == date(2027, 1, 6)
    assert _day_of(client, batch, "keg_day") == "2027-01-06"

    batch.packaging_date, batch.status = date(2027, 1, 6), "conditioning"
    db_session.commit()
    assert _move(client, batch, task, "2027-01-09").status_code == 409


def test_a_new_day_for_ready_to_drink(client, db_session):
    batch = _batch(
        db_session, "Ready", "conditioning", datetime(2026, 12, 1, tzinfo=timezone.utc),
        packaging_date=date(2026, 12, 20), ready_to_drink_date=date(2027, 1, 5),
    )
    task = _milestone(db_session, batch, "ready", date(2027, 1, 5))
    second = _milestone(db_session, batch, "ready", date(2027, 2, 1), "The strong ones")

    assert _move(client, batch, task, "2027-01-15").status_code == 200
    assert _move(client, batch, second, "2027-03-01").status_code == 200

    db_session.expire_all()
    assert batch.ready_to_drink_date == date(2027, 1, 15)
    assert _day_of(client, batch, "ready") == "2027-01-15"


def test_a_packaging_taken_back_announces_nothing(client, db_session):
    """#411: moved back to fermentation, its record and its dates are kept."""
    batch = _batch(
        db_session, "Back", "fermenting", datetime(2026, 12, 1, tzinfo=timezone.utc),
        planned_packaging_date=date(2026, 12, 18), conditioning_start_date=date(2026, 12, 20),
        packaging_date=date(2026, 12, 20), ready_to_drink_date=date(2027, 1, 5),
    )
    kegged = _milestone(db_session, batch, "keg_day", date(2026, 12, 20), "Kegging Day")
    ready = _milestone(db_session, batch, "ready", date(2027, 1, 5), "Ready to Drink")

    def seen():
        found = dated(client, batch)
        summary = client.get("/dashboard/summary", params={"today": "2027-01-05"}).json()
        return (
            [(d["type"], d["date"]) for d in found["dates"]],
            [p["key"] for p in found["phases"]],
            [u["title"] for u in summary["upcoming"]],
            [a["title"] for a in summary["attention"] if a["kind"].startswith("task")],
            summary["figures"]["next_ready"],
        )

    nothing = ([("brew_day", "2026-12-01")], ["brew", "fermentation"], [], [], None)
    assert seen() == nothing
    batch.status = "planning"
    db_session.commit()
    assert seen()[0] == nothing[0] and seen()[2:] == nothing[2:]

    # A new day for it is a plan again, and the record is left alone.
    batch.status = "fermenting"
    db_session.commit()
    assert _move(client, batch, kegged, "2027-01-08").status_code == 200
    assert _move(client, batch, ready, "2027-01-22").status_code == 200
    assert seen()[0] == [
        ("brew_day", "2026-12-01"), ("keg_day", "2027-01-08"), ("ready", "2027-01-22"),
    ]
    db_session.expire_all()
    assert (batch.packaging_date, batch.ready_to_drink_date) == (date(2026, 12, 20), date(2027, 1, 5))

    # Packaged again, the record counts.
    batch.status = "conditioning"
    db_session.commit()
    assert ("ready", "2027-01-05") in seen()[0]


def test_a_cider_has_a_must_day_on_the_dashboard(client, db_session):
    batch = _batch(db_session, "Orchard", "planning", datetime(2026, 12, 30, tzinfo=timezone.utc))
    batch.beverage_type = "cider"
    _batch(db_session, "Pale", "planning", datetime(2026, 12, 31, tzinfo=timezone.utc))
    db_session.commit()
    summary = client.get("/dashboard/summary", params={"today": TODAY.isoformat()}).json()
    assert [u["title"] for u in summary["upcoming"]] == ["Must day", "Brew Day"]
