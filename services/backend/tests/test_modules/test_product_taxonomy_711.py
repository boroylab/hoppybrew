"""Our own product categories and tags for the supplier catalogue (#711).

The paths and names are made up, in the languages and the spellings shops
use: with accents, without them as a web address has them, and in capitals.
"""

import pytest

from modules import product_taxonomy as tx


# ----------------------------------------------------------------------
# The tree
# ----------------------------------------------------------------------


def test_every_subcategory_key_is_unique_across_the_tree():
    keys = [s.key for c in tx.TREE for s in c.subcategories]
    assert len(keys) == len(set(keys))
    assert not set(keys) & set(tx.CATEGORY_LABELS)


def test_every_rule_points_into_the_tree():
    for _stems, sub, _specific in tx._PATH_RULES:
        assert sub in tx.SUBCATEGORY_PARENT, sub
    for rules in (tx._NAME_RULES, tx._INGREDIENT_NAME_RULES):
        for _stems, sub in rules:
            assert sub in tx.SUBCATEGORY_PARENT, sub
    for sub in tx._COARSE_FALLBACK.values():
        assert sub in tx.SUBCATEGORY_PARENT
    assert tx.FALLBACK_SUBCATEGORY in tx.SUBCATEGORY_PARENT


def test_the_groups_are_there():
    assert list(tx.CATEGORY_LABELS) == [
        "ingredients", "brewing", "fermentation", "measuring", "cleaning", "bottling",
        "kegging", "dispensing", "fittings", "seals-parts", "other",
    ]


# ----------------------------------------------------------------------
# Text
# ----------------------------------------------------------------------


def test_normalise_takes_accents_and_punctuation_off():
    assert tx.normalise("Kvasenie > Kvasné nádoby") == "kvasenie kvasne nadoby"
    assert tx.normalise("Sörélesztők") == "sorelesztok"
    assert tx.normalise("„O\" KRÚŽOK") == "o kruzok"
    assert tx.normalise(None) == ""


def test_stems_match_at_a_word_start_only():
    assert tx.has_stem("sudy a kyvety", ("sud",))
    assert not tx.has_stem("zasuvka", ("sud",))
    assert tx.has_stem("kvasnych nadob", ("kvasn nadob",))
    assert tx.has_stem("ph", ("ph$",))
    assert not tx.has_stem("phantom", ("ph$",))
    # Hungarian compounds: a "*" stem matches inside a word.
    assert tx.has_stem("sorelesztok", ("*eleszto",))
    assert not tx.has_stem("sorelesztok", ("eleszto",))


# ----------------------------------------------------------------------
# Shop category paths
# ----------------------------------------------------------------------


