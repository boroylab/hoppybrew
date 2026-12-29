"""The one place that decides a batch's days (``modules/batch_dates``, #241)."""

from datetime import date, timedelta

import pytest

from modules.batch_dates import BatchFacts, Task, batch_days

TODAY = date(2026, 12, 26)
BREW_DAY = date(2026, 12, 20)
PROFILE = [
    {"step_order": 1, "name": "Primary", "step_type": "primary", "duration_days": 7},
    {"step_order": 2, "name": "Free rise", "step_type": "primary", "duration_days": 2, "ramp_days": 1},
    {"step_order": 3, "name": "Crash", "step_type": "cold_crash", "duration_days": 2, "ramp_days": 1},
]


def batch(status="fermenting", brew_date=BREW_DAY, **facts):
    return BatchFacts(1, status, brew_date=brew_date, **facts)


def milestone(kind, day, id=1, title=None, **over):
    return Task(id, 1, title or kind, day, is_milestone=True, milestone_type=kind, **over)


def dates(facts, *tasks, today=TODAY):
    return {
        (day.type if day.type != "task" else day.title): (day.date, day.estimated)
        for day in batch_days(facts, tasks, today).dates
    }


def phases(facts, *tasks, today=TODAY):
    return {
        p.key: (p.start, p.end, p.estimated, p.current)
        for p in batch_days(facts, tasks, today).phases
    }


def day(n):
    return BREW_DAY + timedelta(days=n)


@pytest.mark.parametrize("status", ["planning", "fermenting", "conditioning", "complete", "archived"])
def test_a_batch_nothing_more_is_known_of_has_its_brew_day_only(status):
    assert dates(batch(status)) == {"brew_day": (BREW_DAY, False)}


def test_the_profile_gives_the_cold_crash_and_the_packaging_as_estimates():
    assert dates(batch(profile_steps=PROFILE)) == {
        "brew_day": (BREW_DAY, False),
        "cold_crash": (day(10), True),
        "keg_day": (day(13), True),
    }


def test_the_profile_counts_from_the_pitch():
    facts = batch(profile_steps=PROFILE, fermentation_started=day(1))
    assert dates(facts)["cold_crash"] == (day(11), True)


def test_a_dry_hop_is_only_there_with_one_on_its_own_day():
    assert "dry_hop" not in dates(batch(profile_steps=PROFILE))
    # Three days in, and out at the cold crash on day 10.
    assert dates(batch(profile_steps=PROFILE, dry_hop_days=[3]))["dry_hop"] == (day(7), True)
    # Two of them, each on its own day.
    found = batch_days(batch(profile_steps=PROFILE, dry_hop_days=[2, 5, 2]), [], TODAY).dates
    assert [d.date for d in found if d.type == "dry_hop"] == [day(5), day(8)]
    # The profile's own step for it.
    step = {"step_order": 2, "name": "Dry hop", "step_type": "primary", "duration_days": 4}
    facts = batch(profile_steps=[PROFILE[0], step], dry_hop_days=[2])
    assert dates(facts)["dry_hop"] == (day(7), True)


def test_a_dry_hop_nobody_can_date_is_left_out():
    assert "dry_hop" not in dates(batch(dry_hop_days=[3]))
    assert "dry_hop" not in dates(batch(dry_hop_days=[None], profile_steps=PROFILE))


def test_the_recipe_says_how_long_it_ferments_where_there_is_no_profile():
    facts = batch(fermentation_days=14, dry_hop_days=[4])
    assert dates(facts) == {
        "brew_day": (BREW_DAY, False), "dry_hop": (day(10), True), "keg_day": (day(14), True),
    }


def test_the_batch_s_own_tasks_come_before_an_estimate():
    facts = batch(profile_steps=PROFILE, dry_hop_days=[3])
    found = dates(facts, milestone("dry_hop", day(8)), milestone("cold_crash", day(12), id=2),
                  milestone("keg_day", day(15), id=3))
    assert found == {
        "brew_day": (BREW_DAY, False), "dry_hop": (day(8), False),
        "cold_crash": (day(12), False), "keg_day": (day(15), False),
    }


def test_what_is_recorded_comes_before_the_tasks():
    facts = batch("conditioning", packaging_date=day(5), planned_packaging_date=day(3),
                  ready_to_drink_date=day(20))
    found = dates(facts, milestone("brew_day", day(-7)), milestone("keg_day", day(1), id=2),
                  milestone("ready", day(30), id=3))
    assert found == {
        "brew_day": (BREW_DAY, False), "keg_day": (day(5), False), "ready": (day(20), False),
    }
    planned = batch(planned_packaging_date=day(9))
    assert dates(planned, milestone("keg_day", day(1)))["keg_day"] == (day(9), False)


