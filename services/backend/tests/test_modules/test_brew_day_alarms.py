"""The server sends the brew-day alarms itself: on time, and once (#213)."""

import json
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import requests
from sqlalchemy import text

import Database.Models as models
from Database.Models.notifications import NotificationLog, NotificationSettings
from Database.Models.users import Users, UserRole
from Database.timestamps import utc_now
from modules import brew_day_alarms, ntfy_notify
from utils.spa import said_in

FIXTURE = Path(__file__).resolve().parent.parent / "fixtures" / "brew_day_alarms_contract.json"
CONTRACT = json.loads(FIXTURE.read_text("utf-8"))["cases"]


@pytest.mark.parametrize("case", CONTRACT, ids=lambda case: case["name"])
def test_the_same_alarms_as_the_page(case):
    if case["timer"] == "mash":
        steps = [SimpleNamespace(**step) for step in case["steps"]]
        alarms = brew_day_alarms.mash_alarms(steps, case["heat_profile"], case["state"])
    else:
        hops = [SimpleNamespace(**hop) for hop in case["hops"]]
        miscs = [
            # The page is given the unit; here it is read from the two fields that say it.
            SimpleNamespace(
                display_amount=f"{misc['amount']} {misc['unit']}", amount_is_weight=None, **misc
            )
            for misc in case["miscs"]
        ]
        alarms = brew_day_alarms.boil_alarms(case["boil_time"], hops, miscs)
    assert [
        {
            "key": alarm.key,
            "after": alarm.after_min,
            "title": said_in("en", alarm.title, alarm.title_params),
            "body": said_in("en", alarm.body, alarm.body_params),
        }
        for alarm in alarms
    ] == case["alarms"]


# --- sending ------------------------------------------------------------------


@pytest.fixture(autouse=True)
def nothing_to_retry():
    brew_day_alarms._retry_at.clear()
    yield
    brew_day_alarms._retry_at.clear()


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
        app_url="https://brew.example.org",
    )
    db_session.add(row)
    db_session.commit()
    return row


START = utc_now().replace(microsecond=0)
RUN = START.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _at(minutes: float) -> datetime:
    return START + timedelta(minutes=minutes)


@pytest.fixture()
def boiling(client, db_session, sample_batch):
    """A 60-minute boil with one hop at 10 minutes, started at START."""
    batch = db_session.get(models.Batches, sample_batch["id"])
    batch.recipe.boil_time = 60
    batch.inventory_miscs = []
    batch.inventory_hops = [models.InventoryHop(name="Late hop", amount=30, use="Boil", time=10)]
    batch.brew_day_state = {"boilStartedAt": RUN}
    db_session.commit()
    return batch


def _titles(post):
    return [call.kwargs["headers"]["Title"] for call in post.call_args_list]


def test_every_alarm_comes_once_with_no_page_open(db_session, boiling, ntfy_on, post):
    for second in range(0, 70 * 60, 30):
        brew_day_alarms.send_due_alarms(db_session, START + timedelta(seconds=second))
    assert _titles(post) == ["Add Late hop", "Boil complete"]
    call = post.call_args_list[0]
    assert call.kwargs["data"].decode() == f"30 g, at 10 min remaining.\n{boiling.batch_name}"
    assert call.kwargs["headers"]["Click"] == f"https://brew.example.org/batches/{boiling.id}"


def test_not_before_its_time(db_session, boiling, ntfy_on, post):
    assert brew_day_alarms.send_due_alarms(db_session, _at(49.9)) == []
    post.assert_not_called()


def test_an_account_that_was_closed_hears_nothing(db_session, boiling, ntfy_on, post):
    owner = Users(
        username="anna", email="anna@example.com", role=UserRole.brewer, is_active=False
    )
    db_session.add(owner)
    db_session.flush()
    ntfy_on.user_id = boiling.owner_id = owner.id
    db_session.commit()
    assert brew_day_alarms.send_due_alarms(db_session, _at(50)) == []
    post.assert_not_called()
    owner.is_active = True
    db_session.commit()
    assert len(brew_day_alarms.send_due_alarms(db_session, _at(50))) == 1


@pytest.mark.parametrize("first", ["page", "server"])
def test_not_twice_when_the_page_is_awake_too(client, db_session, boiling, ntfy_on, post, first):
    hop = boiling.inventory_hops[0]
    alarm = {"key": f"boil:hop-{hop.id}", "title": "Add Late hop", "body": "30 g", "run": RUN}
    url = f"/batches/{boiling.id}/notifications/alarm"
    if first == "page":
        assert client.post(url, json=alarm).json()["sent"] is True
    brew_day_alarms.send_due_alarms(db_session, _at(50))
    if first == "server":
        assert client.post(url, json=alarm).json()["detail"] == "duplicate"
    assert post.call_count == 1