@pytest.mark.parametrize("path, expected", [
    # Slovak
    ("Suroviny > Chmeľ", "hops"),
    ("Suroviny > Kvasinky", "yeast"),
    ("Suroviny > Slady", "malts"),
    ("Varenie > Šrotovanie", "milling"),
    ("Varenie > Scedzovanie", "mashing-lautering"),
    ("Kvasenie > Kvasné nádoby a tanky", "fermenters"),
    ("Kvasenie a ležanie > Príslušenstvo ku kvasným nádobám", "fermenter-accessories"),
    ("Domáce pivovary > Varné kotly", "brewing-systems"),
    ("Minipivovary a kotly > Ostatné príslušenstvo", "brewing-accessories"),
    ("Suroviny > Mladinové koncentráty a extrakty", "sugars-extracts"),
    ("Suroviny > Cukry na kvasenie", "sugars-extracts"),
    ("Varenie > Mikropivovary", "brewing-systems"),
    ("Chladiče > Chladenie mladiny", "wort-chilling"),
    ("Chladiče > Chladenie piva pri čapovaní", "kegerators"),
    ("Meracie prístroje > Hustomery", "gravity"),
    ("Meracie prístroje > Teplomery", "thermometers"),
    ("Meracie prístroje > pH", "ph-testing"),
    ("Meracie prístroje > Váhy", "scales"),
    ("Čapovanie > Narážače na sudy KEG", "couplers"),
    ("Čapovanie > Narážače pre kyvety", "couplers"),
    ("Čapovanie > Náhradné diely k narážačom", "couplers"),
    ("Sudy > KEG sudy", "kegs"),
    ("Sudy > Kyvety", "kegs"),
    ("Sudy > Polykegy", "kegs"),
    ("Tesnenia > O-krúžky", "seals"),
    ("Tesnenia > Pre sudy", "seals"),
    ("Tesnenia > Pre výčapné kohúty", "seals"),
    ("Plyn > Bombičky a fľaše na CO2", "co2-regulators"),
    ("Plyn > Redukčné ventily", "co2-regulators"),
    ("Plyn > Redukcia závitu fľaše", "co2-regulators"),
    ("Plyn > Rozdeľovače", "co2-regulators"),
    ("Plyn > Hradiace ventily", "pressure-fermentation"),
    ("Technika > Čerpadlá", "pumps"),
    ("Spojky > Tri-Clamp", "tri-clamp"),
    ("Spojky a hadice > Hadice", "hoses"),
    ("Náradie > Spony", "clamps-tools"),
    ("Spojky > Nerezové fitingy", "threaded-fittings"),
    ("Armatúry > Guľové kohúty", "valves"),
    ("Armatúry > Spätné klapky", "valves"),
    ("Spojky > Rýchlospojky > Závitové", "quick-connectors"),
    ("Spojky > Rýchlospojky > Prechodky", "quick-connectors"),
    ("Čapovanie > Výčapné kohúty", "taps"),
    ("Čapovanie > Náhradné diely k výčapným kohútom", "taps"),
    ("Čapovanie > Šróbenia", "taps"),
    ("Čapovanie > Kegerátory", "kegerators"),
    ("Čapovanie > Párty pípy", "kegerators"),
    ("Čapovanie > Chladiče Lindr > Pygmy", "kegerators"),
    ("Odkvapové misky a mriežky", "drip-trays"),
    ("Plničky sudov a fliaš", "bottle-fillers"),
    ("Sanitácia a čistenie", "cleaners-sanitisers"),
    ("Darčeky a poukazy", "gifts"),
    # Hungarian
    ("Sörfőző alapanyagok > Komlók", "hops"),
    ("Sörfőző alapanyagok > Maláták", "malts"),
    ("Sörfőző alapanyagok > Sörélesztők", "yeast"),
    ("Malmok és malátaroppantók", "milling"),
    ("Erjesztés > Erjesztőtartályok", "fermenters"),
    ("Nyomás alatti erjesztés", "pressure-fermentation"),
    ("Hőmérséklet-szabályozás", "temperature-control"),
    ("KEG fejek, csatlakozók", "couplers"),
    ("CO2 palackok és reduktorok", "co2-regulators"),
    ("Sörcsapok", "taps"),
    ("Kupakok és koronazárók", "caps-closures"),
    ("Palacktöltők", "bottle-fillers"),
    ("Fertőtlenítőszerek", "cleaners-sanitisers"),
    ("Sörfőző vízkezelés", "water-treatment"),
    ("Sörszűrők", "filtration"),
    ("Sörsűrítmények", "beer-kits"),
    # Czech
    ("Čištění > Sanitační přípravky", "cleaners-sanitisers"),
    ("Měření > Manometry", "pressure-gauges"),
    ("Sudy > Příslušenství ke kyvetám", "keg-accessories"),
    ("Výčep > Kegerátory", "kegerators"),
    ("Armatury > Kulové kohouty", "valves"),
    ("Těsnění > Tvarová", "seals"),
    # English, as a shop's address would spell its sections
    ("Yeast bacteria cultures", "yeast"),
    ("Fermentation vessels buckets", "fermenters"),
    ("Crown caps 26 mm", "caps-closures"),
    ("Brass couplers reductions", "threaded-fittings"),
    ("Refractometers hydrometers", "gravity"),
    ("Electric kettles", "brewing-systems"),
    ("Gas burner accessories", "brewing-accessories"),
    ("Hop bags spiders", "brewing-accessories"),
    ("Liquid malt extracts", "sugars-extracts"),
    ("Nutrients for yeast", "additives"),
    ("Water treatment salts", "water-treatment"),
    ("Beer kits from extract", "beer-kits"),
    ("Starter kits for beginners", "starter-kits"),
    ("Fruit press accessories", "wine-cider-crafts"),
    ("Books and magazines", "books-courses"),
    # Slovak without accents, as an address would spell it
    ("Minikegy 5 l", "kegs"),
    ("Cold brew a nitro kava", "soda-cold-brew"),
    ("Dzbany a pohare", "glassware"),
    ("Bombicky CO2", "co2-regulators"),
    ("Vyroba napojov > Pivo > Chmelove pelety", "hops"),
    ("Vyroba napojov > Pivo > Mlyny na slad s prislusenstvom", "milling"),
    ("Vyroba napojov > Uzavery > Korunkove uzavery > 26 mm na pivove flase", "caps-closures"),
    ("Vyroba napojov > Stacanie > Sifony s doplnkami", "racking"),
    ("Vyroba napojov > Pivo > Doplnky > Mineralne soli", "water-treatment"),
    ("Vyroba napojov > Cistenie > Cistiace prostriedky", "cleaners-sanitisers"),
])
def test_shop_paths_map_onto_our_tree(path, expected):
    result = tx.classify_path(path)
    assert result is not None, path
    assert result[0] == expected