def test_a_second_milestone_and_a_plain_task_stay_tasks():
    facts = batch(packaging_date=None)
    found = dates(facts, milestone("keg_day", day(9), title="Kegs"),
                  milestone("keg_day", day(12), id=2, title="Bottles"), Task(3, 1, "Buy hoses", day(8)))
    assert found["keg_day"] == (day(9), False)
    assert found["Bottles"] == (day(12), False)
    assert found["Buy hoses"] == (day(8), False)


def test_a_packaged_batch_has_no_cold_crash_ahead():
    """Packaged on the 25th: no crash on the 30th, whoever planned it."""
    facts = batch("conditioning", packaging_date=day(5), profile_steps=PROFILE, dry_hop_days=[3])
    assert dates(facts, milestone("cold_crash", day(10))) == {
        "brew_day": (BREW_DAY, False), "keg_day": (day(5), False),
    }
    # One that was done, or that lies before the packaging, is what happened.
    assert "cold_crash" in dates(facts, milestone("cold_crash", day(3)))
    # Packaged earlier than planned: the plan said the days in between.
    assert "cold_crash" not in dates(facts, milestone("cold_crash", day(6)), today=day(9))


@pytest.mark.parametrize("status", ["complete", "archived"])
def test_a_finished_batch_has_nothing_to_come(status):
    facts = batch(status, packaging_date=day(3), ready_to_drink_date=day(30), profile_steps=PROFILE)
    found = dates(facts, Task(1, 1, "Label the bottles", day(8)), Task(2, 1, "Today", TODAY),
                  Task(3, 1, "Before", day(1)))
    assert found == {
        "brew_day": (BREW_DAY, False), "keg_day": (day(3), False), "Before": (day(1), False),
    }


def test_nothing_is_estimated_from_a_brew_day_that_passed_without_a_brew():
    facts = batch("planning", profile_steps=PROFILE, dry_hop_days=[3])
    assert dates(facts) == {"brew_day": (BREW_DAY, False)}
    assert "cold_crash" in dates(facts, today=BREW_DAY)


def test_a_beer_still_in_the_fermenter_was_not_packaged_when_the_profile_said():
    assert "keg_day" not in dates(batch(profile_steps=PROFILE), today=day(20))


# --- the timeline ---------------------------------------------------------------


def test_the_phases_follow_the_recorded_days():
    facts = batch("conditioning", packaging_date=day(5), ready_to_drink_date=day(26))
    assert phases(facts) == {
        "brew": (BREW_DAY, day(1), False, False),
        "fermentation": (BREW_DAY, day(5), False, False),
        "conditioning": (day(5), day(26), False, True),
        "ready": (day(26), day(27), False, False),
    }


def test_an_estimated_end_makes_the_phase_an_estimate():
    assert phases(batch(profile_steps=PROFILE)) == {
        "brew": (BREW_DAY, day(1), False, False),
        "fermentation": (BREW_DAY, day(10), True, True),
        "cold_crash": (day(10), day(13), True, False),
        "conditioning": (day(13), None, True, False),
    }


def test_a_phase_goes_on_while_its_end_is_not_known():
    assert phases(batch())["fermentation"] == (BREW_DAY, None, False, True)
    late = phases(batch(planned_packaging_date=day(4)))
    assert late["fermentation"] == (BREW_DAY, None, False, True)
    crashing = phases(batch(profile_steps=PROFILE), today=day(20))
    assert crashing["cold_crash"] == (day(10), None, True, True)
    assert not crashing["fermentation"][3]


def test_a_finished_batch_is_not_ready_next_month():
    facts = batch("complete", packaging_date=day(3), ready_to_drink_date=day(30))
    assert phases(facts) == {
        "brew": (BREW_DAY, day(1), False, False),
        "fermentation": (BREW_DAY, day(3), False, False),
        "conditioning": (day(3), None, False, False),
    }


def test_a_batch_with_only_a_brew_day_has_no_made_up_phases():
    assert list(phases(batch("planning"))) == ["brew"]
    assert list(phases(batch("archived"))) == ["brew"]


@pytest.mark.parametrize("status", ["conditioning", "complete"])
def test_the_phases_stay_in_order_for_a_brew_entered_afterwards(status):
    """Brewed on the 20th, packaged 5 days later, typed in weeks after that (#315)."""
    known = dict(conditioning_started=day(5), packaging_date=day(5))
    pressed = batch(status, fermentation_started=day(20), **known)
    corrected = batch(status, fermentation_started=day(1), **known)
    assert phases(pressed, today=day(20))["fermentation"][:2] == (BREW_DAY, day(5))
    assert phases(corrected, today=day(20))["fermentation"][:2] == (day(1), day(5))
    # Back in the fermenter the pitch is what it says, whatever was recorded before.
    again = batch("fermenting", fermentation_started=day(20), conditioning_started=day(5))
    assert phases(again, today=day(21))["fermentation"][0] == day(20)
