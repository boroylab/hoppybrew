"""A product's name without its pack size (#134)."""

from modules.product_variants import normalize_base_name


def test_normalize_base_name_strips_size_tokens():
    assert normalize_base_name("Pilsner Malt 1 kg", "1 kg") == "pilsner malt"
    assert normalize_base_name("Pilsner Malt 500g", "500g") == "pilsner malt"
    assert normalize_base_name("Cascade Hops 100 g") == "cascade hops"
    # No size token -> unchanged (lowercased).
    assert normalize_base_name("Irish Moss") == "irish moss"


def test_normalize_base_name_with_the_scrapers_bare_package_size():
    # The scrapers store package_size as the bare number: "1" for a 1KG row,
    # "500" for a 500G row. Replacing that text anywhere left "kg"/"g" behind
    # and cut "2021" to "202", so one malt's sizes never grouped (#39).
    assert normalize_base_name("SLAD ŠPALDOVÝ SVETLÝ 1KG", "1") == "slad špaldový svetlý"
    assert normalize_base_name("SLAD ŠPALDOVÝ SVETLÝ 500G", "500") == "slad špaldový svetlý"
    assert normalize_base_name("Styrian Dragon 2021- 100G", "100") == "styrian dragon 2021"
    assert normalize_base_name("Styrian Dragon 2021- 50G") == "styrian dragon 2021"
    # A package_size still in the name as a word of its own is removed.
    assert normalize_base_name("Malt Bag 1", "1") == "malt bag"
