"""Merging a save with what is stored by now (``modules/field_merge.py``)."""

import pytest

from modules.field_merge import merge_document, merge_fields, same_value


@pytest.mark.parametrize(
    "stored, sent, base, written, conflict",
    [
        (5.3, 5.4, 5.3, True, False),    # only here
        (5.4, 5.3, 5.3, False, False),   # only there: sent is what was loaded
        (5.4, 5.4, 5.3, True, False),    # the same on both
        (5.4, 5.5, 5.3, False, True),    # each its own
        (5.4, None, 5.3, False, True),   # cleared here, changed there
        (None, 5.5, "", True, False),    # nothing is nothing
        (0, 5, None, False, True),       # 0 is a reading
    ],
)
def test_one_field(stored, sent, base, written, conflict):
    changes, conflicts = merge_fields({"ph": stored}, {"ph": sent}, {"ph": base})
    assert ("ph" in changes, "ph" in conflicts) == (written, conflict)


def test_a_field_the_page_says_nothing_about_goes_in():
    assert merge_fields({"ph": 5.4}, {"ph": 5.5}, {}) == ({"ph": 5.5}, [])


def test_an_unticked_box_is_nothing_and_zero_is_not():
    assert same_value(False, None) and same_value("", None)
    assert not same_value(0, None)


def test_a_document_keeps_what_was_not_sent():
    stored = {"init": {"heatWater": True}, "mashPh": 5.4, "alarmsFired": {"mash:end": True}}
    sent = {"init": {"grindGrains": True}, "mashPh": 5.5, "alarmsFired": {"mash:end": None}}
    base = {"init": {"grindGrains": None}, "mashPh": 5.3}
    assert merge_document(stored, sent, base) == {
        "init": {"heatWater": True, "grindGrains": True},
        "mashPh": 5.4,
        "alarmsFired": {},
    }
    # Whatever an old row holds is not a reason to fail.
    assert merge_document("text", {"init": {"a": True}}, None) == {"init": {"a": True}}
