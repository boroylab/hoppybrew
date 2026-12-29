"""The calibration maths, without the API (``modules/ispindel_calibration``).

The reference case: an iSpindel floating in wort of
OG 1.060 at a tilt of 61.97405 degrees, reporting 19.2749 Plato on the
firmware's default polynomial.
"""

import pytest

from modules import ispindel_calibration as cal
from modules.unit_conversions import plato_to_sg

DEFAULT = "-0.00031*tilt^2+0.557*tilt-14.054"
DEVICE = {"polynomial": DEFAULT, "output": "plato", "temp_units": "C"}


# --- parsing ---------------------------------------------------------------------


def test_parses_the_firmware_default():
    assert cal.parse_polynomial(DEFAULT) == pytest.approx([-14.054, 0.557, -0.00031, 0.0])


@pytest.mark.parametrize(
    "text, expected",
    [
        ("1.2e-05*tilt*tilt*tilt - 0.0011 * tilt**2 + tilt + 0.9", [0.9, 1.0, -0.0011, 1.2e-05]),
        ("0.000012*tilt^3-0.0011*tilt^2+0.03*tilt+0.9", [0.9, 0.03, -0.0011, 0.000012]),
        ("-tilt+5", [5.0, -1.0, 0.0, 0.0]),
        ("2.5E-3*TILT^2", [0.0, 0.0, 0.0025, 0.0]),
        ("1.0", [1.0, 0.0, 0.0, 0.0]),
    ],
)
def test_parses_the_spellings_calculators_produce(text, expected):
    assert cal.parse_polynomial(text) == pytest.approx(expected)


@pytest.mark.parametrize(
    "text",
    ["", "   ", "__import__('os')", "tilt^4", "sqrt(tilt)", "2*tilt^x", "1++", "tilt*", "3*temp"],
)
def test_refuses_anything_that_is_not_a_polynomial(text):
    with pytest.raises(cal.CalibrationError):
        cal.parse_polynomial(text)


def test_base_polynomial_falls_back_to_the_firmware_default():
    text, coefficients, unit = cal.base_polynomial({"polynomial": "os.system('x')"}, "sg")
    assert text == cal.FIRMWARE_DEFAULT_POLYNOMIAL
    assert unit == "plato"
    text, _, unit = cal.base_polynomial(None, None)
    assert text == cal.FIRMWARE_DEFAULT_POLYNOMIAL and unit == "plato"


def test_base_polynomial_unit_follows_output_then_device_unit():
    assert cal.base_polynomial({"polynomial": "1+0.001*tilt"}, "sg")[2] == "sg"
    assert cal.base_polynomial({"polynomial": "1+0.001*tilt", "output": "plato"}, "sg")[2] == "plato"
    assert cal.base_polynomial({"polynomial": "1+0.3*tilt"}, "plato")[2] == "plato"


def test_sg_to_plato_inverts_plato_to_sg():
    for plato in (0.0, 4.7, 14.74, 25.0):
        assert cal.sg_to_plato(plato_to_sg(plato)) == pytest.approx(plato, abs=1e-9)


# --- fitting -------------------------------------------------------------------


def test_one_point_scales_the_device_polynomial_through_it():
    """The device's curve, made smaller until 61.97 degrees reads 1.060."""
    fit = cal.fit_points(
        [{"angle": 61.97405, "gravity_sg": 1.060}], calibration_data=DEVICE, gravity_unit="plato"
    )
    assert fit["method"] == "scaled"
    assert fit["unit"] == "plato"
    assert fit["base_polynomial"] == DEFAULT
    # 14.74 of 19.27 Plato: every coefficient by the same factor.
    assert [c / b for c, b in zip(fit["coefficients"], [-14.054, 0.557, -0.00031])] == pytest.approx(
        [0.7648] * 3, abs=5e-4
    )
    assert cal.fitted_sg(fit, 61.97405) == pytest.approx(1.060, abs=1e-9)
    # Before: the same tilt read 19.27 Plato, about 1.079.
    assert plato_to_sg(cal.evaluate([-14.054, 0.557, -0.00031], 61.97405)) == pytest.approx(1.0798, abs=1e-4)
    assert cal.residuals(fit)[0]["residual_sg"] == pytest.approx(0.0, abs=1e-9)


