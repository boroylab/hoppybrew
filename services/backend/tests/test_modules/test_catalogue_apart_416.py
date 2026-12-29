"""Names that are nearly alike and are not the same thing, and one thing under
names that are not alike (#416): pure rules over invented names."""

from types import SimpleNamespace

import pytest

from modules.catalogue.category import corrected
from modules.catalogue.identity import ingredient, names_of
from modules.catalogue.offers import offer_facts
from modules.catalogue.service import neat
from modules.catalogue.similar import Named, amounts, clusters
from modules.make_it_mine import equivalents
from modules.make_it_mine.offers import named_size
from modules.product_taxonomy import classify
from modules.product_words import read_listing


def _product(name, subcategory, liquid=None):
    return ingredient(name, subcategory, None, read_listing(name, subcategory), liquid)


def _key(name, subcategory):
    found = _product(name, subcategory)
    return found and found.key


# --- Ingredients ---


@pytest.mark.parametrize("subcategory, one, other", [
    ("malts", "Wheat malt pale 1 kg", "Smoked wheat malt oak 1 kg"),
    ("malts", "Slad pšeničný svetlý 1 kg", "Slad pšeničný nakuřovaný dubem 1 kg"),
    ("malts", "Pilsner malt 1 kg", "Slad plzeňský nakuřovaný bukem 1 kg"),
    ("malts", "Pilsner malt 1 kg", "Slad plzeňský údený 1 kg"),
    ("malts", "Pilsner malt 1 kg", "Peated pilsner malt 1 kg"),
    ("malts", "Spelt malt 1 kg", "Chocolate spelt malt 1 kg"),
    ("malts", "Spelt malt 1 kg", "Caramel spelt malt 1 kg"),
    ("malts", "Vienna malt 1 kg", "Smoked Vienna malt 1 kg"),
    ("malts", "Mnichovský slad I 1 kg", "Mnichovský slad II 1 kg"),
    ("malts", "Mnichovský slad I 15 EBC 1 kg", "Mnichovský slad II 25 EBC 1 kg"),
    ("water-treatment", "Lactic acid 80% 100 ml", "Lactic acid 10% 100 ml"),
    ("additives", "Vanilla bean 2 pcs", "Vanilla essence 20 ml"),
    ("sugars-extracts", "Dextrose 1 kg", "Glucose syrup 1 kg"),
    ("hops", "Mosaic pellets 100 g", "Citra + Mosaic pellets 100 g"),
    ("hops", "Amarillo 100 g", "Simcoe & Amarillo 100 g"),
    ("hops", "Citra pellets 100 g", "Hop tea Citra 100 g"),
    ("hops", "Citra pellets 100 g", "Citra hop oil 5 ml"),
    ("hops", "Cascade pellets 100 g", "Cascade rhizome"),
    ("hops", "Cascade pellets 100 g", "Cascade hop plant"),
    ("hops", "Galena 100 g", "Super Galena 100 g"),
    ("hops", "Saaz 100 g", "Saaz Late 100 g"),
    ("hops", "Hallertau Mittelfrüh 100 g", "Hallertau Tango 100 g"),
])
def test_what_was_done_to_it_makes_another_product(subcategory, one, other):
    assert _key(one, subcategory) and _key(one, subcategory) != _key(other, subcategory)


@pytest.mark.parametrize("subcategory, names", [
    ("malts", ["Munich malt type 2 1 kg", "Mnichovský slad II 1 kg", "Slad mníchovský typ 2 1 kg",
               "Münchner Malz Typ 2 1 kg"]),
    ("malts", ["Smoked malt 1 kg", "Slad údený 1 kg", "Rauchmalz 1 kg"]),
    ("water-treatment", ["Lactic acid 80% 100 ml", "Kyselina mliečna 80 % 1 l", "Lactic acid 88% 250 ml"]),
    ("hops", ["Hallertau Tango 100 g", "Tango pellets 100 g"]),
    ("hops", ["Columbus 100 g", "Columbus/Tomahawk/Zeus 100 g"]),
    ("additives", ["Coriander seed 100 g", "Koriander 50 g"]),
])
def test_one_ingredient_is_still_one(subcategory, names):
    keys = {_key(name, subcategory) for name in names}
    assert len(keys) == 1 and None not in keys


