"""How the catalogue knows a product by its name in every shop (#416): pure rules."""

from types import SimpleNamespace

import pytest

from modules.catalogue.category import corrected
from modules.catalogue.identity import ingredient, replaced_by
from modules.catalogue.offers import offer_facts
from modules.catalogue.service import neat, title_of
from modules.catalogue.similar import Named, amounts, clusters
from modules.product_words import read_listing


def _key(name, subcategory, maker=None):
    found = ingredient(name, subcategory, maker, read_listing(name, subcategory, manufacturer=maker))
    return found and found.key


@pytest.mark.parametrize("subcategory, names", [
    ("hops", ["CITRA pelety T90", "Citra® Hopfenpellets 100 g", "Granulovaný chmeľ CITRA 50 g",
              "Komló Citra pellet 50g", "Citra hops in pellets 1 kg", "Citra pelety 2025 - 100G BBE 06.2027"]),
    ("hops", ["Warrior pellets 50 g", "Warior 2022 – 50G"]),
    ("yeast", ["SafAle US-05 11,5 g", "Trockenhefe Fermentis SafAle™ US-05, 11,5 g", "Kvasnice Safale US-05 500g"]),
    ("yeast", ["Mangrove Jack's M54 Californian Lager 10 g", "MANGROVE JACK'S CRAFT SERIES M 54 CALIFORNIAN LAGER"]),
    ("malts", ["Pilsner Malz 1 kg", "PLZENSKÝ SLAD 5 KG", "Pilsner malt 25 kg"]),
])
def test_one_ingredient_under_many_names(subcategory, names):
    keys = {_key(name, subcategory) for name in names}
    assert len(keys) == 1 and None not in keys


@pytest.mark.parametrize("subcategory, one, other", [
    ("hops", "Hallertau Blanc 100 g", "Hallertau Mittelfrüh 100 g"),
    ("yeast", "SafAle US-05 11,5 g", "LalBrew BRY-97 11 g"),
    ("yeast", "SafLager W-34/70 11,5 g", "SafLager S-23 11,5 g"),
    ("malts", "Munich malt light 1 kg", "Vienna malt 1 kg"),
])
def test_two_ingredients_stay_two(subcategory, one, other):
    assert _key(one, subcategory) and _key(other, subcategory)
    assert _key(one, subcategory) != _key(other, subcategory)


@pytest.mark.parametrize("subcategory, one, other", [
    ("malts", "Wheat malt 1 kg", "Unmalted wheat 1 kg"),
    ("malts", "Slad pšeničný 1 kg", "Nesladená pšenica 1 kg"),
    ("malts", "Caramel malt 30 EBC 1 kg", "Karamelový slad 300 EBC 1 kg"),
    ("hops", "Spalt 100 g", "Spalter Select 100 g"),
    ("hops", "East Kent Golding 100 g", "Whitbread Golding 100 g"),
    ("hops", "East Kent Golding 100 g", "Styrian Golding Celeia 100 g"),
])
def test_names_that_are_only_alike_have_no_key_in_common(subcategory, one, other):
    keys = _key(one, subcategory), _key(other, subcategory)
    assert None in keys or keys[0] != keys[1]


@pytest.mark.parametrize("subcategory, name", [
    ("hops", "Citra, Mosaic, Idaho 7 pellets 3 x 100 g"),  # three hops are not one of them
    ("hops", "Vrecko na varenie chmeľu 20x30 cm"),
    ("yeast", "Erlenmeyer flask for yeast starters 1000 ml"),
    ("malts", "Malt pipe stainless steel"),
])
def test_what_is_no_ingredient_has_no_key(subcategory, name):
    assert _key(name, subcategory) is None


@pytest.mark.parametrize("name, listed, belongs", [
    ("Mladinový koncentrát na svetlý ležiak 1,7 kg", "sugars-extracts", "beer-kits"),
    ("Svetlý sladový výťažok 1,5 kg", "malts", "sugars-extracts"),
    ("Sladový výťažok 6,5 kg + kvasnice", "malts", "beer-kits"),
    ("Protafloc tablets 10 pcs", "hops", "additives"),
    ("Odkvapkávacia miska z nerezu 300x150 mm", "additives", "drip-trays"),
    ("Darčeková poukážka na nákup, 25 eur", "malts", "gifts"),
    ("EPDM gasket for a DIN 40 dairy pipe union", "threaded-fittings", "seals"),
    # These are where they belong.
    ("Melanoidný slad 250 g", "malts", None),
    ("Brown candi sugar, 250 g", "sugars-extracts", None),
    ("Bavarian Pilsner maltextract, 3 kg can", "sugars-extracts", None),
    ("Brewing yeast Bottle Conditioning 11 g", "yeast", None),
    ("CO2 regulator with two gauges", "co2-regulators", None),
    ("Flip-top closures, white with a red seal, 50 pcs", "caps-closures", None),
])
def test_a_name_that_says_plainly_what_it_is(name, listed, belongs):
    assert corrected(name, listed, read_listing(name, listed)) == belongs


def _joined(*listings):
    """Which of (shop, name, price) are one product, as sets of places in the list."""
    named = [
        Named(i, shop, name, read_listing(name, None).kind, price) for i, (shop, name, price) in enumerate(listings)]
    # Weights are from how common a word is: a shop's other goods make "ball lock" common and "gauge" rare.
    others = ["Keg 19 l", "Drip tray steel", "Tap handle black", "Mash paddle wood", "Pump 230 V", "Bottle brush"]
    named += [Named(100 + i, 9, name, None, None) for i, name in enumerate(others)]
    return [set(group) for group in clusters(named)]


