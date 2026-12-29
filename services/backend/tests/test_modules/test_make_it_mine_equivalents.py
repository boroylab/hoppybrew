"""The table of equivalents, and which group a name is found in."""

import pytest

from modules.make_it_mine import equivalents as eq
from modules.make_it_mine.equivalents import FERMENTABLE, HOP, MISC, YEAST

KINDS = (FERMENTABLE, HOP, YEAST, MISC)


def _keys(kind):
    return [group["key"] for group in eq.table()[eq._SECTIONS[kind]]]


@pytest.mark.parametrize("kind", KINDS)
def test_keys_are_unique_and_every_swap_leads_somewhere(kind):
    keys = _keys(kind)
    assert keys and len(set(keys)) == len(keys)
    for key in keys:
        for swap in eq.swaps(kind, key):
            assert swap["key"] in keys and swap["key"] != key, (key, swap)
            assert swap["fit"] in ("close", "makeshift"), (key, swap)
            if kind == MISC and swap["factor"] is None:
                continue  # dosed in its own way: no amount is better than gram for gram
            assert 0 < swap["factor"] <= 5, (key, swap)
            if "with" in swap:
                assert swap["with"]["key"] in keys and 0 < swap["with"]["factor"] < 1


def test_every_malt_group_says_what_the_recalculation_needs():
    for group in eq.table()["fermentables"]:
        low, high = group["ebc"]
        assert 0 <= low <= high, group["key"]
        assert 0 < group["extract"] <= 100, group["key"]
        assert group["role"], group["key"]


@pytest.mark.parametrize(
    ("name", "key"),
    [
        # One malt in the languages of the shops.
        ("Plzeňský slad, mletý, 5 kg", "pilsner"),
        ("Pilsner Malz", "pilsner"),
        ("Pilseni maláta, világos (EBC: 3-4) 5 kg", "pilsner"),
        ("Weizen Malz", "wheat-pale"),
        ("Weizenmalz dunkel", "wheat-dark"),
        ("Bavorský slad 5 kg", "munich-light"),
        ("Münchner Malz Typ II", "munich-dark"),
        # The number decides, Roman or not.
        ("Caramünch® Typ 1", "caramel-100"),
        ("CARAMÜNCH II®", "caramel-120"),
        ("Carafa III", "black"),
        ("Carafa Special III", "black-dehusked"),
        ("Cara-Arom slad 500 g", "cara-aroma"),
        ("Special B", "special-b"),
        # Sugars.
        ("Kandizovaný cukor hnedý 500 g", "candi-dark"),
        ("Candied syrup", "candi-syrup-dark"),
        # An extract is an extract, whatever malt it was made from.
        ("Spraymalt light 10 EBC 500 g", "extract-dry"),
        ("Bavarian Pilsner liquid maltextract 3 kg", "extract-liquid"),
    ],
)
def test_a_malt_is_found_by_its_name(name, key):
    match = eq.classify(FERMENTABLE, name)
    assert match and match.key == key and match.sure


def test_an_extract_of_a_special_malt_is_not_the_pale_one():
    match = eq.classify(FERMENTABLE, "Liquid malt extract amber 1.2 kg")
    assert (match.key, match.sure) == ("extract-liquid", False)


def test_the_maltster_decides_what_a_shared_name_means():
    aroma = {
        maker: eq.classify(FERMENTABLE, "Aroma", maker=maker)
        for maker in ("Castle Malting", "Weyermann")
    }
    cara = eq.classify(FERMENTABLE, "Caraaroma", maker="Weyermann")
    assert aroma["Castle Malting"].key != cara.key


def test_a_beer_kit_is_not_an_ingredient_and_a_cherry_ale_is_no_malt():
    assert eq.is_kit("Beerkit MUNTONS Premium Pils")
    assert eq.classify(FERMENTABLE, "Brewferm Cherry Ale 1,7 kg") is None


@pytest.mark.parametrize(
    ("name", "key"),
    [
        # Degrees Lovibond, as American recipes write them.
        ("Caramel 40L", "caramel-100"),
        ("Crystal 60 L", "caramel-150"),
        ("Caramel/Crystal Malt - 10L", "cara-light"),
        ("Caramel/Crystal Malt - 40L", "caramel-100"),
        ("Caramel/Crystal Malt -120L", "caramel-200"),
        ("Briess Caramel 40L", "caramel-100"),
        ("Munich Malt - 10L", "munich-light"),
        ("Black Malt 500L", "black"),
        # EBC, as European shops do.
        ("Caramel malt 100 EBC 500 g", "caramel-100"),
        ("Karamelový slad 150 EBC", "caramel-150"),
        # A pack of syrup is still a pack.
        ("Invert syrup 1 L", "syrup-light"),
        ("Maltose syrup 1.4L", "extract-liquid"),
    ],
)
def test_the_colour_of_a_malt_is_not_a_pack_size(name, key):
    found = eq.classify(FERMENTABLE, name)
    assert found and found.key == key
    assert found.sure


