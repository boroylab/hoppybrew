"""Whether a beer looks finished, and too much CO2 (``modules/packaging_checks``).

The sentences themselves are not held here: what is, is when there is one and
which figures it names.
"""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from modules.packaging_checks import (
    GravityReading,
    ORDINARY_BOTTLE_MAX_VOLUMES,
    carbonation_warning,
    fermentation_warning,
    recorded_co2_volumes,
)

NOW = datetime(2026, 12, 20, 18, 0, tzinfo=timezone.utc)


def readings(*points, device=None):
    """``(days before now, gravity)`` as readings."""
    return [
        GravityReading(NOW - timedelta(days=ago), gravity, device)
        for ago, gravity in points
    ]


def warn(points, expected=None, measured_fg=None):
    return fermentation_warning(points, expected, NOW, measured_fg)


# -- still falling -------------------------------------------------------------


@pytest.mark.parametrize(
    "points",
    [
        # Two readings two days apart, or three, or a little under two.
        [(2.1, 1.014), (0.1, 1.012)],
        [(3.1, 1.016), (0, 1.012)],
        [(1.9, 1.014), (0, 1.012)],
        # A day apart is enough when it moved.
        [(9, 1.050), (1, 1.022), (0, 1.017)],
    ],
)
def test_a_falling_gravity_warns_with_nothing_else_known(points):
    said = warn(readings(*points))
    assert said is not None and "falling" in said
    assert f"{points[-1][1]:.3f}" in said


@pytest.mark.parametrize(
    "points",
    [
        # The same two and three days apart; a point of noise.
        [(3, 1.012), (0, 1.012)],
        [(2, 1.013), (0, 1.012)],
        # It fell three days ago and has stood still for two.
        [(3, 1.020), (2, 1.012), (0, 1.012)],
        # One reading, or readings too far apart to say anything about now.
        [(0, 1.012)],
        [(8, 1.030), (0, 1.012)],
        # Read twice the same morning.
        [(0.2, 1.014), (0, 1.012)],
        # Back-sweetened: the gravity went up.
        [(2, 1.000), (0, 1.010)],
        # It was falling, a week ago.
        [(9, 1.020), (7, 1.012)],
        [],
    ],
)
def test_nothing_is_said_without_a_fall_now(points):
    assert warn(readings(*points)) is None


def test_a_hydrometer_s_wandering_is_not_a_fall():
    hourly = [(hour / 24, 1.012 + 0.001 * (-1) ** hour) for hour in range(96)]
    hourly.append((0.5, 1.018))  # a knock
    assert warn(readings(*hourly, device=1)) is None
    # The same noise on a slow fall of two points a day.
    falling = [(ago, gravity + 0.002 * ago) for ago, gravity in hourly]
    assert "falling" in warn(readings(*falling, device=1))


def test_instruments_are_not_compared_with_each_other():
    # A device that reads three points high, and one hand reading.
    device = readings((2, 1.015), (1, 1.015), (0.1, 1.015), device=1)
    assert warn(device + readings((0, 1.012))) is None


def test_the_fg_on_the_record_is_a_reading_too():
    assert "1.010" in warn(readings((2, 1.014)), measured_fg=1.010)
    assert warn(readings((2, 1.010)), measured_fg=1.010) is None


# -- above what was expected ---------------------------------------------------


def test_clearly_above_the_expected_fg_warns():
    said = warn(readings((3, 1.020), (0, 1.020)), expected=1.012)
    assert "1.020" in said and "1.012" in said


def test_a_few_points_above_a_forecast_is_ordinary():
    assert warn(readings((0, 1.015)), expected=1.012) is None
    assert warn(readings((0, 1.016)), expected=1.012) is not None
    assert warn(readings((0, 1.006)), expected=1.012) is None


def test_the_fg_on_the_record_beats_an_older_reading():
    old = readings((9, 1.030))
    assert warn(old, expected=1.012, measured_fg=1.012) is None
    assert "1.022" in warn(old, expected=1.012, measured_fg=1.022)


def test_an_old_reading_is_called_old():
    said = warn(readings((14, 1.052)), expected=1.012)
    assert "14 days" in said and "1.052" in said
    # At the expected FG already then: nothing to doubt.
    assert warn(readings((14, 1.012)), expected=1.012) is None


def test_a_reading_by_hand_beats_a_device_and_the_slower_fermenter_counts():
    device = readings((0, 1.020), device=1)
    assert warn(device + readings((1, 1.012)), expected=1.012) is None
    second = readings((0.5, 1.012), device=2)
    assert "1.020" in warn(device + second, expected=1.012)


