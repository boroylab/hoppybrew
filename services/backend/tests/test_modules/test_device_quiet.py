"""A hydrometer on a batch that stops reporting is reported once per silence."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import requests

import Database.Models as models
from Database.Models.notifications import NotificationSettings
from Database.Models.users import Users, UserRole
from modules import device_quiet, ntfy_notify

NOW = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)


@pytest.fixture()
def post():
    with patch.object(
        ntfy_notify.requests, "post", return_value=SimpleNamespace(status_code=200)
    ) as mocked:
        yield mocked


@pytest.fixture()
def ntfy_on(db_session):
    row = NotificationSettings(
        user_id=None,
        enabled=True,
        server_url="https://ntfy.example.org",
        topic="hoppybrew",
        access_token="tk_x",
        app_url="https://brew.example.org",
    )
    db_session.add(row)
    db_session.commit()
    return row


def _device(db_session, batch_id, last_seen, interval=None, name="iSpindel 1"):
    device = models.Device(
        name=name, device_type="ispindel", batch_id=batch_id, last_seen_at=last_seen
    )
    db_session.add(device)
    db_session.commit()
    if interval is not None:
        db_session.add(
            models.FermentationReadings(
                batch_id=batch_id,
                device_id=device.id,
                timestamp=last_seen,
                gravity=1.050,
                source="device",
                raw={"interval": interval},
            )
        )
        db_session.commit()
    return device


def test_threshold_is_three_intervals_or_an_hour():
    assert device_quiet.quiet_after(900) == timedelta(minutes=45)
    assert device_quiet.quiet_after(None) == timedelta(minutes=60)
    assert device_quiet.quiet_after(60) == timedelta(minutes=10)  # floor


def test_a_device_reporting_on_time_is_left_alone(
    client, db_session, sample_batch, ntfy_on, post
):
    _device(db_session, sample_batch["id"], NOW - timedelta(minutes=40), interval=900)
    assert device_quiet.check_quiet_devices(db_session, NOW) == []
    post.assert_not_called()


def test_a_quiet_device_is_reported_once(
    client, db_session, sample_batch, ntfy_on, post
):
    device = _device(
        db_session, sample_batch["id"], NOW - timedelta(minutes=50), interval=900
    )

    first = device_quiet.check_quiet_devices(db_session, NOW)
    second = device_quiet.check_quiet_devices(db_session, NOW + timedelta(minutes=5))

    assert len(first) == 1 and second == []
    assert post.call_count == 1
    headers = post.call_args.kwargs["headers"]
    assert headers["Title"] == "iSpindel 1 stopped reporting"
    assert headers["Click"] == f"https://brew.example.org/batches/{sample_batch['id']}"
    assert "50 min" in post.call_args.kwargs["data"].decode()

    # It reports again, then goes quiet again: a new silence, a new message.
    device.last_seen_at = NOW + timedelta(minutes=10)
    db_session.commit()
    later = NOW + timedelta(minutes=30)
    assert device_quiet.check_quiet_devices(db_session, later) == []
    much_later = NOW + timedelta(minutes=80)
    assert len(device_quiet.check_quiet_devices(db_session, much_later)) == 1
    assert post.call_count == 2


def test_a_message_that_could_not_be_sent_is_tried_again(
    client, db_session, sample_batch, ntfy_on, post
):
    """The Wi-Fi that silenced the device silences the message too (#215)."""
    _device(db_session, sample_batch["id"], NOW - timedelta(minutes=50), interval=900)
    post.side_effect = ConnectionError
    assert device_quiet.check_quiet_devices(db_session, NOW) == []
    assert device_quiet.check_quiet_devices(db_session, NOW + timedelta(minutes=5)) == []
    assert ntfy_on.last_status == "error"

    post.side_effect = None
    assert len(device_quiet.check_quiet_devices(db_session, NOW + timedelta(minutes=10))) == 1
    assert device_quiet.check_quiet_devices(db_session, NOW + timedelta(minutes=15)) == []
    assert post.call_count == 3
    assert ntfy_on.last_status == "ok"


def test_a_slow_answer_does_not_ring_again(client, db_session, sample_batch, ntfy_on, post):
    """The server took the message and answered too late (#435)."""
    _device(db_session, sample_batch["id"], NOW - timedelta(minutes=50), interval=900)
    post.side_effect = requests.ReadTimeout
    for minutes in range(0, 60, 5):
        device_quiet.check_quiet_devices(db_session, NOW + timedelta(minutes=minutes))
    assert post.call_count == 1


def test_unknown_interval_waits_an_hour(
    client, db_session, sample_batch, ntfy_on, post
):
    _device(db_session, sample_batch["id"], NOW - timedelta(minutes=50))
    assert device_quiet.check_quiet_devices(db_session, NOW) == []
    later = NOW + timedelta(minutes=15)
    assert len(device_quiet.check_quiet_devices(db_session, later)) == 1


def test_nothing_without_ntfy(client, db_session, sample_batch, post):
    _device(db_session, sample_batch["id"], NOW - timedelta(hours=5), interval=900)
    assert device_quiet.check_quiet_devices(db_session, NOW) == []
    post.assert_not_called()


def test_event_toggle_off(client, db_session, sample_batch, ntfy_on, post):
    ntfy_on.events = {"device_quiet": False}
    db_session.commit()
    _device(db_session, sample_batch["id"], NOW - timedelta(hours=5), interval=900)
    assert device_quiet.check_quiet_devices(db_session, NOW) == []
    post.assert_not_called()


def test_finished_batches_and_unassigned_devices_are_ignored(
    client, db_session, sample_batch, ntfy_on, post
):
    _device(db_session, None, NOW - timedelta(hours=5), name="spare")
    batch = db_session.get(models.Batches, sample_batch["id"])
    batch.status = "complete"
    db_session.commit()
    _device(db_session, batch.id, NOW - timedelta(hours=5), interval=900)
    assert device_quiet.check_quiet_devices(db_session, NOW) == []
    post.assert_not_called()


def test_naive_timestamps_from_sqlite_are_utc(
    client, db_session, sample_batch, ntfy_on, post
):
    naive = (NOW - timedelta(hours=2)).replace(tzinfo=None)
    _device(db_session, sample_batch["id"], naive)
    assert len(device_quiet.check_quiet_devices(db_session, NOW)) == 1


def test_the_watch_is_not_started_under_testing():
    assert device_quiet.start_watch() is None


def test_a_reading_typed_for_its_fermenter_does_not_change_the_interval(
    client, db_session, sample_batch, ntfy_on, post
):
    """A pH filed under an hourly iSpindel made it late after one hour, not three."""
    device = _device(db_session, sample_batch["id"], NOW - timedelta(minutes=70), interval=3600)
    db_session.add(
        models.FermentationReadings(
            batch_id=sample_batch["id"], device_id=device.id, ph=4.4,
            timestamp=NOW - timedelta(minutes=30),
        )
    )
    db_session.commit()
    assert device_quiet.reported_interval(db_session, device.id) == 3600
    assert device_quiet.check_quiet_devices(db_session, NOW) == []


def test_an_account_that_was_closed_is_told_nothing(client, db_session, sample_batch, ntfy_on, post):
    """And not one that may only look: its page has no switch for this."""
    owner = Users(
        username="anna", email="anna@example.com", role=UserRole.brewer, is_active=False
    )
    db_session.add(owner)
    db_session.flush()
    ntfy_on.user_id = owner.id
    db_session.get(models.Batches, sample_batch["id"]).owner_id = owner.id
    db_session.commit()
    _device(db_session, sample_batch["id"], NOW - timedelta(hours=5), interval=900)

    assert device_quiet.check_quiet_devices(db_session, NOW) == []
    owner.is_active, owner.role = True, UserRole.viewer
    db_session.commit()
    assert device_quiet.check_quiet_devices(db_session, NOW) == []
    post.assert_not_called()

    owner.role = UserRole.brewer
    db_session.commit()
    assert len(device_quiet.check_quiet_devices(db_session, NOW)) == 1


def test_a_device_put_on_a_new_batch_waits_for_its_first_reading(
    client, db_session, sample_batch, ntfy_on, post
):
    """In a drawer for 30 days, then put on the beer being planned (#399)."""
    device = _device(db_session, None, NOW - timedelta(days=30))
    device.batch_id = sample_batch["id"]
    row = models.DeviceAssignment(
        device_id=device.id, batch_id=sample_batch["id"], assigned_at=NOW - timedelta(hours=3)
    )
    db_session.add(row)
    db_session.commit()

    assert device_quiet.check_quiet_devices(db_session, NOW) == []
    post.assert_not_called()
    assert client.get(f"/devices/{device.id}").json()["reported_here"] is False
    body = client.get("/dashboard/summary").json()
    assert [item for item in body["attention"] if item["device_id"]] == []
    assert (body["system"]["devices_assigned"], body["system"]["devices_reporting"]) == (1, 0)

    # Heard once in this batch, and then no more.
    device.last_seen_at = NOW - timedelta(hours=2)
    db_session.commit()
    assert client.get(f"/devices/{device.id}").json()["reported_here"] is True
    assert len(device_quiet.check_quiet_devices(db_session, NOW)) == 1


def test_a_server_that_was_off_does_not_blame_the_device(
    client, db_session, sample_batch, ntfy_on, post, monkeypatch
):
    """#455: three hours off, and the first check five minutes after the start."""
    _device(db_session, sample_batch["id"], NOW - timedelta(hours=3), interval=900)
    monkeypatch.setattr(device_quiet, "_listening_since", NOW - timedelta(minutes=5))
    assert device_quiet.check_quiet_devices(db_session, NOW) == []
    # Still nothing three intervals after the start: now it is the device.
    assert len(device_quiet.check_quiet_devices(db_session, NOW + timedelta(minutes=41))) == 1