def test_a_caramel_malt_without_a_colour_is_not_guessed():
    assert eq.classify(FERMENTABLE, "Caramel malt") is None
    assert eq.classify(FERMENTABLE, "Caramel malt", ebc=100.0).key == "caramel-100"


def test_a_page_for_every_caramel_malt_offers_all_of_them():
    keys = [match.key for match in eq.classify_product(FERMENTABLE, "KARAMELOVÉ SLADY")]
    assert {"caramel-100", "caramel-200", "special-b"} <= set(keys)
    assert [m.key for m in eq.classify_product(FERMENTABLE, "Special B")] == ["special-b"]


@pytest.mark.parametrize(
    ("text", "ebc"),
    [
        ("Maris Otter pale malt 4,0 EBC 25 kg", 4.0),
        ("Slad 5-7 EBC", 6.0),
        ("maláta (EBC: 5,5-8,5)", 7.0),
        ("Slad EBC10-15 0,5KG", 12.5),
        ("Slad 25 kg", None),
        (None, None),
    ],
)
def test_the_colour_in_a_name(text, ebc):
    assert eq.ebc_in(text) == ebc


@pytest.mark.parametrize(
    ("name", "key"),
    [
        ("Žatecký červeňák, granule 50 g", "saaz"),
        ("Saazer Hopfen, Pellets 100 g", "saaz"),
        # The longest name wins: Celeia is a daughter of Styrian Golding.
        ("Hopfen Styrian Golding (Celeia) 100 g", "celeia"),
    ],
)
def test_a_hop_is_found_by_its_longest_name(name, key):
    assert eq.classify(HOP, name).key == key


@pytest.mark.parametrize("name", [
    # Stronger than the hop itself: not gram for gram.
    "Cryo Citra", "Cascade LupuLN2 100 g", "Mosaic Incognito", "Cascade CO2 extrakt", "Hopfenextrakt Magnum",
    # No hop to brew with.
    "Hop rhizome Cascade", "Hop bag Cascade", "Vrecko na chmeľ Cascade",
    # Several hops in one pack.
    "Citra, Mosaic a Idaho 7: sada peliet 3 x 50 g", "Citra Mosaic mix 100 g",
    # Another variety than Idaho 7.
    "Idaho Gem",
])
def test_what_only_carries_the_name_of_a_hop_is_not_that_hop(name):
    assert eq.classify(HOP, name) is None


def test_one_hop_in_several_packs_is_still_that_hop():
    assert eq.classify(HOP, "Cascade 2 x 50 g").key == "cascade"
    assert eq.classify(HOP, "Hallertau Magnum mix 100 g").key == "magnum"


@pytest.mark.parametrize(("name", "key"), [
    ("Unmalted wheat 1 kg", "unmalted-wheat"),
    ("Nesladená pšenica 1 kg", "unmalted-wheat"),
    ("Wheat, raw", "unmalted-wheat"),
    ("Ungemälzter Weizen", "unmalted-wheat"),
    ("Unmalted wheat flakes 1 kg", "flaked-wheat"),
    ("Torrefied wheat (unmalted)", "flaked-wheat"),
    ("Nem malátázott pörkölt árpa", "roasted-barley"),
    ("Unmalted oats 1 kg", None),
    ("Unmalted barley", None),
    ("Wheat malt 1 kg", "wheat-pale"),
    ("Slad pšeničný 1 kg", "wheat-pale"),
    ("Oat malt", "oat-malt"),
    ("Raw cane sugar", "cane-raw"),
])
def test_grain_that_was_never_malted_is_not_malt(name, key):
    match = eq.classify(FERMENTABLE, name)
    assert (match and match.key) == key


def test_unmalted_wheat_is_only_a_makeshift_for_wheat_malt():
    swap = next(swap for swap in eq.swaps(FERMENTABLE, "wheat-pale") if swap["key"] == "unmalted-wheat")
    assert swap["fit"] == "makeshift" and "enzymes" in swap["note"]
    assert eq.group(FERMENTABLE, "unmalted-wheat")["needs_enzymes"]