def test_an_addition_that_is_ticked_is_not_asked_for(client, db_session, boiling, ntfy_on, post):
    """Ticked on time without a connection, and heard of twelve minutes later (#429)."""
    key = f"hop-{boiling.inventory_hops[0].id}"
    boiling.brew_day_state = {"boilStartedAt": RUN, "boilAdditionsDone": {key: True}}
    db_session.commit()
    assert brew_day_alarms.send_due_alarms(db_session, _at(58)) == []
    # Nor by a page elsewhere that does not know of the tick yet.
    answer = client.post(
        f"/batches/{boiling.id}/notifications/alarm",
        json={"key": f"boil:{key}", "title": "Add Late hop", "run": RUN},
    )
    assert answer.json() == {"sent": False, "detail": "ticked"}
    post.assert_not_called()
    # Ticked by mistake: it is asked for after all.
    boiling.brew_day_state = {"boilStartedAt": RUN, "boilAdditionsDone": {key: False}}
    db_session.commit()
    assert len(brew_day_alarms.send_due_alarms(db_session, _at(58.5))) == 1


def test_after_a_restart_what_was_missed_is_sent_and_says_how_late(
    db_session, boiling, ntfy_on, post
):
    # The server was away from minute 45 to minute 57.
    brew_day_alarms.send_due_alarms(db_session, _at(45))
    brew_day_alarms.send_due_alarms(db_session, _at(57))
    assert _titles(post) == ["Add Late hop"]
    assert "This was due 7 min ago." in post.call_args.kwargs["data"].decode()


def test_what_nobody_can_use_any_more_is_not_sent(db_session, boiling, ntfy_on, post):
    assert brew_day_alarms.send_due_alarms(db_session, _at(120)) == []
    post.assert_not_called()


def test_a_message_that_did_not_get_out_is_tried_again(db_session, boiling, ntfy_on, post):
    good = post.return_value
    post.side_effect = requests.ConnectionError("no way out")
    brew_day_alarms.send_due_alarms(db_session, _at(50))
    brew_day_alarms.send_due_alarms(db_session, _at(50.2))
    assert post.call_count == 1  # not every ten seconds
    post.side_effect = None
    post.return_value = good
    assert len(brew_day_alarms.send_due_alarms(db_session, _at(51.5))) == 1
    assert brew_day_alarms.send_due_alarms(db_session, _at(53)) == []


def test_one_that_may_have_arrived_is_not(db_session, boiling, ntfy_on, post):
    post.side_effect = requests.ReadTimeout("no answer")
    brew_day_alarms.send_due_alarms(db_session, _at(50))
    brew_day_alarms.send_due_alarms(db_session, _at(55))
    assert post.call_count == 1


def test_what_the_page_could_not_pass_on_the_server_sends(
    client, db_session, boiling, ntfy_on, post
):
    good = post.return_value
    hop = boiling.inventory_hops[0]
    post.side_effect = requests.ConnectionError("no way out")
    answer = client.post(
        f"/batches/{boiling.id}/notifications/alarm",
        json={"key": f"boil:hop-{hop.id}", "title": "Add Late hop", "run": RUN},
    )
    assert answer.json() == {"sent": False, "detail": "ConnectionError"}
    post.side_effect = None
    post.return_value = good
    assert len(brew_day_alarms.send_due_alarms(db_session, _at(50))) == 1


def test_a_reset_timer_says_nothing_and_a_new_start_is_a_new_run(
    db_session, boiling, ntfy_on, post
):
    brew_day_alarms.send_due_alarms(db_session, _at(50))
    boiling.brew_day_state = {}
    db_session.commit()
    assert brew_day_alarms.send_due_alarms(db_session, _at(60)) == []
    again = _at(65).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    boiling.brew_day_state = {"boilStartedAt": again}
    db_session.commit()
    assert len(brew_day_alarms.send_due_alarms(db_session, _at(115))) == 1


def test_a_switched_off_event_and_a_finished_batch_say_nothing(
    db_session, boiling, ntfy_on, post
):
    ntfy_on.events = {ntfy_notify.BOIL_ADDITION: False}
    db_session.commit()
    brew_day_alarms.send_due_alarms(db_session, _at(50))
    boiling.status = "complete"
    db_session.commit()
    brew_day_alarms.send_due_alarms(db_session, _at(60))
    post.assert_not_called()


@pytest.mark.parametrize("status, told", [
    ("planning", 1), ("brewing", 1), ("fermenting", 0), ("conditioning", 0), ("complete", 0),
])
def test_a_boil_cut_short_is_not_called_complete_later(
    db_session, boiling, ntfy_on, post, status, told
):
    brew_day_alarms.send_due_alarms(db_session, _at(50))
    boiling.status = status
    db_session.commit()
    assert len(brew_day_alarms.send_due_alarms(db_session, _at(60))) == told


