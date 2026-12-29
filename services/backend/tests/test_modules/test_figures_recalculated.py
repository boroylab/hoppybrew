"""The calculators against the published formulas, written out again here.

Every formula below comes from its source and shares nothing with the app, not
even a constant: a factor changed or a unit mixed up there fails here. Each is
compared over a grid of ordinary and edge values.

Sources: ABV, Papazian; IBU, Tinseth (realbeer.com/hops); colour, Morey 1995;
strike water and residual CO2, Palmer, "How to Brew"; pressure, the regression
of the ASBC table (Zahm & Nagel); degrees Plato, the ASBC extract table;
priming, one glucose giving two CO2 at 1.977 g/L (0 C, 1 atm).
"""

import math
from itertools import product

import pytest

from modules.brewing_calculations import (
    calculate_abv,
    calculate_attenuation,
    calculate_carbonation,
    calculate_dilution,
    calculate_ibu_tinseth,
    calculate_priming_sugar,
    calculate_strike_water,
    calculate_yeast_starter,
    co2_volumes_from_pressure,
    residual_co2_volumes,
)
from modules.colour import calculate_srm_morey, lovibond_to_srm, srm_to_ebc
from modules.unit_conversions import plato_to_sg, sg_to_plato

BAR_PER_PSI = 6894.757 / 100000.0


def grid(*axes):
    return list(product(*axes))


def fahrenheit(celsius):
    return celsius * 9 / 5 + 32


@pytest.mark.parametrize("og, fg", grid((1.030, 1.050, 1.090, 1.150), (0.996, 1.000, 1.012, 1.028)))
def test_alcohol_and_attenuation(og, fg):
    assert calculate_abv(og, fg) == pytest.approx((og - fg) * 131.25)
    assert calculate_attenuation(og, fg) == pytest.approx(100 * (og - fg) / (og - 1))


@pytest.mark.parametrize(
    "alpha, grams, minutes, litres, og",
    grid((0.5, 5.0, 14.0), (1.0, 30.0, 250.0), (1, 5, 20, 60, 120), (5.0, 20.0), (1.030, 1.050, 1.100)),
)
def test_bitterness(alpha, grams, minutes, litres, og):
    bigness = 1.65 * 0.000125 ** (og - 1)
    time = (1 - math.exp(-0.04 * minutes)) / 4.15
    mg_per_litre = alpha / 100 * grams * 1000 / litres
    ibu = calculate_ibu_tinseth(alpha, grams, minutes, litres, og)
    assert ibu == pytest.approx(bigness * time * mg_per_litre, rel=1e-6)


@pytest.mark.parametrize(
    "kilograms, lovibond, litres", grid((0.1, 4.0, 9.0), (1.5, 10.0, 500.0), (10.0, 20.0, 50.0))
)
def test_beer_colour(kilograms, lovibond, litres):
    mcu = (kilograms / 0.45359237) * lovibond / (litres / 3.785411784)
    srm = calculate_srm_morey(kilograms, lovibond, litres)
    assert srm == pytest.approx(1.4922 * mcu**0.6859, rel=1e-6)
    assert srm_to_ebc(srm) == pytest.approx(srm * 1.97)


def test_malt_colour():
    # SRM = 1.3546 L - 0.76: a pilsner malt of 1.8 L is 1.68 SRM, 3.3 EBC.
    assert lovibond_to_srm(1.8) == pytest.approx(1.678, abs=0.001)
    assert lovibond_to_srm(60) == pytest.approx(80.516, abs=0.001)


@pytest.mark.parametrize("mash, grain, ratio", grid((62.0, 67.0, 72.0), (2.0, 20.0, 30.0), (2.0, 3.0, 5.0)))
def test_strike_water(mash, grain, ratio):
    result = calculate_strike_water(5.0, mash, grain, ratio)
    # Palmer's 0.2 is for quarts a pound; a quart a pound is 2.0864 L/kg.
    quarts_per_pound = ratio / 2.0864
    expected = 0.2 / quarts_per_pound * (mash - grain) + mash
    # 0.41 is 0.2 x 2.0864 rounded: at most half a degree in the thickest, coldest mash.
    assert result["temperature_c"] == pytest.approx(expected, abs=0.3)
    assert result["volume_l"] == pytest.approx(5.0 * ratio)


@pytest.mark.parametrize("celsius", (0, 4, 10, 18, 20, 25, 30))
def test_co2_left_after_fermentation(celsius):
    f = fahrenheit(celsius)
    assert residual_co2_volumes(celsius) == pytest.approx(3.0378 - 0.050062 * f + 0.00026555 * f**2)


# Grams of CO2 a gram of sugar gives: two CO2 (44.01) for each hexose.
SUGARS = {"table": 4 * 44.01 / 342.30, "corn": 2 * 44.01 / 198.17}


@pytest.mark.parametrize(
    "sugar, litres, volumes, celsius", grid(SUGARS, (1.0, 19.0, 50.0), (1.8, 2.4, 3.5), (4, 12, 20))
)
def test_priming_sugar(sugar, litres, volumes, celsius):
    f = fahrenheit(celsius)
    missing = volumes - (3.0378 - 0.050062 * f + 0.00026555 * f**2)
    grams = calculate_priming_sugar(litres, volumes, celsius, sugar)["grams"]
    assert grams == pytest.approx(missing * 1.977 * litres / SUGARS[sugar], rel=0.02)


@pytest.mark.parametrize("celsius, volumes", grid((0.5, 4, 8, 12, 20), (1.5, 2.0, 2.5, 3.0, 4.0)))
def test_keg_pressure(celsius, volumes):
    f = fahrenheit(celsius)
    psi = (
        -16.6999 - 0.0101059 * f + 0.00116512 * f**2 + 0.173354 * f * volumes
        + 4.24267 * volumes - 0.0684226 * volumes**2
    )
    result = calculate_carbonation(celsius, volumes)
    assert result["psi"] == pytest.approx(psi)
    assert result["bar"] == pytest.approx(psi * BAR_PER_PSI, rel=1e-5)
    assert co2_volumes_from_pressure(psi, celsius) == pytest.approx(volumes)


@pytest.mark.parametrize(
    "sg, plato", ((1.000, 0.0), (1.040, 9.99), (1.050, 12.39), (1.060, 14.74), (1.083, 20.0), (1.100, 23.77))
)
def test_plato(sg, plato):
    assert sg_to_plato(sg) == pytest.approx(plato, abs=0.06)
    assert plato_to_sg(plato) == pytest.approx(sg, abs=0.0003)


@pytest.mark.parametrize("og, litres, target", grid((1.060, 1.100), (5.0, 20.0), (1.020, 1.050)))
def test_dilution(og, litres, target):
    result = calculate_dilution(og, litres, target)
    final = litres * (og - 1) / (target - 1)
    assert result["final_volume_l"] == pytest.approx(final)
    assert result["water_to_add_l"] == pytest.approx(final - litres)


@pytest.mark.parametrize("og, litres, rate", grid((1.040, 1.060, 1.100), (5.0, 20.0, 50.0), (0.75, 1.5)))
def test_yeast_cells(og, litres, rate):
    # Million cells per millilitre and degree Plato, so billions per litre.
    plato = -616.868 + 1111.14 * og - 630.272 * og**2 + 135.997 * og**3
    result = calculate_yeast_starter(og, litres, 0, pitch_rate=rate)
    assert result["cells_needed_billions"] == pytest.approx(rate * plato * litres, rel=0.01)