@pytest.mark.parametrize("path", ["", None, "Other", "Brand", "Produkt", "Akční produkty"])
def test_a_path_that_names_nothing_gives_nothing(path):
    assert tx.classify_path(path) is None


def test_broad_and_specific_sections():
    assert tx.classify_path("Suroviny > Chmeľ") == ("hops", True)
    # A shop's accessories section lets the name choose.
    assert tx.classify_path("Minipivovary a kotly > Ostatné príslušenstvo") == ("brewing-accessories", False)
    assert tx.classify_path("Plničky sudov a fliaš") == ("bottle-fillers", False)
    # A broad section under a specific one in another group stays itself.
    assert tx.classify_path("Plnenie flias a plechoviek > Hadice a trubky > Hadice z PVC") == ("hoses", False)


# ----------------------------------------------------------------------
# Products
# ----------------------------------------------------------------------


FERMENTER_PARTS = "Kvasenie a ležanie > Príslušenstvo ku kvasným nádobám"
SYSTEM_PARTS = "Minipivovary a kotly > Ostatné príslušenstvo"
FERMENTERS = "Kvasenie > Kvasné nádoby a tanky"
FILLERS = "Plničky sudov a fliaš"
KEGS_HU = "Sörcsapolás > KEG hordók és growlerek"
FITTINGS_HU = "Sörcsapolás > Gyorscsatlakozók és tömlők"
SPICES_HU = "Sörfőző alapanyagok > Fűszerek és cukrok"
CHILLERS_HU = "Sörfőző eszközök > Sörléhűtők, szivattyúk"