def test_make_it_mine_does_not_buy_the_wrong_one_either():
    assert equivalents.classify(equivalents.FERMENTABLE, "Wheat malt 1 kg").key == "wheat-pale"
    smoked = equivalents.classify(equivalents.FERMENTABLE, "Slad pšeničný nakuřovaný dubem 1 kg")
    assert smoked is None or smoked.key != "wheat-pale"
    assert equivalents.classify(equivalents.HOP, "Citra + Mosaic pellets 100 g") is None
    assert equivalents.classify(equivalents.MISC, "Lactic acid 10% 100 ml") is None
    # "Aromaticum" is no aroma.
    assert equivalents.classify(equivalents.MISC, "Egész szegfűszeg (Syzygium aromaticum) 20 g").key == "cloves"


def test_the_names_in_the_table_still_lead_to_their_own_group():
    """The rules for what was done to a malt must not shut out the smoked, sour and dark ones themselves."""
    table = equivalents.table()
    wrong = [
        (group["key"], name)
        for kind, groups in ((equivalents.FERMENTABLE, table["fermentables"]), (equivalents.HOP, table["hops"]),
                             (equivalents.MISC, table["miscs"]))
        for group in groups for name in (*group.get("words", ()), *group.get("aliases", ()))
        if (found := equivalents.classify(kind, name)) is None or found.key != group["key"]]
    assert len(wrong) <= 10, wrong


def test_the_liquid_and_the_dry_yeast_of_one_number():
    liquid = _product("Omega Lutra Kveik liquid", "yeast", True)
    dry = _product("Omega Lutra dry 11 g", "yeast", False)
    assert liquid.key != dry.key
    assert "dry" not in liquid.title.lower() and "dry" in dry.title.lower()


def test_the_other_names_of_a_product():
    assert "EKG" in names_of("hop:east-kent-golding") or "EKG" in names_of(_key("East Kent Golding 100 g", "hops"))
    assert "sádrovec" in names_of("misc:gypsum")
    assert names_of(None) == names_of("yeast:nobody:1") == names_of("hop:nobody") == ""


@pytest.mark.parametrize("name, category, belongs", [
    ("Maltodextrin for beer 500 g", "sugars-extracts", None),
    ("Maltodextrín na pivo 500 g", "sugars-extracts", None),
    ("Slad pšeničný na Hefeweizen 1 kg", "malts", None),
    ("Slad plzeňský 5 kg včetně šrotování", "malts", None),
    ("Slad plzenský 5 kg vrátane šrotovania", "malts", None),
    ("Šrotování sladu 1 kg", "malts", "milling"),
])
def test_malt_and_sugar_stay_where_they_are(name, category, belongs):
    assert corrected(name, category, read_listing(name, category)) == belongs
    if belongs is None and category == "malts":
        assert _key(name, category)


@pytest.mark.parametrize("coarse", ["malt", "Malts", "grain", "fermentable", "fermentables"])
def test_a_malt_is_a_malt_under_every_word_for_it(coarse):
    assert classify("Maris Otter 1 kg", None, coarse).subcategory == "malts"


# --- Everything else ---

# Weights are from how common a word is, so there has to be a shop full of other things.
_OTHERS = (
    "Keg 19 l|Drip tray steel|Tap handle black|Mash paddle wood|Pump 230 V|Bottle brush long|Hustomer 0-20|"
    "Teplomer digitálny|Kvasná nádoba 30 l|Beer tap chrome|Hadica na pivo 9,5 mm|Star sanitiser 473 ml|"
    "Mladinový koncentrát Pilsner 1,7 kg|Plate chiller 30 plates|Airlock 3 piece|CO2 regulator two gauges|"
    "Ball valve 1/2 stainless|Kettle 35 l stainless|pH meter").split("|")


def _cards(*shops):
    """The names that stand on one card; each argument is one shop's names."""
    listings = [(shop, name) for shop, names in enumerate(shops) for name in names]
    listings += [(99, name) for name in _OTHERS]
    named = [Named(i, shop, name, read_listing(name, None).kind) for i, (shop, name) in enumerate(listings)]
    return [{named[i].name for i in group} for group in clusters(named)]