def test_the_mash_uses_the_ramps_the_equipment_learned(db_session, boiling, ntfy_on, post):
    profile = models.MashProfiles(name="Two steps")
    equipment = models.EquipmentProfiles(
        name="Pot", heat_profile={"ramps": {"66": {"avgMin": 15, "n": 1}}}
    )
    db_session.add_all([profile, equipment])
    db_session.flush()
    db_session.add_all([
        models.MashStep(mash_id=profile.id, step_temp=52, step_time=10, ramp_time=0),
        models.MashStep(mash_id=profile.id, step_temp=66, step_time=50, ramp_time=5),
    ])
    boiling.mash_profile_id = profile.id
    boiling.equipment_id = equipment.id
    boiling.brew_day_state = {"mashStartedAt": RUN}
    db_session.commit()
    brew_day_alarms.send_due_alarms(db_session, _at(29))
    post.assert_not_called()
    brew_day_alarms.send_due_alarms(db_session, _at(30))  # 10 + 15 + 50 - 45
    assert _titles(post) == ["Start heating sparge water"]
    # The wort boils: nobody is told to mash out.
    boiling.brew_day_state = {"mashStartedAt": RUN, "boilStartedAt": _at(59).isoformat()}
    db_session.commit()
    brew_day_alarms.send_due_alarms(db_session, _at(60))
    assert len(_titles(post)) == 1


def test_the_mash_is_counted_in_the_order_the_page_shows(db_session, boiling):
    """PostgreSQL gives a changed row last; here SQLite is told to turn unordered rows round (#356)."""
    profile = models.MashProfiles(name="Three steps", steps=[
        models.MashStep(step_temp=52, step_time=15),
        models.MashStep(step_temp=67, step_time=60),
        models.MashStep(step_temp=78, step_time=10, ramp_time=0),
    ])
    db_session.add(profile)
    db_session.flush()
    boiling.mash_profile_id = profile.id
    boiling.brew_day_state = {"mashStartedAt": RUN}
    db_session.commit()
    db_session.execute(text("PRAGMA reverse_unordered_selects = 1"))
    try:
        _, alarms = brew_day_alarms.running_alarms(db_session, boiling)
    finally:
        db_session.execute(text("PRAGMA reverse_unordered_selects = 0"))
    # 15 + 15 of heating + 60 + 10, and 45 before it. Turned round it is 111.
    assert [(alarm.key, alarm.after_min) for alarm in alarms] == [("mash:sparge-heat", 55), ("mash:complete", 100)]


def test_a_missing_amount_is_said_in_the_brewers_language(db_session, boiling, ntfy_on, post):
    boiling.inventory_hops[0].amount = None
    boiling.brew_day_state = {"boilStartedAt": RUN, "alarmLanguage": "sk"}
    db_session.commit()
    brew_day_alarms.send_due_alarms(db_session, _at(50))
    assert "bez množstva" in post.call_args.kwargs["data"].decode()


@pytest.mark.parametrize(
    "language, shown",
    [("sk", ["6,5 ml", "1 ks", "1,5 ks", "45"]), (None, ["6.5 ml", "1 item", "1.5 items", "45"])],
)
def test_a_figure_is_written_as_the_page_writes_it(language, shown):
    figures = ("6.5 ml", "1 item", "1.5 items", "45")
    assert [brew_day_alarms._figure(language, figure) for figure in figures] == shown


def test_in_the_language_the_timer_was_started_in(db_session, boiling, ntfy_on, post):
    boiling.brew_day_state = {"boilStartedAt": RUN, "alarmLanguage": "sk"}
    db_session.commit()
    brew_day_alarms.send_due_alarms(db_session, _at(63))
    words = json.loads(
        (Path(__file__).resolve().parents[3] / "nuxt3-shadcn/public/locales/sk.json").read_text("utf-8")
    )
    said = post.call_args.kwargs["data"].decode()
    assert words["{0} min reached — flame out."].replace("{0}", "60") in said
    assert words[brew_day_alarms.LATE].replace("{0}", "3") in said


@pytest.mark.parametrize("language", [None, "en", "xx", "../../etc", 5])
def test_an_unknown_language_is_english(language):
    assert said_in(language, "Add {0}", ("Hop",)) == "Add Hop"


def test_a_failed_pass_leaves_the_log_as_it_was(db_session, boiling, ntfy_on, post):
    post.side_effect = OSError("boom")
    brew_day_alarms.send_due_alarms(db_session, _at(50))
    assert db_session.query(NotificationLog).count() == 0