@pytest.mark.parametrize("name, path, coarse, expected", [
    # A specific path decides.
    ("Chmeľ Citra, granule 50 g", "Suroviny > Chmeľ", "hop", "hops"),
    ("Plochý narážač typ A", "Čapovanie > Narážače na sudy KEG", "equipment", "couplers"),
    # A keg part in the shop's "Kegs" section is a keg part.
    ("Uzáver kyvety Ball Lock, plynový", "Sudy > Kyvety", "equipment", "keg-accessories"),
    ("Nerezová kyveta 18 l s poistným ventilom", "Sudy > Kyvety", "equipment", "kegs"),
    ("Mini keg 4 l s výčapným kohútom", "Sudy > KEG sudy", "equipment", "kegs"),
    # A broad path lets the name choose.
    ("Silikónové tesnenie pre Tri Clamp 1,5″ (50,5 mm)", FERMENTER_PARTS, "equipment", "seals"),
    ("Objímka Tri-Clamp 1,5″ z nerezu", FERMENTER_PARTS, "equipment", "tri-clamp"),
    ("FermZilla tlaková súprava, nerez", FERMENTER_PARTS, "equipment", "pressure-fermentation"),
    ("Chladiaci box Ferminator pre dve nádoby", FERMENTER_PARTS, "equipment", "temperature-control"),
    # ... but a FermZilla lid among fermenter accessories is not a fermenter.
    ("Viečko s držadlom na FermZilla 27 l", FERMENTER_PARTS, "equipment", "fermenter-accessories"),
    ("Sklenená poklica na Brewzilla 35", SYSTEM_PARTS, "equipment", "brewing-accessories"),
    ("Pivné zátky modré, 200 ks", FILLERS, "equipment", "caps-closures"),
    ("Stojanový zátkovač na korunky", FILLERS, "equipment", "cappers"),
    ("Plnička KEG sudov s bajonetom", FILLERS, "equipment", "keg-fillers"),
    ("Chemipro OXI 500 g", "Sanitácia a čistenie", "equipment", "cleaners-sanitisers"),
    ("Kefa na fľaše a demižóny", "Sanitácia a čistenie", "equipment", "cleaning-tools"),
    ("Manometer 0–4 bar so závitom 1/4″", "Meracie prístroje", "equipment", "pressure-gauges"),
    # The name decides under a broad path of another group.
    ("Vzorkovacia špirála z nerezu", "Spojovací materiál a armatúry", "equipment", "fermenter-accessories"),
    # No path: the name, then the coarse category.
    ("Cascade granule", None, "hop", "hops"),
    ("Plzenský slad svetlý", None, "fermentable", "malts"),
    ("Laktóza, nekvasiteľný cukor 500 g", None, "misc", "sugars-extracts"),
    ("Dubové chipsy stredne pražené", None, "misc", "additives"),
    ("Servomyces, výživa pre kvasnice, 6 kapsúl", None, "yeast", "additives"),
    ("SafAle WB-06, sušené kvasnice", None, "yeast", "yeast"),
    ("Sáčok na chmeľ (hop sock) z nylonu", None, "equipment", "brewing-accessories"),
    ("Filtračná vložka 5 mikrónov", None, "equipment", "filtration"),
    ("Something unheard of", None, "hop", "hops"),
    ("Something unheard of", None, "equipment", "other-misc"),
    ("Something unheard of", None, None, "other-misc"),
    # An equipment row in a section called "Doplnky" (which can also mean
    # accessories) is not a brewing additive.
    ("Mini redukčný ventil na CO2", "Doplnky", "equipment", "co2-regulators"),
    ("Kameň na grilovanie", "Doplnky", "equipment", "other-misc"),
    # ... while the malt basket of a brewing system is not malt.
    ("Kôš na slad do varného systému 40 l", None, "equipment", "mashing-lautering"),
    # Every row called equipment: a specific ingredient section still wins
    # when nothing else fits.
    ("SafAle F-2 élesztő palackos utóerjesztéshez", "Sörfőző alapanyagok > Sörélesztők", "equipment", "yeast"),
    ("Malátacsomag búzasörhöz, 20 literhez", "Sörfőző csomagok > Malátacsomagok", "equipment", "beer-kits"),
    # "Sörléhűtők, szivattyúk" is wort chillers and pumps, not beer coolers.
    ("Lemezes sörléhűtő", CHILLERS_HU, "equipment", "wort-chilling"),
    ("Mágneses szivattyú sörléhez", CHILLERS_HU, "equipment", "pumps"),
    ("LalBrew CBC-1 szárított élesztő", None, None, "yeast"),
    # Mixed Hungarian sections: the Hungarian name decides.
    ("Fahéjrúd egészben 50 g", SPICES_HU, "fermentable", "additives"),
    ("Tejcukor (laktóz) sörfőzéshez 250 g", SPICES_HU, "fermentable", "sugars-extracts"),
    ("QuickCarb gyorskarbonizáló készlet", KEGS_HU, "equipment", "keg-fillers"),
    ("Hőszigetelő huzat Cornelius keghez", KEGS_HU, "equipment", "keg-accessories"),
    ("Cornelius típusú nyomásálló hordó 9 l", KEGS_HU, "equipment", "kegs"),
    ("Rozsdamentes könyökidom 1/2\"", FITTINGS_HU, "equipment", "threaded-fittings"),
    ("Rozsdamentes golyóscsap 1/2\"", FITTINGS_HU, "equipment", "valves"),
    ("Élelmiszeripari PVC tömlő 12 mm", FITTINGS_HU, "equipment", "hoses"),
    ("Sörfőző fajsúlymérő három skálával", "Tisztítás és mérés > Mérőeszközök", "equipment", "gravity"),
    # A fermenter's parts are its accessories, wherever the shop lists them ...
    ("Predlžovacie nohy pre Conicus, 3 ks", FERMENTERS, "equipment", "fermenter-accessories"),
    ("Chladiaca špirála do fermentora Conicus 30 l", FERMENTERS, "equipment", "temperature-control"),
    ("Izolačný plášť na Conicus 30 l", SYSTEM_PARTS, "equipment", "fermenter-accessories"),
    ("Uzamykateľné koliesko pre Conicus", "Spojovací materiál a armatúry", "equipment", "fermenter-accessories"),
    ("Kónický fermentačný tank Conicus 30 l", FERMENTERS, "equipment", "fermenters"),
    # ... while a brewing system's jacket or chiller stays the system's.
    ("Izolačný plášť na Brewzilla 35 l", SYSTEM_PARTS, "equipment", "brewing-accessories"),
    ("Špirálový chladič k Brewzille", None, "equipment", "wort-chilling"),
])
def test_classify(name, path, coarse, expected):
    result = tx.classify(name, path, coarse)
    assert result.subcategory == expected
    assert result.category == tx.SUBCATEGORY_PARENT[expected]


def test_classify_says_what_decided():
    assert tx.classify("Citra", "Suroviny > Chmeľ", "hop").source == "path"
    assert tx.classify("Chemipro OXI", "Sanitácia a čistenie", "equipment").source == "name"
    assert tx.classify("Something", None, "hop").source == "coarse"
    assert tx.classify("Something", None, None).source == "none"