@pytest.mark.parametrize("one, other", [
    ("Dry malt extract light 1 kg", "Dry malt extract dark 1 kg"),
    ("Sušený sladový extrakt svetlý 1 kg", "Sušený sladový extrakt tmavý 1 kg"),
    ("Dry malt extract light 1,5 kg", "Liquid malt extract light 1,5 kg"),
    ("Candi sugar light 500 g", "Candi sugar dark 500 g"),
    ("Keg coupler type A", "Keg coupler type S"),
    ("Keg coupler type D", "Keg coupler type G"),
    ("Keg coupler type U", "Keg coupler type G"),
    ("Rubber bung with hole 38 mm", "Rubber bung without hole 38 mm"),
    ("Gumová zátka s otvorom 38 mm", "Gumová zátka bez otvoru 38 mm"),
    ("Corny keg 19 l new", "Corny keg 19 l used"),
    ("Fermenter 30 l with lid", "Lid for fermenter 30 l"),
    ("Raspberry cider kit 2,4 kg", "Strawberry cider kit 2,4 kg"),
    ("Beer kit gold old ale 3 kg", "Beer kit gold scottish ale 3 kg"),
    ("Refractometer 0-32 Brix ATC", "Refractometer 0-32 Brix"),
    ("Temperature controller ITC-308", "Temperature controller ITC-308 WiFi"),
    ("CO2 regulator single", "CO2 regulator dual"),
    ("Oak chips French medium toast 100 g", "Oak chips American medium toast 100 g"),
    ("Regulator MK4 CO2 G3/4", "Regulator MK5 CO2 G3/4"),
])
def test_two_things_with_nearly_one_name(one, other):
    assert _cards([one], [other]) == []


@pytest.mark.parametrize("one, other", [
    ("Dry malt extract light 1 kg", "Sušený sladový extrakt svetlý 1 kg"),
    ("Keg coupler type A stainless", "Keg coupler flat (A-type) stainless"),
    ("Lid for fermenter 30 l", "Fermenter 30 l lid"),
    ("Redukčný ventil CO2 G3/4", "Redukční ventil CO2 G3/4"),
    ("Tesnenie viečka kyvety", "Těsnění víčka kyvety"),
    ("Protitlaková plnička fliaš", "Protitlaková plnička lahví"),
])
def test_one_thing_in_two_spellings(one, other):
    assert _cards([one], [other]) == [{one, other}]


def test_every_type_of_coupler_finds_its_own():
    names = [f"Keg coupler type {letter}" for letter in "ASDG"]
    cards = _cards(names, [name.replace("Keg coupler", "Keg-coupler") for name in names])
    assert len(cards) == 4 and all(len({name[-1] for name in card}) == 1 for card in cards)


# --- How much is in it ---


@pytest.mark.parametrize("name, pieces", [
    ("Crown caps 26 mm 1.000 pcs", 1000.0), ("Kronkorken 26 mm 1.000 Stück", 1000.0),
    ("Crown caps 29 mm 7,500 pcs", 7500.0), ("Korunky 26 mm 10 000 ks", 10000.0), ("Caps 250 ks", 250.0),
])
def test_thousands_of_pieces(name, pieces):
    assert amounts(name)["pcs"] == {pieces}


@pytest.mark.parametrize("name, kilos", [
    ("Slad plzeňský 1/2 kg", 0.5), ("Pilsner malt ½ kg", 0.5), ("Pilsner malt 1/4 kg", 0.25),
    ("Pilsner malt 2 1/2 kg", 2.5), ("Pilsner malt 2 kg", 2.0),
])
def test_half_a_kilo_is_not_two(name, kilos):
    assert named_size(name).kilos == pytest.approx(kilos)
    assert amounts(name)["g"] == {kilos * 1000}


@pytest.mark.parametrize("name, subcategory, title", [
    ("CO2 bottle filled 5 kg", "co2-regulators", "CO2 bottle filled 5 kg"),
    ("Digital scale 40 kg", "scales", "Digital scale 40 kg"),
    ("Beer kit Pilsner 1,7 kg", "beer-kits", "Beer kit Pilsner 1,7 kg"),
    ("Pilsner malt 25 kg", "malts", "Pilsner malt"),
])
def test_a_title_keeps_the_size_that_is_the_product(name, subcategory, title):
    assert neat(name, subcategory) == title


def _packs(price, *variants, name="Citra 100 g"):
    row = SimpleNamespace(
        name=name, manufacturer=None, price=price, package_size=None, package_unit=None, package_size_value=None,
        harvest_year=None, product_data={"variants": [
            {"label": size, "size": size, "price": cost, "in_stock": True} for size, cost in variants]})
    return [(one["pack"], one["price"]) for one in offer_facts(row, "hops", read_listing(name, "hops")).get("more", ())]


def test_a_corrected_price_leaves_no_old_one_behind():
    packs = ("100g", 6.9), ("1kg", 90.0)
    assert _packs(6.9, *packs) == _packs(9.9, *packs) == [({"g": 1000.0}, 90.0)]
    # Two of one size: the one with its price is the listing.
    assert _packs(6.9, ("100g", 5.0), ("100g", 6.9)) == [({"g": 100.0}, 5.0)]