def test_the_same_thing_in_three_languages():
    assert _joined(
        (1, "Naražeč Ball Lock 7/16 nápojový", 4.0), (2, "NARÁŽAČ BALL LOCK NA NÁPOJ, 7/16", 4.5),
        (3, "Ball lock disconnect 7/16 liquid", 4.2),
    ) == [{0, 1, 2}]


@pytest.mark.parametrize("one, other", [
    ("Ball lock disconnect 7/16 liquid", "Ball lock disconnect 7/16 gas"),
    ("Push-in fitting straight 8 mm", "Push-in fitting straight 9,5 mm"),
    ("Push-in fitting elbow 8 mm", "Push-in fitting straight 8 mm"),
    ("Tri-clamp gasket 1.5 silicone", "Tri-clamp gasket 2 silicone"),
    ("CO2 gas bottle 1000 g", "CO2 gas bottle 1300 g"),
    ("Mini keg 5 l", "Mini keg 10 l"),
    ("Keg coupler flat stainless", "Keg coupler bayonet stainless"),
])
def test_a_size_or_a_side_that_differs_is_another_product(one, other):
    assert _joined((1, one, 5.0), (2, other, 5.0)) == []


def test_a_price_far_off_is_another_product():
    assert _joined((1, "Glycol chiller 40 l", 900.0), (2, "Glycol chiller 40 l", 45.0)) == []


def test_another_pack_of_what_is_used_up_is_the_same_product():
    assert _joined((1, "Star sanitiser 236 ml", 9.0), (1, "Star sanitiser 946 ml", 25.0),
                   (2, "Star sanitiser 473 ml", 15.0)) == [{0, 1, 2}]


def test_a_shop_does_not_sell_one_thing_twice():
    assert _joined((1, "Ball valve 1/2 stainless", 10.0), (1, "Ball valve 1/2 stainless", 10.0)) == []


@pytest.mark.parametrize("name, found", [
    ("Crown caps 26 mm, 1,000 pcs", {"pcs": {1000.0}}), ("Korunky 26 mm 10 000 ks", {"pcs": {10000.0}}),
    ("Keg 19 l", {"ml": {19000.0}}), ("Cleaner 0,5 kg", {"g": {500.0}}), ("Seal 1ks", {}),
])
def test_amounts_in_a_name(name, found):
    assert amounts(name) == found


def _facts(name, subcategory, **fields):
    row = SimpleNamespace(**{
        "name": name, "manufacturer": None, "price": None, "package_size": None, "package_unit": None,
        "package_size_value": None, "harvest_year": None, "product_data": None, **fields})
    return offer_facts(row, subcategory, read_listing(name, subcategory, manufacturer=row.manufacturer))


def test_what_an_offer_states():
    facts = _facts("Citra pellets 2022 100 g BBE 06.2027", "hops")
    assert (facts["pack"], facts["form"], facts["harvest"], facts["best_before"]) == (
        {"g": 100.0}, "pellets", 2022, "2027-06-30")
    assert _facts("Citra pellets 3 x 100 g", "hops", package_size="100g", package_unit="g", package_size_value=100)[
        "pack"] == {"g": 300.0}
    # Taps and kegs are sold by the piece, whatever litres their names have.
    assert not _facts("Keg 19 l", "kegs").get("pack")
    # A malt without a size is priced by the kilogram.
    assert _facts("Pale ale malt", "malts")["pack"] == {"g": 1000.0} and _facts("Pale ale malt", "malts")["loose"]


@pytest.mark.parametrize("name, subcategory, grams", [
    ("Citra 1 lb", "hops", 453.592), ("Citra 25 dkg", "hops", 250.0), ("SafAle US-05 11,5 g", "yeast", 11.5),
])
def test_a_pack_is_weighed_in_any_unit(name, subcategory, grams):
    assert _facts(name, subcategory)["pack"]["g"] == pytest.approx(grams, abs=0.1)


def test_the_other_packs_on_a_shops_page():
    variants = [
        {"label": "100 g", "size": "100g", "price": 6.9, "in_stock": True},
        {"label": "1 kg", "size": "1kg", "price": 64.9, "in_stock": False},
        {"label": "free", "size": "5kg", "price": None}]
    facts = _facts("Citra", "hops", price=6.9, package_size="100g", package_unit="g", package_size_value=100,
                   product_data={"variants": variants})
    assert facts["pack"] == {"g": 100.0}
    assert facts["more"] == [{"pack": {"g": 1000.0}, "price": 64.9, "in_stock": False}]


def test_a_title_is_plain():
    assert neat("Citra &amp; Mosaic pellets 100 g", "hops") == "Citra & Mosaic pellets"
    assert title_of(["BALL VALVE", "Ball valve 1/2 steel", "Ball valve 1/2"], "valves") == "Ball valve 1/2"


def test_what_can_take_its_place():
    assert ("hop:mosaic", "close") in replaced_by("hop:citra")
    same_strain = replaced_by(_key("SafAle US-05 11,5 g", "yeast"))
    assert same_strain and all(fit == "same" and key.startswith("yeast:") for key, fit in same_strain)
    assert replaced_by(None) == [] and replaced_by("hop:nobody-knows") == []