# ----------------------------------------------------------------------
# Tags
# ----------------------------------------------------------------------


@pytest.mark.parametrize("name, expected, absent", [
    ("Silikónové tesnenie pre Tri Clamp 1,5″ (50,5 mm)", {"tri-clamp", "tc-1.5", "silicone"}, {"tc-2"}),
    ("Tri-Clamp 1,5″ nastaviteľný tlakový a vákuový ventil do 2 bar", {"tri-clamp", "tc-1.5", "pressure"}, set()),
    ("Motýľový škrtiaci ventil Tri-Clamp 2″ (64 mm), nerez", {"tc-2", "stainless"}, {"tc-1.5"}),
    ("Nerezová redukcia Tri-Clamp z 1,5″ na 4″ (50,5 na 119 mm)", {"tc-1.5", "tc-4"}, set()),
    ("Nerezová spojka Clamp 2″ (64 mm) s vnútorným závitom F1/2", {"tc-2", "inch-1/2"}, {"tc-1.5"}),
    ("O-krúžok na uzáver kyvety, Pin Lock aj Ball Lock", {"ball-lock", "pin-lock"}, set()),
    ("Narážač Ball Lock so závitom 7/16, plynová strana, nerez",
     {"ball-lock", "mfl", "gas-side", "stainless"}, {"liquid-side"}),
    ("Narážač Ball Lock na nápoj, duotight 8 mm",
     {"ball-lock", "duotight", "line-8mm", "liquid-side"}, set()),
    ("Plochý narážač typ A", {"keg-a"}, {"keg-s", "keg-m"}),
    ("Narážač s bajonetom (typ S)", {"keg-s"}, {"keg-a"}),
    ("Narážač kombi (typ M), nie je univerzálny", {"keg-m"}, set()),
    ("Mini keg 4 l s výčapným kohútom", {"mini-keg"}, set()),
    ("Spojka na narážač F5/8 x 12,7 mm", {"inch-5/8", "line-12.7mm"}, {"line-8mm"}),
    ("Nápojová hadica 9,5 mm s bariérou", {"line-9.5mm"}, set()),
    ("Hadica zo silikónu 13 x 16 mm", {"line-13mm", "silicone"}, {"line-16mm"}),
    ("Redukčný ventil na CO2, závit W21,8", {"co2", "w21.8"}, set()),
    ("Mosadzná redukcia na fľašu G3/4 x W24,32", {"g3/4", "w24.32"}, {"inch-3/4"}),
    ("Plniaci adaptér pre Sodastream, Tr21 x W21,8, mosadz", {"tr21", "w21.8", "sodastream"}, set()),
    ("Výčapná sada s kohútom 1-1/8″ -18UNF a narážačom Ball Lock", {"unf-1-1/8", "ball-lock"}, set()),
    ("Stojanový zátkovač na korunky 26 mm", {"cap-26mm"}, set()),
    ("FermZilla tlaková súprava, nerez", {"fermzilla", "pressure", "stainless"}, set()),
    ("Kohút Nukatap s prípojkou Ball Lock", {"nukatap", "ball-lock"}, set()),
    ("Hadicová spona (svorka) na hrnce, 12-20 mm", set(), {"tri-clamp"}),
])
def test_extract_tags(name, expected, absent):
    tags = set(tx.extract_tags(name))
    assert expected <= tags, tags
    assert not (absent & tags), tags


def test_tags_are_sorted_known_and_unique():
    tags = tx.extract_tags("Sada narážačov Ball Lock 7/16 z nerezu: nápoj aj plyn")
    assert list(tags) == sorted(set(tags))
    assert all(t in tx.TAG_LABELS for t in tags)


def test_keg_coupler_words_need_a_keg_context():
    # "Plochý" is also a flat seal; without a keg word it says nothing.
    assert "keg-a" not in tx.extract_tags("Ploché tesnenie 3/4")


# ----------------------------------------------------------------------
# The tree with counts
# ----------------------------------------------------------------------


def test_tree_with_counts_keeps_empty_branches_out():
    tree = tx.tree_with_counts({"hops": 3, "malts": 2, "kegs": 1}, {"ball-lock": 4, "tc-1.5": 0})
    assert [c["key"] for c in tree["categories"]] == ["ingredients", "kegging"]
    ingredients = tree["categories"][0]
    assert ingredients["count"] == 5
    assert [s["key"] for s in ingredients["subcategories"]] == ["malts", "hops"]
    assert tree["tags"] == [{"key": "ball-lock", "label": "Ball lock", "count": 4}]
    assert tree["version"] == tx.CLASSIFIER_VERSION