def _tilt(sg):
    """Of an iSpindel at 25 degrees in water and 62 in 1.060, straight in Plato."""
    return 25 + 37 * cal.sg_to_plato(sg) / cal.sg_to_plato(1.060)


@pytest.mark.parametrize("beer", [1.000, 1.010, 1.020, 1.030, 1.050])
def test_one_point_leaves_the_end_of_fermentation_right(beer):
    """It read 1.008 in a beer of 1.020 (#334)."""
    fit = cal.fit_points([{"angle": 62.0, "gravity_sg": 1.060}])
    assert cal.fitted_sg(fit, _tilt(beer)) == pytest.approx(beer, abs=0.0015)
    assert cal.warning(fit) == "one_point"


def test_one_point_in_water_or_far_off_the_polynomial_moves_the_curve():
    water = cal.fit_points([{"angle": 27.0, "gravity_sg": 1.000}])
    assert water["method"] == "offset"
    assert cal.fitted_sg(water, 27.0) == pytest.approx(1.000)
    # 27 degrees is 0.8 Plato on the standard polynomial: a factor of 9 is no scale.
    far = cal.fit_points([{"angle": 27.0, "gravity_sg": 1.030}])
    assert far["method"] == "offset"
    assert cal.fitted_sg(far, 27.0) == pytest.approx(1.030)


def test_one_point_saved_before_is_worked_out_again():
    old = {
        "method": "offset", "unit": "plato", "coefficients": [-18.6, 0.557, -0.00031, 0.0],
        "base_polynomial": DEFAULT, "points": [{"angle": 62.0, "gravity_sg": 1.060}],
    }
    assert cal.fitted_sg(old, _tilt(1.020)) < 1.010
    now = cal.saved_fit({"fit": old})
    assert now["method"] == "scaled" and now["points"] == old["points"]
    assert cal.fitted_sg(now, _tilt(1.020)) == pytest.approx(1.020, abs=0.0015)
    assert cal.saved_fit({"fit": now}) == now
    assert cal.saved_fit(None) is None and cal.saved_fit({}) is None


def test_whether_the_device_polynomial_is_its_own():
    assert cal.has_own_polynomial(DEVICE)
    assert not cal.has_own_polynomial(None)
    assert not cal.has_own_polynomial({"polynomial": [0.0, 1.0]})


def test_one_point_on_an_sg_polynomial_scales_the_points():
    fit = cal.fit_points(
        [{"angle": 40.0, "gravity_sg": 1.040}],
        calibration_data={"polynomial": "0.9+0.004*tilt"},
        gravity_unit="sg",
    )
    assert fit["unit"] == "sg"
    # 1.060 by itself, at 40 degrees; 1.000 at 25 stays.
    assert cal.fitted_sg(fit, 25.0) == pytest.approx(1.000)
    assert cal.fitted_sg(fit, 40.0) == pytest.approx(1.040)


def test_two_points_are_a_straight_line_through_both():
    fit = cal.fit_points([{"angle": 25.0, "gravity_sg": 1.000}, {"angle": 62.0, "gravity_sg": 1.060}])
    assert fit["method"] == "linear"
    assert fit["unit"] == "sg"
    assert fit["coefficients"][2:] == pytest.approx([0.0, 0.0])
    assert cal.fitted_sg(fit, 25.0) == pytest.approx(1.000)
    assert cal.fitted_sg(fit, 62.0) == pytest.approx(1.060)
    assert cal.fitted_sg(fit, 43.5) == pytest.approx(1.030)


def test_three_points_fit_a_quadratic_exactly():
    truth = [0.97, 0.001, 6e-06, 0.0]
    points = [{"angle": a, "gravity_sg": cal.evaluate(truth, a)} for a in (25.0, 45.0, 70.0)]
    fit = cal.fit_points(points)
    assert fit["method"] == "quadratic"
    assert fit["coefficients"] == pytest.approx(truth, rel=1e-6, abs=1e-12)
    for row in cal.residuals(fit):
        assert row["residual_sg"] == pytest.approx(0.0, abs=1e-9)


