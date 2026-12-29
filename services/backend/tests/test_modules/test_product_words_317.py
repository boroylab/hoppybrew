"""One word table for every language (#317): what a name is read as."""

import pytest

from modules.product_words import (
    KINDS, PROPERTIES, codes_of, grams_in, one_mistake, read_product, read_query,
)


@pytest.mark.parametrize("name, side, connection", [
    ("Naražeč Ball Lock 7/16 nápojový", "Beer side", "Thread"),
    ("Narážač ball lock na pivo, duotight 8 mm", "Beer side", "Push-in"),
    ("Ball-lock italoldali csatlakozó 7/16 menetes", "Beer side", "Thread"),
    ("Ball lock disconnect gas 1/4 MFL", "Gas side", "Thread"),
    ("Naražeč Ball Lock na plyn, duotight 8 mm", "Gas side", "Push-in"),
])
def test_a_disconnect_is_one_in_every_language(name, side, connection):
    reading = read_product(name, "couplers")
    assert reading.kind == "disconnect"
    assert reading.props["side"] == (side,)
    assert reading.props["system"] == ("Ball lock",)
    assert reading.props["connection"] == (connection,)


@pytest.mark.parametrize("name, kind", [
    # Slovak and Czech name the thing first, English and Hungarian last.
    ("Hadica pre kegy 8mm", "hose"),
    ("Keg hose 8 mm", "hose"),
    ("Kefka na čistenie fliaš", "brush"),
    ("Bottle brush 40 cm", "brush"),
    ("Üveg sörfokoló", "hydrometer"),
    ("Hustoměr skleněný, 0–25 °P", "hydrometer"),
    # What it is for, or a part of, is not what it is.
    ("Izolačný plášť na kyvetu 19 l", "insulation"),
    ("Tesnenie na narážač ball lock", "seal"),
    ("Sítko na chmelení", "hopfilter"),
    # A soda keg has disconnects, a beer keg a coupler.
    ("Naražeč bajonet KegLand", "coupler"),
    ("Naražeč plochý", "coupler"),
    # A kit names what is in it.
    ("Malt kit crushed malt - Hop Citra - for 20 l", "beerkit"),
])
def test_what_it_is(name, kind):
    assert read_product(name).kind == kind


def test_what_the_shop_does_not_say_is_not_there():
    reading = read_product("Ball lock narážač")
    assert "side" not in reading.props and "connection" not in reading.props


def test_the_shops_own_section_says_what_an_ingredient_is():
    assert read_product("Citra 100g", "hops").kind == "hop"
    assert read_product("Citra 100g", "hops").props["variety"] == ("citra",)
    assert read_product("SafAle US-05 11,5 g", "yeast").props["strain"] == ("us-05",)
    # The section decides only when the name mentions nothing else.
    assert read_product("TAED 400 g", "cleaners-sanitisers").kind == "cleaner"
    assert read_product("Držiak na kefu", "cleaners-sanitisers").kind == "part"


def test_names_that_are_unknown_stay_unknown():
    reading = read_product("Darčeková krabica", "other-misc")
    assert reading.kind is None and reading.also == () and reading.props == {}


def test_codes_are_the_makers_and_the_barcode():
    assert codes_of("Kohút KL01234", None, "https://shop.example/kl-01234-kohut", gtin="0 8594 0012 3456") == (
        "EAN8594" + "00123456", "KL01234")
    assert codes_of("KL012345", gtin="123") == ()


@pytest.mark.parametrize("name, varieties", [
    ("Spalt 100 g", ("spalt",)), ("Spalter Select 100 g", ("spalter select",)),
    ("East Kent Goldings 100 g", ("golding",)), ("Whitbread Golding 100 g", ("whitbread golding",)),
    ("Styrian Golding 100 g", ("styrian golding",)), ("Styrian Golding Celeia 100 g", ("celeia",)),
    ("Celeia 100 g", ("celeia",)), ("Styrian Wolf 100 g", ("styrian wolf",)),
    ("Saaz Late 100 g", ("saaz late",)), ("Žatecký poloraný červeňák 100 g", ("saaz",)),
    ("Strisselspalt 100 g", ("strisselspalt",)), ("Citra & Spalter Select 100 g", ("citra", "spalter select")),
])
def test_a_hop_with_the_name_of_another_in_its_own_is_not_that_other(name, varieties):
    assert read_product(name, "hops").props["variety"] == varieties


@pytest.mark.parametrize("name, strain", [
    ("Wyeast Activator 125 ml 3068 Weihenstephan Weizen", "wyeast 3068"),
    ("Wyeast 3068 Weihenstephan 125 ml", "wyeast 3068"),
    ("Wyeast 1056 American Ale", "wyeast 1056"), ("WLP001 California Ale", "wlp 001"),
])
def test_the_pack_of_a_yeast_is_not_its_number(name, strain):
    assert read_product(name, "yeast").props["strain"] == (strain,)


def test_a_yeast_pack_without_a_number_has_no_strain():
    assert "strain" not in read_product("Wyeast Activator 125 ml", "yeast").props


@pytest.mark.parametrize("name, side", [
    ("Ball lock disconnect gas MFL for beer keg", "Gas side"),
    ("Naražeč Ball Lock na pivní keg - plyn 8mm", "Gas side"),
    ("Ball lock disconnect for beer 1/4 MFL", "Beer side"),
])
def test_for_a_beer_keg_is_not_the_beer_side(name, side):
    reading = read_product(name, "couplers")
    assert reading.props["side"] == (side,) and not reading.is_set


def test_both_sides_are_a_set():
    assert read_product("Ball lock disconnect gas + liquid", "couplers").is_set


@pytest.mark.parametrize("name, grams", [
    ("Citra 100g", 100), ("Slad 1,5 kg", 1500), ("Pelety 3 x 100g", 300), ("Citra", None),
    ("Slad 1 kg / 25 kg", None),
    # 1 lb is 453.592 g and 1 oz 28.3495 g; 1 dkg is 10 g.
    ("Citra 1 lb", 453.592), ("Citra 1 lb. pellets", 453.592), ("Citra 2 oz", 56.699), ("Komló 25 dkg", 250),
    ("Citra 5 dag", 50), ("Citra 1 lb (454 g)", 453.592), ("Citra 1 lb / 5 lbs", None),
])
def test_the_weight_in_a_name(name, grams):
    assert grams_in(name) == (grams and pytest.approx(grams, abs=0.001))


@pytest.mark.parametrize("typed", ["liquid ball lock", "ball lock nápoj", "Ball Lock italoldali", "ball lock pivo"])
def test_the_same_question_in_four_languages(typed):
    query = read_query(typed)
    assert query.kinds == ["disconnect"]
    assert query.props == {"side": ["Beer side"], "system": ["Ball lock"]}
    assert query.words == []


def test_a_query_keeps_the_words_nobody_knows():
    query = read_query("brewzilla 35")
    assert query.kinds == [] and query.words == ["brewzilla", "35"]


def test_one_typing_mistake_is_forgiven():
    assert read_query("refraktomer").kinds == ["refractometer"]
    assert read_query("hydromter").kinds == ["hydrometer"]
    assert one_mistake("citar", "citra") and one_mistake("ctra", "citra") and not one_mistake("cita", "citrus")


def test_the_table_has_no_accents_or_empty_stems():
    stems = [s for _, first, last in KINDS.values() for text in (first, last) if text for s in text.split("|")]
    stems += [s for _, _, values in PROPERTIES.values() for text in values.values() for s in text.split("|")]
    assert all(stem and stem.isascii() and stem == stem.lower().strip() for stem in stems)
