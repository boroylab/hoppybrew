"""Which listings of different shops are the same thing, when only their names say so.

A tap, a hose or a beer kit has no variety to know it by, and the shops write
its name in five languages. Two names are read with one list of words
("naražeč", "disconnect" and "csatlakozó" are one word), weighed by how rare
their words are, and then held against each other's facts: a size, a thread, a
side, a material or a keg system that differs says they are two products,
however alike the names are.

A match has to be each shop's best for the other. When in doubt they stay
apart: a card with one shop is no harm, a price for another thing is.

Pure functions; no database.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Dict, FrozenSet, List, Optional, Sequence, Set, Tuple

from modules.catalogue.identity import plain_name
from modules.product_words import one_mistake, words_of
from modules.wanted_item_cost import fractions_as_decimals

# One word per thing, whatever the language. The words are as ``plain_name`` gives them.
_ONE_WORD: Dict[str, str] = {
    "disconnect": "narazec narazac narazace narazaca naraz csatlakozo coupler couplers disconnects csapolofej",
    "liquid": "napoj beer pivo italoldali napojovy tekuty tekuta tekute folyekony flussig",
    "gas": "plyn gazoldali plynovy",
    "fitting": "spojka spojky rychlospojka connector joiner adapter adaptor",
    "elbow": "rohova koleno kolienko konyok",
    "straight": "prima priama egyenes",
    "stem": "vsuvka vsuvkou",
    "reducer": "redukcni redukcna redukce redukcia reducing szukito",
    "valve": "ventil szelep",
    "tap": "kohout kohut kohuta kohouta kohutu kohoutu kohouty kohuty kohutami pipa pipu pipy faucet sorcsap taps",
    "ball": "gulovy kulovy golyos",
    "check": "zpetna spatna zpetny spatny",
    "hose": "hadice hadica hadici hadicu tubing tomlo schlauch",
    "seal": "tesneni tesnenie gasket tomites dichtung gaskets seals",
    "lid": "vicko viecko vicka viecka poklice poklica fedel",
    "keg": "kyveta kyvety kyvete kyvetu sud suda sudu hordo kegs",
    "set": "sada sady kit keszlet komplet suprava",
    "stainless": "nerezova nerezovy nerezove nerez ss sst rozsdamentes inox",
    "brass": "mosaz mosadz mosazna mosadzna",
    "plastic": "plastovy plastova plast muanyag",
    "silicone": "silikon silikonova silikonove silikonovy szilikon",
    "black": "cerny cierny cerna cierna fekete",
    "grey": "sedy seda sivy gray szurke",
    "white": "bily biely bila biela feher",
    "red": "cerveny cervena piros",
    "blue": "modry modra kek",
    "yellow": "zlty zluty zlta zluta",
    "dispensing": "vycepni vycapny vycapna vycepniho vycapneho tapping",
    "tower": "stojan stlp torony",
    "flat": "plochy flach",
    "bayonet": "bajonet korb",
    "combi": "kombi",
    "thermometer": "teplomer homero",
    "hydrometer": "hustomer hustomery",
    "refractometer": "refraktometer refraktometr",
    "scale": "vaha merleg",
    "chiller": "chladic chladici chladiaca chladiaci huto",
    "coil": "smycka slucka spirala",
    "bottle": "lahev flasa lahve lahvi flase flasi flasu flias flaska lahvicka palack bottles uveg",
    "pump": "cerpadlo szivattyu",
    "insulation": "izolacni izolacny hoszigetelo",
    "barb": "vyvodka trn",
    "thread": "zavit zavitem zavitom menetes",
    "outer": "vnejsim vonkajsim kulso",
    "inner": "vnitrnim vnutornym belso",
    "sanitary": "sanitacni sanitacny sanitacna",
    "fermentation": "kvasna kvasnej kvasny fermentacny fermentacna fermenter kvasne",
    "spare": "nahradni nahradna nahradny",
    "filter": "filtr filtru szuro",
    "nut": "matice matica anya",
    "union": "sroubeni srobenie srobenia",
    "clip": "prichytka spona bilincs clamp",
    "brush": "kartac kefa kefka kefe",
    "gauge": "manometr manometer nyomasmero",
    "holder": "drzak drziak",
    "key": "klic kluc kulcs",
    "safety": "poistny pojistny pojistneho poistneho pojistnym poistnym biztonsagi",
    "pressure": "tlaku tlakova tlakovy nyomas",
    "opener": "otvirak otvarac",
    "heating": "topny topna vyhrevny vyhrevna",
    "cap": "korunka korunky korunkove korunkovy uzavery uzaver caps kupak",
    "concentrate": "koncentrat beerkit beerkits",
    "bag": "vrecko sacek sacok",
    "handle": "madlo rukovat",
    "regulator": "nyomascsokkento",
    "agent": "prostredek prostriedok",
    "washing": "umyvaci umyvacia myci",
    "steel": "acel ocel ocelovy",
    "kettle": "ust hrniec hrnec",
    "screw": "skrutka sroub",
    "bushing": "priechodka pruchodka",
    "assembly": "zostava sestava",
    "ring": "kruzok krouzek gyuru",
    "pocket": "vreckova kapesni zsebmerleg",
    "closing": "uzatvaracia uzaviraci",
    "sightglass": "priehladitko pruhleditko priezor",
    "dry": "suseny susena susene suchy sucha szaraz trocken",
    "light": "svetly svetla svetle vilagos hell",
    "dark": "tmavy tmava tmave sotet dunkel donker",
    "amber": "jantar jantarovy jantarova",
    "extract": "extrakt vytazok vytazek kivonat extrakte",
    "malt": "sladovy sladova sladove malz malata",
}
_WORD_OF = {word: one for one, words in _ONE_WORD.items() for word in words.split()}

# Says nothing about which product it is.
_SMALL = frozenset(
    "pre pro na s so se a k ku do z ze zo ve v vc vcetne vratane with for the of and incl bsp nc x brew "
    "brewtech tm new gen i nebo alebo osobny odber typ type az od by in on or und fur mit es ks pcs pc zlava "
    "kodom novinka vyhodna vyhodne ponuka balenie balik nlfr ende nl fr".split())
_REDUCING_VALVE = re.compile(r"\bredukcn[a-z]* ventil[a-z]*")
_ENDINGS = re.compile(r"(ymi|ami|ach|emu|eho|ova|ovy|ove|ych|ym|om|em|ou|ie|y|a|e|i|u|o)$")

# A maker's own number, in the names of several shops.
_PART_NUMBER = re.compile(
    r"(?<![a-z0-9])(a[a-z]{1,6}\d{4,8}[a-z]{0,2}|itc[- ]?\d{3}|kl ?\d{5}|mk ?\d|stc[- ]?\d{3,4}"
    r"|jr ?- ?\d+)(?![a-z0-9])")
_NUMBER = re.compile(r"(?<![\d./])\d+(?:\.\d+)?(?:/\d+)?")
# "9.5 mm (3/8)" says the same twice.
_SAID_AGAIN = re.compile(r"\(\s*(?:\d+/\d+|\d+(?:[.,]\d+)?)\s*(?:\"|''|″|mm|cm)?\s*\)")

# "19 l", "0,5l", "2 x 500 g", "100 ks": how much is in it, or how big it is.
_AMOUNT = re.compile(
    r"(?<![\d./])(?:(\d+) ?x ?)?(\d+(?:[.,]\d+)?) ?"
    r"(kg|gr|g|dkg|ml|cl|dl|l|ltr|liter|litres?|litrov[a-z]*|ks|pcs|pieces|db|stuck|stk)\.?(?![a-z0-9])")
# "1,000 pcs", "1.000 Stück" and "10 000 ks".
_THOUSANDS = re.compile(r"(?<![\d.,])([1-9]\d{0,2})(?:[,.](\d{3})| (000))(?= ?(?:pcs|ks|pieces|db|st))", re.I)
_IN_UNITS = {"kg": ("g", 1000), "gr": ("g", 1), "g": ("g", 1), "dkg": ("g", 10), "ml": ("ml", 1), "cl": ("ml", 10),
             "dl": ("ml", 100)}
_PIECES = frozenset({"ks", "pcs", "pieces", "db", "stuck", "stk"})
# Read as facts: that only one name has them is weighed there.
_FACT_WORDS = frozenset(
    "liquid gas straight elbow stainless brass plastic silicone black grey white red blue yellow flat bayonet combi "
    # A tap is always one to draw beer with.
    "outer inner dispensing".split())
#: Used up and bought again: another size is another pack of the same product.
#: Of anything else (a keg, a gas bottle, a beer kit) it is another product.
USED_UP = frozenset({"cleaner", "cap", "cork", "finings", "sugar", "water", "nutrient", "enzyme", "flavour", "oak"})


def amounts(name: str) -> Dict[str, FrozenSet[float]]:
    """The weights, volumes and numbers of pieces a name gives, in g, ml and pcs."""
    found: Dict[str, Set[float]] = defaultdict(set)
    for times, number, unit in _AMOUNT.findall(words_of(fractions_as_decimals(_THOUSANDS.sub(r"\1\2\3", name)))):
        measure, factor = ("pcs", 1) if unit in _PIECES else _IN_UNITS.get(unit, ("ml", 1000))
        value = float(number.replace(",", ".")) * factor
        if times and measure != "pcs":
            found["pcs"].add(float(times))
        # One piece is what everything is sold by.
        if (measure, value) != ("pcs", 1.0):
            found[measure].add(round(value, 2))
    return {measure: frozenset(values) for measure, values in found.items()}


def _facts(**values: Dict[str, str]) -> Dict[str, List[Tuple[str, "re.Pattern[str]"]]]:
    return {name: [(value, re.compile(words)) for value, words in found.items()] for name, found in values.items()}


_LIGHT = r"\blight\b(?! (?:toast|blue|green))|\bsvetl|\bvilagos|\bhell(?:e[rs]?)?\b|\bblond"
_DARK = r"\bdark|\btmav|\bsotet|\bdunk[el]|\bdonker"

# Two that both say one of these must agree on it.
_FACTS = _facts(
    side={"beer": r"napoj|\bbeer|italoldal|\bliquid|\bciern|\bcerny",
          "gas": r"\bplyn|\bgas\b|gazoldal|\bsed[ya]\b|\bgrey"},
    thread={"F": r"\bf ?\d/\d|\bfemale|vnitrn|vnutorn", "M": r"\bm ?\d/\d|\bmale|vnejs|vonkajs"},
    material={"stainless": r"nerez|stainless|\bss\b|\bsst\b|rozsdam|inox", "plastic": r"plast|muanyag|\bpvc\b",
              "brass": r"mosa[dz]|brass|sargarez", "silicone": r"sili[kc]"},
    system={"ball": r"ball ?lock", "pin": r"pin ?lock", "A": r"ploch|\bflach|\bflat\b|\ba type|\btype? a\b",
            "S": r"ba[jy]onet|\bkorb|\bs type|\btype? s\b", "M": r"\b[ck]ombi|\bm type|\btype? m\b",
            "D": r"sankey|\bd type|\btype? d\b", "keykeg": r"keykeg"},
    shape={"elbow": r"\broh|kolen|elbow|konyok", "tee": r"\bt\b|\by\b|rozdvoj|\btee\b",
           "straight": r"\bprim[aey]|priam|straight|joiner"},
    colour={"white": r"\bbil[yae]|\bbiel|\bwhite", "black": r"\bcern[yae]|\bciern|\bblack", "gold": r"\bzlat|\bgold",
            "copper": r"\bmedi|\bcopper", "red": r"\bcerven|\bred\b", "blue": r"\bmodr|\bblue",
            "yellow": r"\bzl[ut][ty]|yellow",
            "green": r"zelen|\bgreen"},
    shade={"light": _LIGHT, "dark": _DARK, "amber": r"\bamber|\bjantar"},
    state={"dry": r"\bdry\b|\bdried|\bsusen|trocken|szaraz|spray ?malt|\bdme\b|v prasku",
           "liquid": r"\bliquid|\btekut|flussig|folyekony|\blme\b|s[iy]rup"},
    toast={"light": r"light toast|jemne", "medium": r"medium toast|stredn", "heavy": r"heavy toast|siln"},
    generation={"3": r"\bgen\.? ?3|\bg3\b", "4": r"\bgen\.? ?4|\bg4\b", "2": r"\bgen\.? ?2|\bg2\b"},
    beer={"stout": "stout", "pils": r"pils|lager|leziak|lezak", "wheat": r"wheat|psen|weizen|weiss|buza",
          "ipa": r"\bipa\b",
          "cider": "cider|jablk", "bitter": "bitter", "porter": "porter", "saison": "saison", "amber": "amber|jantar",
          "tripel": "trip[pe]l", "dubbel": "dubbel|double", "abbey": "abb[ea]y|abdij"},
)
# And one that says it while the other does not is a little less likely the same: in hundredths.
_SAID_BY_ONE = {"side": 6, "thread": 6, "shape": 6, "colour": 6, "system": 10, "generation": 12, "toast": 12,
                "beer": 12, "material": 4, "shade": 12, "state": 6}
_ONLY = {
    "set": re.compile(r"\bsad[ay]\b|\bset\b|komplet|keszlet|\+"),
    "part": re.compile(r"nahradn|\bspare|\bpr[eo]\b|\bfor\b|\bk[eu]?\b|\bfur\b|alkatresz"),
    "flow": re.compile(r"\bfc\b|kompenz|flow control"),
    "smart": re.compile(r"connect\b|\brapt\b"),
    "with": re.compile(r" (?:s|so|se|with|mit|met) "),
    "model": re.compile(r"\b(?:plus|max|xl|lite|mini|junior|twin|double|dual)\b"),
}
_ONLY_COSTS = {"set": .10, "part": .10, "flow": .14, "smart": .14, "with": .08, "model": .14}

# What only one of two says of these, makes them two products: second-hand,
# "without a hole", with WiFi, with temperature compensation.
_NOT_THE_SAME = tuple(map(re.compile, (
    r"\b(?:used|second ?hand|pouzit[a-z]*|gebraucht[a-z]*|hasznalt|refurbished|repasovan[a-z]*|bazar[a-z]*)\b",
    r"\b(?:without|bez|ohne|nelkul|zonder)\b",
    r"\b(?:wi-? ?fi|bluetooth)\b", r"\batc\b",
)))
# "Type G", "G-type": a letter is a type of its own, of a keg coupler or a camlock.
_LETTER = re.compile(r"\btype? ([a-z])\b|\b([a-z]) type?\b")
# "Lid for a fermenter" is a lid, "fermenter with a lid" is a fermenter.
_FOR = re.compile(r" (?:pre|pro|for|fur|k|ku|ke|voor) ")
_WITH = re.compile(r" (?:s|so|se|with|mit|met|incl|vcetne|vratane) ")

_SIZE_SAID_BY_ONE = .05

#: How alike two names must be, from 0 to 1.
ALIKE = .70
_MAX_PRICE_RATIO = 2.6
_DEAR = 1.7
_CANDIDATES = 40
_COMMON = 900


@dataclass
class Named:
    """One listing, as it is compared."""

    id: int
    shop: int
    name: str
    kind: Optional[str] = None
    eur: Optional[float] = None
    codes: Tuple[str, ...] = ()
    # Read from the name.
    words: Counter = field(default_factory=Counter)
    text: str = ""
    numbers: Counter = field(default_factory=Counter)
    facts: Dict[str, FrozenSet[str]] = field(default_factory=dict)
    only: FrozenSet[str] = frozenset()
    letters: FrozenSet[str] = frozenset()
    not_the_same: Tuple[bool, ...] = ()
    # What it is when it is for another thing, and what it is without what comes with it.
    for_another: FrozenSet[str] = frozenset()
    itself: FrozenSet[str] = frozenset()
    parts: FrozenSet[str] = frozenset()
    amounts: Dict[str, FrozenSet[float]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        text = plain_name(_SAID_AGAIN.sub(" ", self.name))
        self.amounts = amounts(self.name)
        self.parts = frozenset(re.sub(r"[ -]", "", code) for code in _PART_NUMBER.findall(text)) | frozenset(self.codes)
        bare = _PART_NUMBER.sub(" ", text)
        self.numbers = Counter(n if "/" in n else f"{float(n):g}" for n in _NUMBER.findall(bare))
        self.facts = {name: frozenset(v for v, p in values if p.search(text)) for name, values in _FACTS.items()}
        self.only = frozenset(name for name, pattern in _ONLY.items() if pattern.search(text))
        self.letters = frozenset(a or b for a, b in _LETTER.findall(text))
        self.not_the_same = tuple(bool(pattern.search(text)) for pattern in _NOT_THE_SAME)
        its_for, its_with = _FOR.search(bare), _WITH.search(bare)
        self.for_another = frozenset(_words(bare[:its_for.start()])) if its_for else frozenset()
        self.itself = frozenset(_words(bare[:its_with.start()] if its_with else bare))
        words = _words(bare)
        self.words = Counter(words)
        self.text = " ".join(words)


def _stem(word: str) -> str:
    return _WORD_OF.get(word) or (_ENDINGS.sub("", word) if len(word) > 5 else word)


def _words(text: str) -> List[str]:
    text = _REDUCING_VALVE.sub("regulator", text)
    return [_stem(word) for word in re.sub(r"[^a-z0-9]+", " ", text).split()
            if word not in _SMALL and len(word) > 1 and not word.isdigit()]


def _alike(one: str, other: str) -> bool:
    """One word, in two spellings or two languages near each other."""
    mine, theirs = _pieces(one), _pieces(other)
    return len(one) > 4 and one_mistake(one, other) or 2 * len(mine & theirs) >= .6 * (len(mine) + len(theirs))


def _another_word(a: Named, b: Named) -> bool:
    """Whether their names are the same but for one word, which is another
    word: raspberry and strawberry, French and American oak."""
    mine, theirs = (
        [word for word in one.words if word not in other.words and word not in _FACT_WORDS
         and not re.search(r"\d", word)] for one, other in ((a, b), (b, a)))
    if len(mine) != 1 or len(theirs) != 1:
        return False
    return not _alike(mine[0], theirs[0])


def _another_number(a: Named, b: Named) -> bool:
    """Whether both have a number of one series, and another one: MK4 and MK5."""
    if a.parts & b.parts:
        return False
    # A barcode or a KegLand number may be an older one of the same thing.
    mine, theirs = ({re.match(r"\D*", part)[0].lower() for part in one.parts} - {"ean", "kl"} for one in (a, b))
    return bool(mine & theirs)


def _for_the_other(a: Named, b: Named) -> bool:
    """Whether one is a part or a cover of what the other is."""
    if bool(a.for_another) == bool(b.for_another):
        return False
    part, whole = (a, b) if a.for_another else (b, a)
    return not any(_alike(word, other) for word in part.for_another for other in whole.itself)


def _apart(a: Named, b: Named) -> Optional[float]:
    """What their facts take off how alike they are; None: two products."""
    cost = 0.0
    if a.numbers != b.numbers:
        less, more = sorted((a.numbers, b.numbers), key=lambda n: sum(n.values()))
        if less - more or not less or sum(more.values()) - sum(less.values()) > 1:
            return None
        cost += .12
    for name, values in a.facts.items():
        others = b.facts[name]
        if values and others and not values & others:
            return None
        if bool(values) != bool(others):
            cost += _SAID_BY_ONE[name] / 100
    if a.not_the_same != b.not_the_same or a.letters and b.letters and not a.letters & b.letters:
        return None
    if not a.parts & b.parts and (
            _another_word(a, b) or _another_number(a, b) or _for_the_other(a, b)):
        return None
    for name in a.only ^ b.only:
        cost += _ONLY_COSTS[name]
    if a.kind in USED_UP and a.kind == b.kind:
        # Another pack of it, at another price.
        return cost
    for measure in {*a.amounts, *b.amounts}:
        mine, theirs = a.amounts.get(measure), b.amounts.get(measure)
        if not mine or not theirs:
            cost += _SIZE_SAID_BY_ONE
        elif not mine & theirs:
            return None
    if a.eur and b.eur:
        ratio = max(a.eur, b.eur) / min(a.eur, b.eur)
        if ratio > _MAX_PRICE_RATIO:
            return None
        if ratio > _DEAR:
            cost += .06
    return cost


def _pieces(text: str) -> Set[str]:
    padded = f" {text} "
    return {padded[i:i + 3] for i in range(len(padded) - 2)}


def pairs(listings: Sequence[Named], alike: float = ALIKE) -> List[Tuple[int, int, float]]:
    """(index, index, how alike) for the listings of two shops that are each
    other's best match."""
    where: Dict[str, List[int]] = defaultdict(list)
    for i, listing in enumerate(listings):
        for word in listing.words:
            where[word].append(i)
    total = len(listings)
    weight = {word: math.log((1 + total) / (1 + len(found))) + 1 for word, found in where.items()}
    vectors = []
    for listing in listings:
        vector = {word: (1 + math.log(count)) * weight[word] for word, count in listing.words.items()}
        length = math.sqrt(sum(v * v for v in vector.values())) or 1.0
        vectors.append({word: v / length for word, v in vector.items()})
    postings = {word: [(i, vectors[i][word]) for i in found] for word, found in where.items() if len(found) <= _COMMON}
    pieces = [_pieces(listing.text) for listing in listings]

    best: Dict[Tuple[int, int], Tuple[int, float]] = {}
    for i, listing in enumerate(listings):
        scores: Dict[int, float] = defaultdict(float)
        for word, mine in vectors[i].items():
            for j, theirs in postings.get(word, ()):
                scores[j] += mine * theirs
        candidates = sorted((j for j in scores if listings[j].shop != listing.shop), key=scores.get, reverse=True)
        for j in candidates[:_CANDIDATES]:
            # The words too common to look with still count.
            word_score = sum(value * vectors[j].get(word, 0.0) for word, value in vectors[i].items())
            if word_score < .3:
                break
            cost = _apart(listing, listings[j])
            if cost is None:
                continue
            both = pieces[i] & pieces[j]
            letters = 2 * len(both) / (len(pieces[i]) + len(pieces[j])) if both else 0.0
            score = (word_score + letters) / 2 - cost
            if listing.parts & listings[j].parts:
                score += .35
            elif listing.parts and listings[j].parts:
                score -= .25
            key = (i, listings[j].shop)
            if score >= alike and (key not in best or best[key][1] < score):
                best[key] = (j, score)
    found = []
    for (i, _shop), (j, score) in best.items():
        back = best.get((j, listings[i].shop))
        if back and back[0] == i and i < j:
            found.append((i, j, score))
    return sorted(found, key=lambda pair: -pair[2])


def clusters(listings: Sequence[Named], alike: float = ALIKE) -> List[List[int]]:
    """Indexes of the listings that are one product, the surest matches first:
    a listing only joins others when none of them says it is another thing."""
    member_of = list(range(len(listings)))
    members: Dict[int, List[int]] = {i: [i] for i in member_of}
    # A shop's own packs of one thing: "Star San 236 ml" and "Star San 473 ml".
    packs: Dict[tuple, int] = {}
    joins = []
    for i, listing in enumerate(listings):
        if listing.kind in USED_UP and listing.amounts:
            first = packs.setdefault(
                (listing.shop, listing.kind, listing.text, frozenset(listing.numbers.items())), i)
            if first != i:
                joins.append((first, i))
    joins += [(i, j) for i, j, _ in pairs(listings, alike)]
    for i, j in joins:
        a, b = member_of[i], member_of[j]
        if a == b or any(_apart(listings[x], listings[y]) is None for x in members[a] for y in members[b]):
            continue
        for x in members[b]:
            member_of[x] = a
        members[a] += members.pop(b)
    return [sorted(group) for group in members.values() if len(group) > 1]