def test_an_extract_named_after_its_malt_is_an_extract():
    assert eq.classify(FERMENTABLE, "Pilsner extract 1.5 kg").key == "extract-liquid"
    assert eq.classify(FERMENTABLE, "Pilsner, extract 81 %").key == "pilsner"


def test_honey_malt_is_not_honey():
    assert eq.classify(FERMENTABLE, "Honey malt 1 kg") is None
    assert eq.classify(FERMENTABLE, "Honey 1 kg").key == "honey"


@pytest.mark.parametrize(("name", "key", "sure"), [
    ("Extra light DME 500 g", "extract-dry", True),
    ("Wheat DME", "extract-dry", False),
    ("Wheat LME", "extract-liquid", False),
])
def test_dme_and_lme_are_extracts(name, key, sure):
    match = eq.classify(FERMENTABLE, name)
    assert (match.key, match.sure) == (key, sure)


@pytest.mark.parametrize(
    ("name", "maker", "code", "key"),
    [
        ("Wyeast 3787 Trappist High Gravity, Flüssighefe 125 ml", None, None, "westmalle"),
        ("Leuven Pale Ale", "Wyeast Labs", "3538", "wy3538"),
        ("Kvasnice LALLEMAND Abbaye Belgian Ale 11 g", None, None, "lalbrew-abbaye"),
        ("Fermentis SafAle US-05 11,5g", None, None, "chico"),
        ("California Ale Yeast", "White Labs", "WLP001", "chico"),
    ],
)
def test_a_yeast_is_found_by_its_code_or_its_name(name, maker, code, key):
    assert eq.classify(YEAST, name, maker=maker, code=code).key == key


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("name", [None, "", "   ", "kg", "£$%"])
def test_nothing_is_found_in_nothing(kind, name):
    assert eq.classify(kind, name) is None


def test_an_unknown_kind_or_key_is_empty_not_an_error():
    assert eq.classify("equipment", "Pilsner malt") is None
    assert eq.group("equipment", "pilsner") is None
    assert eq.group(FERMENTABLE, None) is None
    assert eq.swaps(HOP, "no-such-hop") == []


def test_spalt_is_not_spalter_select():
    assert eq.classify(HOP, "Spalt 100 g").key == eq.classify(HOP, "Spalter").key == "spalt"
    assert eq.classify(HOP, "Spalter Select 100 g").key == "spalter-select"
    assert ("spalter-select", "close") in {(swap["key"], swap["fit"]) for swap in eq.swaps(HOP, "spalt")}


@pytest.mark.parametrize(("name", "key", "sure"), [
    ("Calcium chloride 250 g", "calcium-chloride", True),
    ("Calcium chloride flakes 77 % 1 kg", "calcium-chloride", True),
    ("CaCl2 100 g for 20 l", "calcium-chloride", True),
    ("Calcium chloride solution 33% 250 ml", "calcium-chloride-solution", True),
    ("Calcium chloride 33% 250 ml", "calcium-chloride-solution", True),
    ("Chlorid vápenatý 33 % roztok", "calcium-chloride-solution", True),
    # How strong it is, nobody says.
    ("Calcium chloride 500 ml", "calcium-chloride-solution", False),
    ("Liquid calcium chloride", "calcium-chloride-solution", False),
    # Another strength needs another amount.
    ("Calcium chloride solution 10 %", None, None),
])
def test_dissolved_calcium_chloride_is_not_the_dry_salt(name, key, sure):
    match = eq.classify(MISC, name)
    assert (match and match.key, match and match.sure) == (key, sure)


def test_the_solution_brings_as_much_calcium_as_the_dry_salt():
    # The dihydrate is 110.98 / 147.01 calcium chloride; the solution 33 % by weight.
    salt_in_a_gram = 110.98 / 147.01
    solution = eq.group(MISC, "calcium-chloride-solution")
    salt_in_a_ml = 0.33 * solution["grams_per_ml"]
    [to_solution], [to_salt] = eq.swaps(MISC, "calcium-chloride"), eq.swaps(MISC, "calcium-chloride-solution")
    assert to_solution["factor"] == pytest.approx(salt_in_a_gram / salt_in_a_ml, rel=0.005)
    assert to_salt["factor"] == pytest.approx(salt_in_a_ml / salt_in_a_gram, rel=0.005)