def typed_in(*points, device):
    """The same, read by hand and filed under a fermenter's device (#419)."""
    return [replace(r, typed_in=True) for r in readings(*points, device=device)]


def test_a_reading_by_hand_for_a_fermenter_beats_that_fermenter_s_device():
    low = readings((3, 1.012), (2, 1.012), (1, 1.012), (0, 1.012), device=1)
    assert "1.024" in warn(low + typed_in((0.1, 1.024), device=1), expected=1.012)
    high = readings((3, 1.020), (2, 1.020), (1, 1.020), (0, 1.020), device=1)
    by_hand = typed_in((2.5, 1.012), (0.1, 1.012), device=1)
    assert warn(high + by_hand, expected=1.012) is None
    # The two instruments are not one series: neither of them fell.
    assert warn(high + by_hand) is None
    # The sample has fallen, whatever the device says.
    assert "falling" in warn(low + typed_in((2.5, 1.018), (0.1, 1.012), device=1))


def test_a_reading_by_hand_for_one_fermenter_says_nothing_about_the_other():
    other = readings((0, 1.020), device=2)
    first = readings((0, 1.012), device=1) + typed_in((0.1, 1.012), device=1)
    assert "1.020" in warn(first + other, expected=1.012)
    # One without a fermenter is the whole batch's, until a fermenter has a newer one.
    whole = readings((1, 1.012))
    assert warn(first + other + whole, expected=1.012) is None
    newer = typed_in((0.1, 1.021), device=2)
    assert "1.021" in warn(first + other + whole + newer, expected=1.012)


def test_readings_by_hand_with_and_without_the_only_fermenter_are_one_series():
    sent = readings((0, 1.012), device=1)
    fell = readings((2.1, 1.018)) + typed_in((0.1, 1.012), device=1)
    assert "falling" in warn(sent + fell)


def test_without_readings_or_an_expected_fg_nothing_is_guessed():
    assert warn([], expected=1.012) is None
    assert warn(readings((0, 1.030))) is None


# -- too much CO2 --------------------------------------------------------------


def record(**values):
    return SimpleNamespace(
        **{
            "package_type": "bottles",
            "carbonation_method": "priming",
            "packaged_volume_l": 19.0,
            "priming_sugar_g": 111.0,
            "priming_temp_c": 20.0,
            "priming_pressure_psi": None,
            "priming_sugar_type": "table",
            "carb_pressure_psi": None,
            "carb_temp_c": None,
            "target_co2_volumes": 2.4,
            **values,
        }
    )


def test_the_limit_for_ordinary_bottles():
    assert ORDINARY_BOTTLE_MAX_VOLUMES == 3.5
    lively = {"target_co2_volumes": None}
    assert carbonation_warning(record(priming_sugar_g=190.0, **lively)) is None
    assert "3.6" in carbonation_warning(record(priming_sugar_g=198.0, **lively))
    # Not said yet what it goes into: said to be safe. A keg holds it.
    for package_type, warned in ((None, True), ("both", True), ("keg", False)):
        said = carbonation_warning(
            record(priming_sugar_g=198.0, package_type=package_type, **lively)
        )
        assert (said is not None) is warned


def test_bottles_filled_from_a_keg_at_high_pressure():
    forced = {"carbonation_method": "forced", "carb_temp_c": 2.0}
    assert carbonation_warning(record(carb_pressure_psi=30.0, **forced)) is not None
    assert carbonation_warning(record(carb_pressure_psi=11.0, **forced)) is None


def test_a_record_that_cannot_say_says_nothing():
    for gap in (
        {"priming_sugar_g": None},
        {"priming_temp_c": None},
        {"packaged_volume_l": 0},
        {"carbonation_method": None},
        {"carbonation_method": "none"},
    ):
        assert recorded_co2_volumes(record(**gap)) is None
        assert carbonation_warning(record(**gap)) is None


def test_a_fall_seen_by_a_hydrometer_taken_off_says_so():
    """#455: replaced, or from a second fermenter? The warning stays either way."""
    old = readings((4, 1.022), (2.5, 1.013), device=1)
    new = readings((2.4, 1.010), (0, 1.010), device=2)
    said = fermentation_warning(old + new, 1.010, NOW, taken_off={1})
    assert "no longer on this batch" in said and "1.022" in said and "burst" in said
    assert "still falling: from" in fermentation_warning(old + new, 1.010, NOW)
    # The one that is on it falls too: that is said, as ever.
    falling = readings((2.4, 1.014), (0, 1.010), device=2)
    assert "still falling: from" in fermentation_warning(
        old + falling, 1.010, NOW, taken_off={1}
    )