def test_more_points_are_least_squares():
    truth = [0.97, 0.001, 6e-06, 0.0]
    noise = [0.0004, -0.0003, 0.0002, -0.0004, 0.0001]
    angles = [25.0, 38.0, 50.0, 62.0, 72.0]
    points = [{"angle": a, "gravity_sg": cal.evaluate(truth, a) + e} for a, e in zip(angles, noise)]
    fit = cal.fit_points(points)
    assert fit["method"] == "quadratic"
    # Residuals are small but not all zero, and they sum to ~0 (least squares
    # with a constant term).
    rows = cal.residuals(fit)
    assert max(abs(r["residual_sg"]) for r in rows) < 0.001
    assert sum(r["residual_sg"] for r in rows) == pytest.approx(0.0, abs=1e-9)


DIPPING = [
    {"angle": 25.0, "gravity_sg": 1.000},
    {"angle": 60.0, "gravity_sg": 1.050},
    {"angle": 61.0, "gravity_sg": 1.054},
]


def test_a_curve_that_would_dip_is_a_line():
    """Two points close together bent it below the water (#262)."""
    fit = cal.fit_points(DIPPING)
    assert fit["method"] == "linear"
    assert cal.fitted_sg(fit, 35.0) == pytest.approx(1.0147, abs=0.0005)
    gravities = [cal.fitted_sg(fit, float(tilt)) for tilt in range(20, 80)]
    assert gravities == sorted(gravities)
    # The points are off now, which shows that one of them is not right.
    assert max(abs(row["residual_sg"]) for row in cal.residuals(fit)) > 0.0005
    assert cal.warning(fit) == "straight_line"


def test_a_curve_saved_before_is_said_to_dip():
    old = {
        "method": "quadratic",
        "unit": "sg",
        "coefficients": cal._least_squares([(p["angle"], p["gravity_sg"]) for p in DIPPING], 2),
        "points": DIPPING,
    }
    assert cal.fitted_sg(old, 35.0) < 1.0
    assert cal.warning(old) == "dips"


def test_a_good_calibration_has_no_warning():
    points = [
        {"angle": 25.0, "gravity_sg": 1.000},
        {"angle": 45.0, "gravity_sg": 1.028},
        {"angle": 65.0, "gravity_sg": 1.070},
    ]
    for few in (points[:2], points):
        assert cal.warning(cal.fit_points(few)) is None


def test_points_keep_their_provenance():
    fit = cal.fit_points(
        [{"angle": 61.0, "gravity_sg": 1.060, "source": "latest_reading", "reading_id": 28, "note": "OG"}]
    )
    point = fit["points"][0]
    assert point["source"] == "latest_reading"
    assert point["reading_id"] == 28
    assert point["note"] == "OG"
    assert fit["fitted_at"]


@pytest.mark.parametrize(
    "points, message",
    [
        ([], "at least one point"),
        ([{"angle": 95.0, "gravity_sg": 1.050}], "outside 0-90"),
        ([{"angle": -1.0, "gravity_sg": 1.050}], "outside 0-90"),
        ([{"angle": 60.0, "gravity_sg": 14.7}], "not Plato"),
        ([{"angle": 60.0, "gravity_sg": 0.98}], "outside"),
        ([{"angle": 60.0}], "needs a tilt"),
        ([{"angle": 60.0, "gravity_sg": 1.06}, {"angle": 60.01, "gravity_sg": 1.05}], "same tilt"),
        ([{"angle": 25.0, "gravity_sg": 1.06}, {"angle": 60.0, "gravity_sg": 1.0}], "it falls"),
        ([{"angle": 20.0 + i, "gravity_sg": 1.0} for i in range(21)], "At most"),
    ],
)
def test_refuses_points_it_cannot_fit(points, message):
    with pytest.raises(cal.CalibrationError, match=message):
        cal.fit_points(points)


def test_fitted_sg_never_raises():
    assert cal.fitted_sg(None, 60.0) is None
    assert cal.fitted_sg({"coefficients": [1.0]}, None) is None
    assert cal.fitted_sg({"coefficients": "nonsense"}, 60.0) is None
    assert cal.fitted_sg({"coefficients": ["x"]}, 60.0) is None
    assert cal.fitted_sg({"coefficients": [1e308, 1e308]}, 1e10) is None


def test_formula_reads_like_a_formula():
    assert cal.formula([0.97, 0.001, 0.0, 0.0], "sg") == "SG = 0.001*tilt + 0.97"
    assert cal.formula([-18.59, 0.557, -0.00031, 0.0], "plato") == "Plato = -0.00031*tilt^2 + 0.557*tilt - 18.59"
