"""Which product an ingredient is, whatever its shop calls it.

"Chmeľ Citra 100 g", "Citra Hopfen" and "Yakima Chief Hops Citra pellets" are
the hop Citra. The names come from the table "Make it mine" uses
(``make_it_mine/equivalents.json``), so the two never disagree; a variety or a
strain the table does not have is known by what is left of its name once the
words every shop adds are taken away.

* a **hop** is its variety: pellets, cones and Cryo are said at each price;
* a **yeast** is one maker's product (SafAle US-05), not all yeasts like it;
* a **malt** is its kind and colour (Pilsner malt), with the maltsters named;
* **sugar, extract, salts and finings** are what the table calls them.

Pure functions; no database.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

from modules.catalogue.category import MILLING
from modules.make_it_mine import equivalents
from modules.product_words import LONG_HOPS, Reading, one_mistake, words_of


@dataclass(frozen=True)
class Identity:
    #: The same for every listing of the product: "hop:citra".
    key: str
    title: str
    #: How alike its listings are: "hop", "malt", "same" or "kind".
    level: str
    maker: Optional[str] = None


# Kinds of thing that have no place on an ingredient's card: the bag is not the hop.
_IS_THE_THING = {
    "hops": frozenset({"hop", None}),
    "malts": frozenset({"malt", "sugar", None}),
    "yeast": frozenset({"yeast", None}),
}
_NOT_THE_HOP = re.compile(
    r" (kakaov|vreck|vrec|sacok|sacek|sack |bag |tube|sitko|spider|extrakt|extract|isohop|tetrahop|sada|set |kit |blend"
    r"|mix |koriand|aromazyme|mach |vakuov|drop )")
_NOT_THE_YEAST = re.compile(
    r" (servomyces|tapanyag|nutri|zivin|lombik|erlenmeyer|pitching|insulating|box |temperature|opti (?:white|red)"
    r"|lallzyme|koji|enzy|bierkit|kit |enhancer|klarung|malocid|malostar)")
_NOT_THE_MALT = re.compile(
    r" (malt pipe|malt screen|maltpipe|malt basket|poukaz|pivark|lopatk|stabiliz|sada |kit |tinktur|knih|" + MILLING +
    r"|pluchy|plevy|rizshej|hulls?|zvyhodn)")

# What a shop adds to a hop's name. Never a variety.
_HOP_NOISE = re.compile(
    r"(?<= )(?:chmel[a-z]*|cmel|cesky|ceske|hops?|hopfen[a-z]*|komlo|pelet[a-z]*|pellet[a-z]*|cones?|yakima"
    r"|chief|usa?|aut|de|ger|uk|nz|cz|sk|au|t|t90|90|type|typ|cryo|lupomax|lupuln2|lupulin|hlavk[a-z]*|whole|leaf"
    r"|pro|bio|organic|bbe|alfa|alpha"
    r"|[a-z]*prvotriedna[a-z]*|z|zo|a|ks|g|kg|mhd|harvest|uroda|sklizen|crop|new|novinka)(?= )")
_YEAST_NOISE = re.compile(
    r"(?<= )(?:dried|dry|liquid|organic|brewing|beer|wine|yeasts?|trockenhefe|flussighefe|kvasn[a-z]*|kvasink[a-z]*"
    r"|szaritott|folyekony|[a-z]*eleszto[a-z]*|premium|craft|series|by|for|pre|pro|s|the|of|tm|next|generation"
    r"|purepitch|activator|pack|smack|homebrew|lab|labs|prebalovane|susene|pivovarsk[a-z]*|vrchne|spodne"
    r"|leziack[a-z]*|psenicne|vinn[a-z]*|ale|lager|sachet|sachets|vreck[a-z]*|bbe|mhd|g|kg|ml|l|ks"
    r"|x|a|in|and|new)(?= )")
_YEAST_MAKERS: Tuple[Tuple[str, str], ...] = (
    ("Mangrove Jack's", r"mangrove"),
    ("Fermentis", r"fermentis|safale|saflager|safbrew|safcider|safspirit|safmead|safoeno"),
    ("Lallemand", r"lallemand|lalbrew|danstar|wildbrew"), ("Lalvin", r"lalvin"), ("Wyeast", r"wyeast"),
    ("White Labs", r"white labs|wlp ?\d"), ("WHC Lab", r"whc"), ("Gozdawa", r"gozdawa"),
    ("Kveik Yeastery", r"kveik yeastery"), ("Vinoferm", r"vinoferm"), ("Erbslöh", r"oenoferm|erbsloh|spirit?ferm"),
    ("Omega Yeast", r"omega"), ("Pinnacle", r"pinnacle"), ("Still Spirits", r"still spirits"),
    ("Brewferm", r"brewferm"), ("Coobra", r"coobra"), ("Alcotec", r"alcotec"), ("Alcoferm", r"alcoferm"),
    ("Angel", r"angel"), ("Mr. Malt", r"mr\.? ?malt"),
)
_MAKER_WORDS = re.compile(
    r"(?<= )(?:mangrove|jacks?|fermentis|saf[a-z]+|lallemand|lalbrew|danstar|wildbrew|lalvin|wyeast|white|whc|gozdawa"
    r"|kveik yeastery|vinoferm|oenoferm|erbsloh|spirit?ferm|omega|pinnacle|still spirits|brewferm|coobra|alcotec"
    r"|alcoferm|angel)(?= )")

_BEST_BEFORE = re.compile(r"(?<= )(?:bbe|mhd|best before|minosegmegorzo)\b.*$")
_YEAR = re.compile(r"(?<= )20[12]\d(?= )")
_SIZE = re.compile(r"(?<![\d./])(?:\d+ ?x ?)?\d+(?:[./]\d+)? ?(?:kg|gr|g|dkg|ml|cl|l|ks|pcs|lbs?|oz)\.?(?= )")
# A shop's own footnote: "Citra⁸".
_SUPERSCRIPT = re.compile("[\u00b2\u00b3\u00b9\u2070-\u2079]")


def plain_name(name: Optional[str]) -> str:
    """A name as this module reads it: without signs, best-before dates, years
    and pack sizes, a space at both ends."""
    text = words_of(re.sub("[\u2122\u00ae\u00a9]", " ", _SUPERSCRIPT.sub("", html.unescape(name or ""))))
    text = re.sub(r"(?<=[a-z])(?=\d+ ?(?:kg|g) )", " ", text)
    text = _BEST_BEFORE.sub(" ", text)
    return " " + " ".join(_YEAR.sub(" ", _SIZE.sub(" ", text)).split()) + " "


def _words_left(text: str, *noise: "re.Pattern[str]") -> str:
    for pattern in noise:
        # Twice: two neighbours share the space between them.
        text = " " + " ".join(pattern.sub(" ", pattern.sub(" ", text)).split()) + " "
    return re.sub(r"[/.]", " ", text).strip()


def _titled(words: str) -> str:
    return " ".join(w.upper() if any(c.isdigit() for c in w) else w.capitalize() for w in words.split())


@lru_cache(maxsize=None)
def _hop_title(key: str) -> str:
    return (equivalents.group(equivalents.HOP, key) or {}).get("name") or _titled(key)


# Spellings the table does not have, as a shop writes them.
_HOP_SPELLINGS: Dict[str, str] = {
    "nuget": "nugget", "melon": "huell-melon", "hull melon": "huell-melon", "dorado": "el-dorado",
    "eldorado": "el-dorado",
    "blanc": "hallertau-blanc", "mandarina": "mandarina-bavaria", "idaho7": "idaho-7", "krush hbc586": "krush",
    "krush hbc 586": "krush", "hbc 586": "krush", "whitbread": "wgv", "sauvin": "nelson-sauvin", "zatecky": "saaz",
}


@lru_cache(maxsize=None)
def _hop_mistyped(words: str) -> Optional[str]:
    """"Calista" and "Warior" are Callista and Warrior."""
    if len(words) < 6:
        return None
    return next((hop["key"] for hop in equivalents.table()["hops"]
                 if one_mistake(words, equivalents.norm(hop["name"]))), None)


# "Yakima Chief Hops Citra Cryo": who packed it, and a form it is sold in.
_CONCENTRATED = re.compile(r"(?<= )(?:cryo|lupomax|lupuln2|lupulin)(?= )")
_PACKED_AS = re.compile(r"(?<= )(?:yakima chief|hops?|hopfen)(?= )")
# In front of or behind the name of a variety, these make another one of it: Super Galena, Saaz Late.
_ANOTHER_VARIETY = frozenset("super new late early shine special brilliant comfort select noble".split())


def _names_it(variety: str, key: str) -> bool:
    """Whether ``variety`` is one of the names of a hop of the table."""
    hop = equivalents.group(equivalents.HOP, key) or {}
    return any(variety in equivalents.norm(name) for name in (hop.get("name"), *hop.get("aliases", ())))


# A spice in the shop's hop section.
_OTHER_KINDS = frozenset({"flavour", "finings", "water", "nutrient", "enzyme", "cleaner"})


def _hop(name: str, reading: Reading) -> Optional[Identity]:
    text = plain_name(name)
    if _NOT_THE_HOP.search(text):
        return None
    varieties = reading.props.get("variety", ())
    as_hop = _CONCENTRATED.sub(" ", text)
    bare = _PACKED_AS.sub(" ", _PACKED_AS.sub(" ", as_hop))
    if equivalents.not_a_hop(as_hop) or equivalents.two_in_one(name) or len(equivalents.hops_in(bare)) > 1:
        return None
    match = equivalents.classify(equivalents.HOP, name) or equivalents.classify(equivalents.HOP, bare)
    left = _words_left(text, _HOP_NOISE)
    if match:
        others = [variety for variety in varieties if not _names_it(variety, match.key)]
        if len(others) == 1 and others[0] in LONG_HOPS:
            return Identity("hop:" + others[0].replace(" ", "-"), _titled(others[0]), "hop")
        if others:
            return None
        if not any(word in _ANOTHER_VARIETY and not _names_it(word, match.key) for word in left.split()):
            return Identity(f"hop:{match.key}", _hop_title(match.key), "hop")
        varieties = ()
    known = _HOP_SPELLINGS.get(left) or _hop_mistyped(left)
    if known and equivalents.group(equivalents.HOP, known):
        return Identity(f"hop:{known}", _hop_title(known), "hop")
    if len(varieties) > 1 or _OTHER_KINDS & set(reading.also):
        return None
    if varieties:
        left = varieties[0]
    if not left or len(left) > 40:
        return None
    return Identity("hop:" + left.replace(" ", "-"), _titled(left), "hop")


# "Kvasnice PAY7 10 g": a maker's yeast packed again by a shop, without the maker's name.
_YEAST_BY_ITS_NAME: Tuple[Tuple[str, str, str], ...] = (
    (r"us west coast|uswc", "uswc", "US West Coast (USWC)"),
    (r"cp ?18|czech pils(?:ner)? 18", "cp18", "Czech Pils 18 (CP18)"),
    (r"pay ?7|pure ale 7", "pay7", "Pure Ale 7 (PAY7)"),
)
# The makers' own numbers: "M 54" is M54 and "SafCider AB-1" AB-1.
_NUMBERED_YEAST = re.compile(
    r"(?<= )(ab|m|aw|bv|cl|cr|cy|ma|r|sn|vr|hg|gr|fd|usw|c|wff|oga|bw|w|ldn)[ -]?(\d{1,3})(?= )")


def _yeast_maker(text: str) -> Optional[str]:
    return next((maker for maker, words in _YEAST_MAKERS if re.search(rf"(?<= )(?:{words})", text)), None)


def _yeast_key(member: dict, members: List[dict]) -> str:
    key = f"yeast:{equivalents.norm(member['maker'])}:{equivalents.norm(member['code'])}".replace(" ", "-")
    # Two with the very same number: WLP001 comes liquid and dry.
    two = len({one["form"] for one in members if (one["maker"], one["code"]) == (member["maker"], member["code"])}) > 1
    return f"{key}:dry" if two and member["form"] == "dry" else key


def _forms_of(member: dict, members: List[dict]) -> List[dict]:
    """The liquid and the dry yeast a lab sells under one number, or only this one."""
    def number(one: dict) -> Tuple[str, str]:
        return one["maker"], equivalents.norm(one["code"]).removesuffix("dry")

    return [one for one in members if number(one) == number(member)]


def replaced_by(key: Optional[str]) -> List[Tuple[str, str]]:
    """(key of a product, "same" or how near it is) for what can take the
    place of ``key``, the nearest first: the swaps "Make it mine" knows, and
    for a yeast the same strain of other makers."""
    kind, _, name = (key or "").partition(":")
    if kind == "yeast":
        for one in equivalents.table()["yeasts"]:
            members = list(dict.fromkeys(_yeast_key(member, one["members"]) for member in one["members"]))
            if key in members:
                return [(member, "same") for member in members if member != key]
        return []
    of = {"hop": equivalents.HOP, "malt": equivalents.FERMENTABLE, "sugar": equivalents.FERMENTABLE,
          "misc": equivalents.MISC}.get(kind)
    if of is None or not equivalents.group(of, name):
        return []
    found = []
    for swap in equivalents.swaps(of, name):
        if of == equivalents.FERMENTABLE:
            kind = "sugar" if swap["key"] in _SUGARS else "malt"
        found.append((f"{kind}:{swap['key']}", swap.get("fit") or "close"))
    return found


def _yeast(name: str, maker: Optional[str], reading: Reading, liquid: Optional[bool]) -> Optional[Identity]:
    text = plain_name(re.sub(r"(?<=[a-z])TM\b", " ", name))
    if _NOT_THE_YEAST.search(text):
        return None
    by = _yeast_maker(text) or _yeast_maker(words_of(maker))
    numbered = _NUMBERED_YEAST.search(text)
    member = equivalents.yeast_member(name, maker=maker)
    if not member and numbered and (by in (None, "Mangrove Jack's") and numbered[1] == "m"):
        member = equivalents.yeast_member(f"Mangrove Jack's M{numbered[2]}")
    if member:
        group, one = member
        members = equivalents.group(equivalents.YEAST, group)["members"]
        forms = _forms_of(one, members)
        one = next((other for other in forms if other["form"] == ("dry" if liquid is False else "liquid")), one)
        title = one["name"] if one["code"].lower() in one["name"].lower() else f"{one['name']} ({one['code']})"
        if len(forms) > 1 and one["form"] == "dry" and "dry" not in title.lower():
            title += ", dry"
        return Identity(_yeast_key(one, members), title, "same", one["maker"])
    if by in (None, "Gozdawa"):
        for words, key, title in _YEAST_BY_ITS_NAME:
            if re.search(rf"(?<= )(?:{words})(?= )", text):
                return Identity(f"yeast:gozdawa:{key}", title, "same", "Gozdawa")
    strains = reading.props.get("strain", ())
    left = _words_left(text, _YEAST_NOISE, _MAKER_WORDS)
    what = strains[0] if len(strains) == 1 else " ".join(sorted(left.split()))
    if numbered and by in ("Fermentis", "Mangrove Jack's"):
        what = f"{numbered[1]}-{numbered[2]}"
    if not by or not what or len(what) > 60:
        return None
    brand = re.search(r"(?<= )saf(?:cider|spirit|mead|oeno)(?= )", text)
    if numbered and brand:
        title = f"Saf{brand[0][3:].capitalize()} {what.upper()}"
    else:
        title = _titled(left) if left else what.upper()
    return Identity(f"yeast:{equivalents.norm(by)}:{what}".replace(" ", "-"), title, "same", by)


def _malt(name: str, maker: Optional[str]) -> Optional[Identity]:
    if _NOT_THE_MALT.search(plain_name(name)):
        return None
    match = equivalents.classify(equivalents.FERMENTABLE, name, maker=maker)
    if not match or not match.sure or match.key in _SUGARS:
        return None
    return Identity(f"malt:{match.key}", equivalents.group(equivalents.FERMENTABLE, match.key)["name"], "malt")


@lru_cache(maxsize=None)
def names_of(key: Optional[str]) -> str:
    """The other names of a product, to find it by: "EKG", "sadrovec". Those of
    what is only as good (another lab's yeast, another maltster's malt) are not."""
    kind, _, name = (key or "").partition(":")
    if kind == "yeast":
        return next((f"{member['name']} {member['code']}" for one in equivalents.table()["yeasts"]
                     for member in one["members"] if _yeast_key(member, one["members"]) == key), "")
    table = {"hop": equivalents.HOP, "malt": equivalents.FERMENTABLE, "sugar": equivalents.FERMENTABLE,
             "misc": equivalents.MISC}.get(kind)
    group = table and equivalents.group(table, name)
    return " ".join([group["name"], *group.get("aliases", ()), *group.get("words", ())]) if group else ""


_SUGARS = frozenset({
    "sugar-white", "candi-clear", "candi-dark", "syrup-light", "candi-syrup-dark", "candi-syrup-black", "cane-raw",
    "dextrose", "lactose", "extract-liquid", "extract-dry", "honey"})
_MISC_KINDS = frozenset({"water", "finings", "nutrient", "sugar", "flavour", "oak", "enzyme"})


def _other_ingredient(name: str, maker: Optional[str], reading: Reading) -> Optional[Identity]:
    if reading.kind in ("sugar", "extract"):
        match = equivalents.classify(equivalents.FERMENTABLE, name, maker=maker)
        if match and match.sure and match.key in _SUGARS and not match.key.startswith("extract"):
            title = equivalents.group(equivalents.FERMENTABLE, match.key)["name"]
            return Identity(f"sugar:{match.key}", title, "kind")
    if reading.kind in _MISC_KINDS and not reading.is_set:
        match = equivalents.classify(equivalents.MISC, name)
        if match and match.sure and match.key not in ("acidulated-malt", "oak-chips"):
            return Identity(f"misc:{match.key}", equivalents.group(equivalents.MISC, match.key)["name"], "kind")
    return None


def ingredient(
    name: Optional[str], subcategory: Optional[str], maker: Optional[str], reading: Reading,
    liquid: Optional[bool] = None,
) -> Optional[Identity]:
    """The product an ingredient is, or None when its name does not say.
    ``liquid`` is what is known of a yeast's form."""
    if not name or equivalents.is_kit(name) or reading.is_set:
        return None
    if subcategory == "hops":
        return _hop(name, reading)
    if subcategory == "yeast":
        return _yeast(name, maker, reading, liquid)
    if subcategory == "malts":
        return _malt(name, maker) or _other_ingredient(name, maker, reading)
    if subcategory in ("sugars-extracts", "additives", "water-treatment"):
        return _other_ingredient(name, maker, reading)
    return None
