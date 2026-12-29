"""Moving a listing its shop put in the wrong section.

Our categories come from the shop's own sections first
(``modules/product_taxonomy.py``), and shops are not tidy: a beer kit among
the sugars, a drip tray among the finings, seals in ten places. When the name
says plainly what a thing is, the name decides. When both are fair (a party
tap with a coupler is at home in two places), the shop's section stays.

Pure functions; no database.
"""

from __future__ import annotations

import re
from typing import Dict, Optional, Tuple

from modules.make_it_mine.equivalents import is_kit
from modules.product_words import Reading, words_of

INGREDIENTS = frozenset({
    "malts", "hops", "yeast", "sugars-extracts", "additives", "water-treatment", "beer-kits"})
_NOT_KITS = INGREDIENTS - {"beer-kits"}

# The milling itself, and not malt that is milled for you ("včetně šrotování").
MILLING = r"(?<!vcetne )(?<!vratane )(?<! s )(?<! so )(?<! se )srotovani"

# Among the ingredients, by words of the name: (words, from any of these, to).
# The first that fits decides.
_BY_WORDS: Tuple[Tuple["re.Pattern[str]", frozenset, str], ...] = tuple(
    (re.compile(rf"(?<= )(?:{words})"), frozenset(where), to) for words, where, to in (
        (r"poukaz|poukaz[a-z]* v hodnote|gift card|voucher", INGREDIENTS, "gifts"),
        (r"pivarka|tajemstvi domaciho", INGREDIENTS, "books-courses"),
        (MILLING, {"malts"}, "milling"),
        (r"(?:lifting|removable) handle|malt ?pipe", {"malts"}, "brewing-accessories"),
        (r"varne vrecko|varny sacek|hop drop kit", {"hops"}, "brewing-accessories"),
        (r"odkvapk", INGREDIENTS, "drip-trays"),
        (r"(?:[a-z]+ ){0,2}erlenmeyer", INGREDIENTS, "lab-equipment"),
        (r"mladinov[a-z]* (?:[a-z]+ ){0,2}konc|bierkit|beer ?kit(?! enhancer)|(?:apfel)?weinkit|cider kit",
         _NOT_KITS, "beer-kits"),
        (r"servomyces|yeast nutrition|yeastlife|yeast nutrient|hefenahrstoff|zivna sol", {"yeast"}, "additives"),
        (r"protafloc|irsky mach|irish moss|vin brite|aromazyme|koriander|korenie|pomarancova kora|klarung",
         {"hops", "malts"}, "additives"),
        (r"ryzove pluchy|rice hulls", {"malts"}, "additives"),
        (r"sladov[a-z]* vytazok|malzextrakt|maltextract|malt extract|spraymalt|kandiszucker", {"malts"},
         "sugars-extracts"),
    ))
# A malt extract sold together with yeast or hops is a kit to brew from.
_WITH_THE_REST = re.compile(r"(?<= )(?:kvasnic|yeast|hefe(?!wei)|chmel|cmel)[a-z]*")

# "Muntons Premium Scottish Heavy Ale" among the sugars is a tin to brew a beer from.
_A_BEER = re.compile(
    r"(?<= )(?:pivo|ale|lager|stout|porter|pils|pilsner|pilsener|bitter|ipa|cider|weizen|hefeweizen"
    r"|wheat beer|tripel|dubbel|saison|bock|kriek|blonde?|beer)(?= )")
_AN_EXTRACT = re.compile(
    r"(?<= )(?:[a-z]*malz?t?extra[ck]t[a-z]*|extra[ck]t|spray ?malt|vytazok|vytazek|maltoz[a-z]*|enhancer"
    r"|posilovac|drops|cukor|cukr[a-z]*|sugar|(?:malto?)?dextr[a-z]*|glu[ck]o[sz][a-z]*|lakto[sz][a-z]*|lactose"
    r"|sirup|syrup|candi|kandis[a-z]*|foamsol|compac|liquid malt|dme|lme)(?= )")

# By what the name says it is (``KINDS`` in product_words.py): (kind, from) -> to.
_BY_KIND: Dict[str, Tuple[str, str]] = {
    "seal": ("co2-regulators threaded-fittings couplers taps quick-connectors pressure-fermentation tri-clamp "
             "fermenter-accessories filtration cleaning-tools bottle-fillers keg-accessories other-misc", "seals"),
    "driptray": ("taps kegerators other-misc spare-parts", "drip-trays"),
    "gauge": ("co2-regulators other-misc keg-accessories", "pressure-gauges"),
    "controller": ("thermometers other-misc", "temperature-control"),
    "stirplate": ("fermenter-accessories other-misc", "lab-equipment"),
    "clip": ("quick-connectors threaded-fittings hoses other-misc", "clamps-tools"),
    "airlock": ("wine-cider-crafts pressure-fermentation other-misc", "fermenter-accessories"),
    "bung": ("other-misc", "fermenter-accessories"),
    "ballvalve": ("other-misc", "valves"),
    "checkvalve": ("other-misc", "valves"),
    "paddle": ("other-misc", "brewing-accessories"),
    "threaded": ("other-misc", "threaded-fittings"),
    "pushfit": ("other-misc", "quick-connectors"),
    "gas": ("kegerators other-misc", "co2-regulators"),
    "bottle": ("caps-closures other-misc", "bottles-cans"),
    "press": ("milling other-misc", "wine-cider-crafts"),
    "hose": ("fermenter-accessories other-misc", "hoses"),
    "thermometer": ("other-misc", "thermometers"),
    "hydrometer": ("other-misc", "gravity"),
    "pump": ("other-misc", "pumps"),
    "cleaner": ("other-misc", "cleaners-sanitisers"),
    "brush": ("other-misc", "cleaning-tools"),
}
# "Flip-top closure with red rubber seal" and "drying rack with drip tray".
_CLOSURE = re.compile(r"(?<= )(?:closures?|fastrack|syphon|siphon|dip tube)(?= )")


def corrected(name: Optional[str], subcategory: Optional[str], reading: Reading) -> Optional[str]:
    """Where the listing belongs when its name says plainly that it is not
    ``subcategory``; None when it is fine where it is."""
    text = words_of(name)
    if subcategory in INGREDIENTS:
        for words, where, to in _BY_WORDS:
            if subcategory in where and words.search(text) and to != subcategory:
                if to == "sugars-extracts" and _WITH_THE_REST.search(text):
                    return "beer-kits"
                return to
        if subcategory in ("malts", "sugars-extracts") and is_kit(name) \
                and not re.search(r" (?:vodk|enhancer|posilovac)", text):
            return "beer-kits"
        if subcategory == "sugars-extracts" and _A_BEER.search(text) and not _AN_EXTRACT.search(text):
            return "beer-kits"
        if subcategory == "malts" and " slad" in text and _WITH_THE_REST.search(text):
            return "beer-kits"
        return None
    if reading.kind == "gauge" and "regulator" in reading.also:
        return None  # "CO2 regulator with two gauges"
    where, to = _BY_KIND.get(reading.kind or "", ("", ""))
    if subcategory in where.split() and not _CLOSURE.search(text):
        return to
    return None
