"""
BeerXML Parser Module

This module provides functionality to parse BeerXML format (version 1.0/2.0)
for importing and exporting brewing recipes.

BeerXML is an XML-based standard for exchanging brewing recipe data between
different brewing software applications.
"""

import math
import re
import xml.etree.ElementTree as ET
from typing import Any, Callable, Dict, List, Optional, Tuple

# Parsing goes through defusedxml: an uploaded file is untrusted, so no entity
# expansion ("billion laughs") and no external entities or DTDs. ``ET`` is kept
# for the Element type and ParseError, which defusedxml raises unchanged.
from defusedxml import DefusedXmlException
from defusedxml.ElementTree import fromstring as safe_fromstring
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from Database.Schemas.strict_input import ABSOLUTE_ZERO_C, GRAVITY_MAX, GRAVITY_MIN
from modules.brewing_calculations import calculate_abv
from modules.colour import ebc_to_srm
from modules.recipe_estimates import after_the_boil
from modules.shared_recipe_format import carbonation_text, stated_volumes
from modules.unit_conversions import celsius_from, plato_to_sg


class BeerXMLParseError(Exception):
    """Custom exception for BeerXML parsing errors"""


class BeerXMLHop(BaseModel):
    """Represents a hop in BeerXML format"""

    name: str
    version: Optional[int] = 1
    alpha: Optional[float] = None
    amount: Optional[float] = None
    use: Optional[str] = None
    time: Optional[float] = None
    notes: Optional[str] = None
    type: Optional[str] = None
    form: Optional[str] = None
    beta: Optional[float] = None
    hsi: Optional[float] = None
    origin: Optional[str] = None
    substitutes: Optional[str] = None
    humulene: Optional[float] = None
    caryophyllene: Optional[float] = None
    cohumulone: Optional[float] = None
    myrcene: Optional[float] = None
    display_amount: Optional[str] = None
    inventory: Optional[float] = None
    display_time: Optional[str] = None


class BeerXMLFermentable(BaseModel):
    """Represents a fermentable in BeerXML format"""

    name: str
    version: Optional[int] = 1
    type: Optional[str] = None
    amount: Optional[float] = None
    amount_is_weight: Optional[bool] = None  # False: litres, and their own gravity
    yield_: Optional[float] = Field(None, alias="yield")
    color: Optional[float] = None
    add_after_boil: Optional[bool] = False
    origin: Optional[str] = None
    supplier: Optional[str] = None
    notes: Optional[str] = None
    coarse_fine_diff: Optional[float] = None
    moisture: Optional[float] = None
    diastatic_power: Optional[float] = None
    protein: Optional[float] = None
    max_in_batch: Optional[float] = None
    recommend_mash: Optional[bool] = None
    exclude_from_total: Optional[bool] = None
    not_fermentable: Optional[bool] = None
    ibu_gal_per_lb: Optional[float] = None
    display_amount: Optional[str] = None
    potential: Optional[float] = None
    inventory: Optional[float] = None
    display_color: Optional[str] = None

    model_config = ConfigDict(populate_by_name=True)


class BeerXMLYeast(BaseModel):
    """Represents a yeast in BeerXML format"""

    name: str
    version: Optional[int] = 1
    type: Optional[str] = None
    form: Optional[str] = None
    amount: Optional[float] = None
    amount_is_weight: Optional[bool] = False
    laboratory: Optional[str] = None
    product_id: Optional[str] = None
    min_temperature: Optional[float] = None
    max_temperature: Optional[float] = None
    flocculation: Optional[str] = None
    attenuation: Optional[float] = None
    notes: Optional[str] = None
    best_for: Optional[str] = None
    max_reuse: Optional[int] = None
    times_cultured: Optional[int] = None
    add_to_secondary: Optional[bool] = False
    display_amount: Optional[str] = None
    disp_min_temp: Optional[str] = None
    disp_max_temp: Optional[str] = None
    inventory: Optional[float] = None
    culture_date: Optional[str] = None


class BeerXMLMisc(BaseModel):
    """Represents a miscellaneous ingredient in BeerXML format"""

    name: str
    version: Optional[int] = 1
    type: Optional[str] = None
    use: Optional[str] = None
    amount: Optional[float] = None
    time: Optional[float] = None
    amount_is_weight: Optional[bool] = False
    use_for: Optional[str] = None
    notes: Optional[str] = None
    display_amount: Optional[str] = None
    inventory: Optional[float] = None
    display_time: Optional[str] = None
    batch_size: Optional[float] = None


class UnreadFigure(BaseModel):
    """A figure in the file that could not be read, so its field is empty."""

    ingredient: str = ""  # empty for one of the recipe's own
    tag: str
    text: str


class LeftOut(BaseModel):
    """Something in the file that a recipe has no place for (#276)."""

    what: str
    text: str


class BeerXMLRecipe(BaseModel):
    """Represents a complete recipe in BeerXML format"""

    name: str
    version: Optional[int] = 1
    type: Optional[str] = None
    brewer: Optional[str] = None
    asst_brewer: Optional[str] = None
    batch_size: Optional[float] = None
    boil_size: Optional[float] = None
    boil_time: Optional[int] = None
    efficiency: Optional[float] = None
    hops: List[BeerXMLHop] = []
    fermentables: List[BeerXMLFermentable] = []
    yeasts: List[BeerXMLYeast] = []
    miscs: List[BeerXMLMisc] = []
    notes: Optional[str] = None
    taste_notes: Optional[str] = None
    taste_rating: Optional[int] = None
    og: Optional[float] = None
    fg: Optional[float] = None
    fermentation_stages: Optional[int] = None
    primary_age: Optional[int] = None
    primary_temp: Optional[float] = None
    secondary_age: Optional[int] = None
    secondary_temp: Optional[float] = None
    tertiary_age: Optional[int] = None
    tertiary_temp: Optional[float] = None
    age: Optional[int] = None
    age_temp: Optional[float] = None
    carbonation_used: Optional[str] = None
    est_og: Optional[float] = None
    est_fg: Optional[float] = None
    est_color: Optional[float] = None
    ibu: Optional[float] = None
    ibu_method: Optional[str] = None
    est_abv: Optional[float] = None
    abv: Optional[float] = None
    actual_efficiency: Optional[float] = None
    calories: Optional[float] = None
    display_batch_size: Optional[str] = None
    display_boil_size: Optional[str] = None
    display_og: Optional[str] = None
    display_fg: Optional[str] = None
    display_primary_temp: Optional[str] = None
    display_secondary_temp: Optional[str] = None
    display_tertiary_temp: Optional[str] = None
    display_age_temp: Optional[str] = None
    # These four by the column names of their own tables, only what the file
    # says. ``modules/beerxml_profiles.py`` finds or makes the rows.
    equipment: Dict[str, Any] = {}
    mash: Dict[str, Any] = {}
    waters: List[Dict[str, Any]] = []
    style: Dict[str, Any] = {}
    unread: List[UnreadFigure] = []
    left_out: List[LeftOut] = []
    # The OG and FG of a brew, where the recipe has the ones it is planned with.
    measured: Optional[Tuple[float, float]] = None
    # The other way round: (OG or FG, what it is planned with, what was measured and stays).
    not_planned: List[Tuple[str, float, float]] = []


def _get_text(element: ET.Element, tag: str, default: Any = None) -> Any:
    """
    Safely extract text content from an XML element.

    Args:
        element: Parent XML element
        tag: Tag name to find
        default: Default value if tag not found or empty

    Returns:
        Text content or default value
    """
    child = element.find(tag)
    if child is None or child.text is None:
        return default
    return child.text.strip()


# --------------------------------------------------------------------------
# Numbers
#
# Some programs write "60.0000000" for whole minutes, the unit behind a figure
# ("1.056 SG", "35.2 IBUs") or a decimal comma (#224). A unit is read where it
# is the format's own or converts exactly. Anything that can be read in two ways
# is not read at all, and the import says so.
# --------------------------------------------------------------------------


def _same(value: float) -> float:
    return value


def _to_sg(plato: float) -> float:
    return round(plato_to_sg(plato), 4)


#: A unit, small and without spaces or a degree sign -> to the format's own.
_Units = Dict[str, Callable[[float], float]]
_NO_UNIT: _Units = {}
_GRAVITY: _Units = {"sg": _same, "p": _to_sg, "plato": _to_sg, "brix": _to_sg}
_MINUTES: _Units = {
    **dict.fromkeys(("min", "mins", "minute", "minutes"), _same),
    **dict.fromkeys(("h", "hour", "hours"), lambda hours: hours * 60),
    **dict.fromkeys(("day", "days"), lambda days: days * 1440),
}
_DAYS: _Units = {
    **dict.fromkeys(("day", "days"), _same),
    **dict.fromkeys(("week", "weeks"), lambda weeks: weeks * 7),
}
_PERCENT: _Units = dict.fromkeys(("%", "%vol", "%abv"), _same)
_CELSIUS: _Units = {
    **dict.fromkeys(("c", "celsius"), _same),
    **dict.fromkeys(("f", "fahrenheit"), lambda value: round(celsius_from(value, "f"), 2)),
}
_LITRES: _Units = dict.fromkeys(("l", "litre", "litres", "liter", "liters"), _same)
_KILOGRAMS: _Units = {"kg": _same, "g": lambda grams: grams / 1000}

#: Every element that holds a number, and the units it may have behind it.
#: INVENTORY is not here: "0.0 oz" is what the other program had in stock, which
#: is no part of the recipe. It is read when it is a bare number and left empty,
#: without a word, when it is not.
_NUMBERS: Dict[str, _Units] = {
    **dict.fromkeys(("OG", "FG", "EST_OG", "EST_FG", "POTENTIAL"), _GRAVITY),
    **dict.fromkeys(("OG_MIN", "OG_MAX", "FG_MIN", "FG_MAX"), _GRAVITY),
    **dict.fromkeys(("BOIL_TIME", "TIME", "STEP_TIME", "RAMP_TIME"), _MINUTES),
    **dict.fromkeys(("PRIMARY_AGE", "SECONDARY_AGE", "TERTIARY_AGE", "AGE"), _DAYS),
    **dict.fromkeys(
        (
            "PRIMARY_TEMP", "SECONDARY_TEMP", "TERTIARY_TEMP", "AGE_TEMP",
            "MIN_TEMPERATURE", "MAX_TEMPERATURE", "GRAIN_TEMP", "TUN_TEMP", "SPARGE_TEMP",
            "STEP_TEMP", "END_TEMP",
        ),
        _CELSIUS,
    ),
    **dict.fromkeys(
        (
            "ABV", "EST_ABV", "EFFICIENCY", "ACTUAL_EFFICIENCY", "ATTENUATION", "ALPHA",
            "BETA", "HSI", "HUMULENE", "CARYOPHYLLENE", "COHUMULONE", "MYRCENE", "YIELD",
            "COARSE_FINE_DIFF", "MOISTURE", "PROTEIN", "MAX_IN_BATCH", "ABV_MIN", "ABV_MAX",
            "EVAP_RATE", "HOP_UTILIZATION",
        ),
        _PERCENT,
    ),
    **dict.fromkeys(
        (
            "BATCH_SIZE", "BOIL_SIZE", "TUN_VOLUME", "TOP_UP_WATER", "TRUB_CHILLER_LOSS",
            "LAUTER_DEADSPACE", "MASH_TUN_DEADSPACE", "TOP_UP_KETTLE",
        ),
        _LITRES,
    ),
    "TUN_WEIGHT": _KILOGRAMS,
    "AMOUNT": _KILOGRAMS,
    **dict.fromkeys(("IBU", "IBU_MIN", "IBU_MAX"), {"ibu": _same, "ibus": _same}),
    **dict.fromkeys(
        ("EST_COLOR", "COLOR_MIN", "COLOR_MAX"),
        {"srm": _same, "ebc": lambda ebc: round(ebc_to_srm(ebc), 4)},
    ),
    **dict.fromkeys(
        ("CARBONATION", "CARB_MIN", "CARB_MAX"),
        dict.fromkeys(("vol", "vols", "volumes"), _same),
    ),
    **dict.fromkeys(
        ("CALCIUM", "MAGNESIUM", "SODIUM", "CHLORIDE", "SULFATE", "BICARBONATE"),
        dict.fromkeys(("ppm", "mg/l"), _same),
    ),
    # Kept per litre: 12 US fluid ounces are 0.35488 L.
    "CALORIES": {
        **dict.fromkeys(("cal", "kcal", "kcal/l"), _same),
        **dict.fromkeys(("cal/12oz", "kcal/12oz"), lambda kcal: kcal / 0.35488),
    },
    **dict.fromkeys(
        (
            "VERSION", "TASTE_RATING", "FERMENTATION_STAGES", "MAX_REUSE", "TIMES_CULTURED",
            "COLOR", "DIASTATIC_POWER", "IBU_GAL_PER_LB", "PH", "TUN_SPECIFIC_HEAT",
            "CATEGORY_NUMBER",
        ),
        _NO_UNIT,
    ),
}

_GRAVITIES = ("OG", "FG", "EST_OG", "EST_FG")

#: What a figure can be at all, as the app's own forms have it
#: (``Database/Schemas/strict_input.py``). A hop of -30 g or an OG of 46 is not
#: imported but named, like one that cannot be read.
_LOWEST: Dict[str, float] = {
    **dict.fromkeys(_GRAVITIES, GRAVITY_MIN),
    **{tag: ABSOLUTE_ZERO_C for tag, units in _NUMBERS.items() if units is _CELSIUS},
}
_HIGHEST: Dict[str, float] = {
    **dict.fromkeys(_GRAVITIES, GRAVITY_MAX),
    **{tag: 100 for tag, units in _NUMBERS.items() if units is _PERCENT},
    "HOP_UTILIZATION": 1000,
}
#: Nothing in a recipe comes to a billion, and a column of whole numbers cannot hold more.
_TOO_MUCH = 1e9

#: What a profile says about the recipe it came with: not kept there.
_OF_THE_RECIPE = {"EQUIPMENT": {"BATCH_SIZE", "BOIL_SIZE", "BOIL_TIME"}, "WATER": {"AMOUNT"}}

#: "0.000" is what a program writes for a gravity nobody measured.
_NOTHING = re.compile(r"[0.,]+\s*(?:sg)?", re.IGNORECASE)

_NUMBER = re.compile(r"([+-]?)(\d[\d.,]*|[.,]\d+)(e[+-]?\d+)?\s*(\D.*)?", re.IGNORECASE)


def _digits(text: str, *, gravity: bool) -> Optional[float]:
    """``text`` (digits, dots and commas) as a number; None when it is not clear.

    BeerXML writes a decimal point. A comma is one too, unless three digits
    follow it: "20,000" litres is 20 or 20 thousand. "1,056" is clear for a
    gravity, which brewers read the same either way.
    """
    if "," not in text and text.count(".") <= 1:
        return float(text)
    mark = max(".,", key=text.rfind)
    other = "," if mark == "." else "."
    whole, _, decimals = text.rpartition(mark)
    if other in text:
        # Both: the last one is the decimal point, the other one groups.
        clear = re.fullmatch(rf"[1-9]\d{{0,2}}(\{other}\d{{3}})+", whole)
        return float(f"{whole.replace(other, '')}.{decimals}") if clear else None
    if whole.count(mark):
        grouped = re.fullmatch(rf"[1-9]\d{{0,2}}(\{mark}\d{{3}})+", text)
        return float(text.replace(mark, "")) if grouped else None
    if len(decimals) == 3 and re.fullmatch(r"[1-9]\d{0,2}", whole) and not gravity:
        return None
    return float(f"{whole}.{decimals}")


def _read_number(element: ET.Element, tag: str) -> Optional[float]:
    """The number in ``tag``, in the format's own unit; None when unreadable."""
    found = _NUMBER.fullmatch(_get_text(element, tag, ""))
    if not found:
        return None
    sign, digits, exponent, unit = found.groups()
    units = _NUMBERS.get(tag, _NO_UNIT)
    if tag == "AMOUNT" and element.tag in ("MISC", "YEAST"):
        # Kilograms, litres or a count: another element says which.
        units = _NO_UNIT
    elif tag == "AMOUNT" and element.tag == "WATER":
        units = _LITRES
    value = _digits(digits, gravity=units is _GRAVITY)
    if value is None:
        return None
    value = float(f"{value!r}{exponent or ''}") * (-1 if sign == "-" else 1)
    if unit:
        convert = units.get(re.sub(r"[\s°]", "", unit).lower())
        if convert is None:
            return None
        value = convert(value)
    if not math.isfinite(value):
        return None
    if tag in _NUMBERS and not _LOWEST.get(tag, 0) <= value <= _HIGHEST.get(tag, _TOO_MUCH):
        return None
    return value


def _unread(recipe_element: ET.Element) -> List["UnreadFigure"]:
    """The figures of a recipe that are in the file and could not be read.

    A text without a digit ("-", "n/a") is no figure, so nothing is lost.
    """
    parts = [(recipe_element, "")] + [
        (row, _get_text(row, "NAME", ""))
        for path in (
            "FERMENTABLES/FERMENTABLE", "HOPS/HOP", "MISCS/MISC", "YEASTS/YEAST",
            "EQUIPMENT", "MASH", "MASH/MASH_STEPS/MASH_STEP", "WATERS/WATER", "STYLE",
        )
        for row in recipe_element.findall(path)
    ]
    return [
        UnreadFigure(ingredient=name, tag=tag, text=text)
        for element, name in parts
        for tag in _NUMBERS
        if tag not in _OF_THE_RECIPE.get(element.tag, ())
        and re.search(r"\d", text := _get_text(element, tag, ""))
        and _read_number(element, tag) is None
        and not (tag in _GRAVITIES and _NOTHING.fullmatch(text))
    ]


def _get_float(
    element: ET.Element, tag: str, default: Optional[float] = None
) -> Optional[float]:
    """Extract float value from XML element"""
    value = _read_number(element, tag)
    return default if value is None else value


def _get_int(
    element: ET.Element, tag: str, default: Optional[int] = None
) -> Optional[int]:
    """Extract integer value from XML element, to the nearest whole number"""
    value = _read_number(element, tag)
    return default if value is None else math.floor(value + 0.5)


def _get_bool(element: ET.Element, tag: str, default: bool = False) -> bool:
    """Extract boolean value from XML element"""
    text = _get_text(element, tag)
    if text is None:
        return default
    return text.upper() in ("TRUE", "YES", "1")


def _get_flag(element: ET.Element, tag: str) -> Optional[bool]:
    """As ``_get_bool``, and None when the file does not say."""
    return _get_bool(element, tag) if _get_text(element, tag) else None


def _word(element: ET.Element, tag: str) -> Optional[str]:
    """HoppyBrew's own word where our export wrote one beside the format's."""
    return _get_text(element, f"HOPPYBREW_{tag}") or _get_text(element, tag)


def _hop_use(use: Optional[str]) -> Optional[str]:
    """BeerXML's Aroma, a hop steeped after the boil, is a Whirlpool here."""
    return "Whirlpool" if (use or "").strip().lower() == "aroma" else use


def _parse_hop(hop_element: ET.Element) -> BeerXMLHop:
    """Parse a HOP element from BeerXML"""
    return BeerXMLHop(
        name=_get_text(hop_element, "NAME", ""),
        version=_get_int(hop_element, "VERSION", 1),
        alpha=_get_float(hop_element, "ALPHA"),
        amount=_get_float(hop_element, "AMOUNT"),
        use=_hop_use(_get_text(hop_element, "USE")),
        time=_get_float(hop_element, "TIME"),
        notes=_get_text(hop_element, "NOTES"),
        type=_get_text(hop_element, "TYPE"),
        form=_get_text(hop_element, "FORM"),
        beta=_get_float(hop_element, "BETA"),
        hsi=_get_float(hop_element, "HSI"),
        origin=_get_text(hop_element, "ORIGIN"),
        substitutes=_get_text(hop_element, "SUBSTITUTES"),
        humulene=_get_float(hop_element, "HUMULENE"),
        caryophyllene=_get_float(hop_element, "CARYOPHYLLENE"),
        cohumulone=_get_float(hop_element, "COHUMULONE"),
        myrcene=_get_float(hop_element, "MYRCENE"),
        display_amount=_get_text(hop_element, "DISPLAY_AMOUNT"),
        inventory=_get_float(hop_element, "INVENTORY"),
        display_time=_get_text(hop_element, "DISPLAY_TIME"),
    )


def _parse_fermentable(ferm_element: ET.Element) -> BeerXMLFermentable:
    """Parse a FERMENTABLE element from BeerXML"""
    litres = _get_float(ferm_element, "HOPPYBREW_LITRES")
    return BeerXMLFermentable(
        name=_get_text(ferm_element, "NAME", ""),
        version=_get_int(ferm_element, "VERSION", 1),
        type=_get_text(ferm_element, "TYPE"),
        amount=_get_float(ferm_element, "AMOUNT") if litres is None else litres,
        amount_is_weight=None if litres is None else False,
        yield_=_get_float(ferm_element, "YIELD"),
        color=_get_float(ferm_element, "COLOR"),
        add_after_boil=_get_bool(ferm_element, "ADD_AFTER_BOIL"),
        origin=_get_text(ferm_element, "ORIGIN"),
        supplier=_get_text(ferm_element, "SUPPLIER"),
        notes=_get_text(ferm_element, "NOTES"),
        coarse_fine_diff=_get_float(ferm_element, "COARSE_FINE_DIFF"),
        moisture=_get_float(ferm_element, "MOISTURE"),
        diastatic_power=_get_float(ferm_element, "DIASTATIC_POWER"),
        protein=_get_float(ferm_element, "PROTEIN"),
        max_in_batch=_get_float(ferm_element, "MAX_IN_BATCH"),
        recommend_mash=(
            _get_bool(ferm_element, "RECOMMEND_MASH")
            if ferm_element.find("RECOMMEND_MASH") is not None
            else None
        ),
        # HoppyBrew's own two; BeerXML has none for them (#276).
        exclude_from_total=_get_flag(ferm_element, "EXCLUDE_FROM_TOTAL"),
        not_fermentable=_get_flag(ferm_element, "NOT_FERMENTABLE"),
        ibu_gal_per_lb=_get_float(ferm_element, "IBU_GAL_PER_LB"),
        display_amount=_get_text(ferm_element, "DISPLAY_AMOUNT"),
        potential=_get_float(ferm_element, "POTENTIAL" if litres is None else "HOPPYBREW_GRAVITY"),
        inventory=_get_float(ferm_element, "INVENTORY"),
        display_color=_get_text(ferm_element, "DISPLAY_COLOR"),
    )


def _parse_yeast(yeast_element: ET.Element) -> BeerXMLYeast:
    """Parse a YEAST element from BeerXML"""
    return BeerXMLYeast(
        name=_get_text(yeast_element, "NAME", ""),
        version=_get_int(yeast_element, "VERSION", 1),
        type=_get_text(yeast_element, "TYPE"),
        form=_get_text(yeast_element, "FORM"),
        amount=_get_float(yeast_element, "AMOUNT"),
        amount_is_weight=_get_bool(yeast_element, "AMOUNT_IS_WEIGHT"),
        laboratory=_get_text(yeast_element, "LABORATORY"),
        product_id=_get_text(yeast_element, "PRODUCT_ID"),
        min_temperature=_get_float(yeast_element, "MIN_TEMPERATURE"),
        max_temperature=_get_float(yeast_element, "MAX_TEMPERATURE"),
        flocculation=_get_text(yeast_element, "FLOCCULATION"),
        attenuation=_get_float(yeast_element, "ATTENUATION"),
        notes=_get_text(yeast_element, "NOTES"),
        best_for=_get_text(yeast_element, "BEST_FOR"),
        max_reuse=_get_int(yeast_element, "MAX_REUSE"),
        times_cultured=_get_int(yeast_element, "TIMES_CULTURED"),
        add_to_secondary=_get_bool(yeast_element, "ADD_TO_SECONDARY"),
        display_amount=_get_text(yeast_element, "DISPLAY_AMOUNT"),
        disp_min_temp=_get_text(yeast_element, "DISP_MIN_TEMP"),
        disp_max_temp=_get_text(yeast_element, "DISP_MAX_TEMP"),
        inventory=_get_float(yeast_element, "INVENTORY"),
        culture_date=_get_text(yeast_element, "CULTURE_DATE"),
    )


def _parse_misc(misc_element: ET.Element) -> BeerXMLMisc:
    """Parse a MISC element from BeerXML"""
    return BeerXMLMisc(
        name=_get_text(misc_element, "NAME", ""),
        version=_get_int(misc_element, "VERSION", 1),
        type=_word(misc_element, "TYPE"),
        use=_word(misc_element, "USE"),
        amount=_get_float(misc_element, "AMOUNT"),
        time=_get_float(misc_element, "TIME"),
        amount_is_weight=_get_bool(misc_element, "AMOUNT_IS_WEIGHT"),
        use_for=_get_text(misc_element, "USE_FOR"),
        notes=_get_text(misc_element, "NOTES"),
        display_amount=_get_text(misc_element, "DISPLAY_AMOUNT"),
        inventory=_get_float(misc_element, "INVENTORY"),
        display_time=_get_text(misc_element, "DISPLAY_TIME"),
        batch_size=_get_float(misc_element, "BATCH_SIZE"),
    )


# --------------------------------------------------------------------------
# The profiles in a recipe (#276)
# --------------------------------------------------------------------------


def _stated(element: Optional[ET.Element], tags: str, read: Callable[..., Any]) -> Dict[str, Any]:
    """What ``element`` says in ``tags``, by column: the tag in small letters."""
    if element is None:
        return {}
    found = {tag.lower(): read(element, tag) for tag in tags.split()}
    return {column: value for column, value in found.items() if value not in (None, "")}


def _parse_equipment(element: Optional[ET.Element]) -> Dict[str, Any]:
    # LAUTER_DEADSPACE is a loss in BeerXML ("lost to the lauter tun and
    # equipment"). The dead space that reaches the kettle has a tag of our own,
    # which only our export writes (#310).
    spaces = _stated(element, "LAUTER_DEADSPACE MASH_TUN_DEADSPACE", _get_float)
    columns = {"lauter_deadspace": "mash_tun_loss", "mash_tun_deadspace": "lauter_deadspace"}
    return {
        **{columns[tag]: litres for tag, litres in spaces.items()},
        **_stated(element, "NAME NOTES", _get_text),
        **_stated(element, "CALC_BOIL_VOLUME", _get_flag),
        **_stated(
            element,
            "TUN_VOLUME TUN_WEIGHT TUN_SPECIFIC_HEAT TOP_UP_WATER TRUB_CHILLER_LOSS EVAP_RATE "
            "TOP_UP_KETTLE HOP_UTILIZATION",
            _get_float,
        ),
    }


def _parse_mash(element: Optional[ET.Element]) -> Dict[str, Any]:
    if element is None:
        return {}
    steps = []
    for step in element.findall("MASH_STEPS/MASH_STEP"):
        fields = {
            **_stated(step, "NAME TYPE DESCRIPTION", _get_text),
            **_stated(step, "STEP_TIME RAMP_TIME", _get_int),
            **_stated(step, "STEP_TEMP END_TEMP", _get_float),
        }
        if fields.get("end_temp") == fields.get("step_temp"):
            fields.pop("end_temp", None)
        if _get_float(step, "INFUSE_AMOUNT"):
            # BeerSmith's says how much water to add, which is this recipe's.
            fields.pop("description", None)
        if fields:
            steps.append(fields)
    return {
        **_stated(element, "NAME NOTES", _get_text),
        **_stated(element, "GRAIN_TEMP TUN_TEMP SPARGE_TEMP PH", _get_float),
        "steps": steps,
    }


def _parse_water(element: ET.Element) -> Dict[str, Any]:
    kind = _get_text(element, "PROFILE_TYPE", "").lower()
    water = {
        **_stated(element, "NAME NOTES", _get_text),
        **_stated(
            element,
            "AMOUNT CALCIUM MAGNESIUM SODIUM CHLORIDE SULFATE BICARBONATE PH",
            _get_float,
        ),
        "profile_type": "target" if kind == "target" else "source",
    }
    if "notes" in water:
        water["description"] = water.pop("notes")
    return water


def _parse_style(element: Optional[ET.Element]) -> Dict[str, Any]:
    ranges = _stated(
        element,
        "OG_MIN OG_MAX FG_MIN FG_MAX IBU_MIN IBU_MAX COLOR_MIN COLOR_MAX CARB_MIN CARB_MAX "
        "ABV_MIN ABV_MAX",
        _get_float,
    )
    return {
        **_stated(
            element,
            "NAME CATEGORY STYLE_LETTER STYLE_GUIDE TYPE NOTES PROFILE INGREDIENTS EXAMPLES",
            _get_text,
        ),
        **_stated(element, "CATEGORY_NUMBER", _get_int),
        # Kept as text in ``styles``.
        **{column: f"{value:g}" for column, value in ranges.items()},
    }


def _left_out(recipe_element: ET.Element) -> List["LeftOut"]:
    water = [
        text
        for step in recipe_element.findall("MASH/MASH_STEPS/MASH_STEP")
        for amount, shown in (
            ("INFUSE_AMOUNT", "DISPLAY_INFUSE_AMT"), ("DECOCTION_AMT", "DECOCTION_AMT")
        )
        # "0", "0.0" and "0.0 l" are no water.
        if re.search(r"[1-9]", _get_text(step, amount, ""))
        and (text := _get_text(step, shown) or f"{_get_text(step, amount)} L")
    ]
    found = [
        ("brewing date", _get_text(recipe_element, "DATE")),
        ("priming sugar", _get_text(recipe_element, "PRIMING_SUGAR_NAME")),
        ("carbonation temperature", _get_text(recipe_element, "CARBONATION_TEMP")),
        ("water of the mash steps", ", ".join(water)),
    ]
    return [LeftOut(what=what, text=text) for what, text in found if text]


def _carbonation(recipe_element: ET.Element) -> Optional[str]:
    """The volumes and the text beside them, in the one field a recipe has (#392)."""
    text = _get_text(recipe_element, "CARBONATION_USED")
    volumes = _get_float(recipe_element, "CARBONATION")
    if not volumes or stated_volumes(text) is not None:
        return text or None
    return "; ".join(filter(None, (carbonation_text(volumes), text)))


def _with_planned_gravities(recipe: BeerXMLRecipe, element: ET.Element) -> BeerXMLRecipe:
    """The recipe with the gravities it is planned with, not those of one brew (#390).

    In BeerXML, OG, FG and ABV were measured once; EST_OG and EST_FG are what
    the recipe gives, as text with the unit ("1.056 SG"). HoppyBrew's own files
    have the brewer's target in OG, and EST_OG as a bare number: those stay. A
    file without one of the four keeps what was measured, and the import says so.
    """
    pairs = ((recipe.og, recipe.est_og), (recipe.fg, recipe.est_fg))
    with_unit = [bool(re.search(r"[a-z]", _get_text(element, tag, ""), re.IGNORECASE))
                 for tag in ("EST_OG", "EST_FG")]
    if not all(with_unit) or any(None in pair for pair in pairs):
        recipe.not_planned = [
            (name, planned, measured)
            for name, unit, (measured, planned) in zip(("OG", "FG"), with_unit, pairs)
            if unit and measured and planned and abs(measured - planned) >= 0.001
        ]
        if recipe.not_planned and recipe.og and recipe.fg:
            recipe.est_abv = None  # it goes with the gravities that are not used
        return recipe
    if all(abs(measured - planned) < 0.001 for measured, planned in pairs):
        return recipe
    recipe.measured = (recipe.og, recipe.fg)
    recipe.og = recipe.fg = recipe.abv = recipe.display_og = recipe.display_fg = None
    return recipe


def _with_abv(recipe: BeerXMLRecipe) -> BeerXMLRecipe:
    """The recipe with the ABV of its gravities, when the file gives none (#415)."""
    og, fg = recipe.og or recipe.est_og, recipe.fg or recipe.est_fg
    if recipe.abv is None and recipe.est_abv is None and og and fg and og > fg:
        # What the file says goes in after the boil is not in its OG (#453).
        recipe.est_abv = round(calculate_abv(og + after_the_boil(recipe).gravity, fg), 2)
    return recipe


def _parse_recipe(recipe_element: ET.Element) -> BeerXMLRecipe:
    """Parse a RECIPE element from BeerXML"""

    # Parse hops
    hops = []
    hops_element = recipe_element.find("HOPS")
    if hops_element is not None:
        for hop_elem in hops_element.findall("HOP"):
            try:
                hops.append(_parse_hop(hop_elem))
            except (ValidationError, ValueError):
                # Skip malformed hops but continue parsing
                pass

    # Parse fermentables
    fermentables = []
    fermentables_element = recipe_element.find("FERMENTABLES")
    if fermentables_element is not None:
        for ferm_elem in fermentables_element.findall("FERMENTABLE"):
            try:
                fermentables.append(_parse_fermentable(ferm_elem))
            except (ValidationError, ValueError):
                # Skip malformed fermentables but continue parsing
                pass

    # Parse yeasts
    yeasts = []
    yeasts_element = recipe_element.find("YEASTS")
    if yeasts_element is not None:
        for yeast_elem in yeasts_element.findall("YEAST"):
            try:
                yeasts.append(_parse_yeast(yeast_elem))
            except (ValidationError, ValueError):
                # Skip malformed yeasts but continue parsing
                pass

    # Parse miscs
    miscs = []
    miscs_element = recipe_element.find("MISCS")
    if miscs_element is not None:
        for misc_elem in miscs_element.findall("MISC"):
            try:
                miscs.append(_parse_misc(misc_elem))
            except (ValidationError, ValueError):
                # Skip malformed miscs but continue parsing
                pass

    recipe = BeerXMLRecipe(
        name=_get_text(recipe_element, "NAME", ""),
        version=_get_int(recipe_element, "VERSION", 1),
        type=_get_text(recipe_element, "TYPE"),
        brewer=_get_text(recipe_element, "BREWER"),
        asst_brewer=_get_text(recipe_element, "ASST_BREWER"),
        batch_size=_get_float(recipe_element, "BATCH_SIZE"),
        boil_size=_get_float(recipe_element, "BOIL_SIZE"),
        boil_time=_get_int(recipe_element, "BOIL_TIME"),
        efficiency=_get_float(recipe_element, "EFFICIENCY"),
        hops=hops,
        fermentables=fermentables,
        yeasts=yeasts,
        miscs=miscs,
        notes=_get_text(recipe_element, "NOTES"),
        taste_notes=_get_text(recipe_element, "TASTE_NOTES"),
        taste_rating=_get_int(recipe_element, "TASTE_RATING"),
        og=_get_float(recipe_element, "OG"),
        fg=_get_float(recipe_element, "FG"),
        fermentation_stages=_get_int(recipe_element, "FERMENTATION_STAGES"),
        primary_age=_get_int(recipe_element, "PRIMARY_AGE"),
        primary_temp=_get_float(recipe_element, "PRIMARY_TEMP"),
        secondary_age=_get_int(recipe_element, "SECONDARY_AGE"),
        secondary_temp=_get_float(recipe_element, "SECONDARY_TEMP"),
        tertiary_age=_get_int(recipe_element, "TERTIARY_AGE"),
        tertiary_temp=_get_float(recipe_element, "TERTIARY_TEMP"),
        age=_get_int(recipe_element, "AGE"),
        age_temp=_get_float(recipe_element, "AGE_TEMP"),
        carbonation_used=_carbonation(recipe_element),
        est_og=_get_float(recipe_element, "EST_OG"),
        est_fg=_get_float(recipe_element, "EST_FG"),
        est_color=_get_float(recipe_element, "EST_COLOR"),
        ibu=_get_float(recipe_element, "IBU"),
        ibu_method=_get_text(recipe_element, "IBU_METHOD"),
        est_abv=_get_float(recipe_element, "EST_ABV"),
        abv=_get_float(recipe_element, "ABV"),
        actual_efficiency=_get_float(recipe_element, "ACTUAL_EFFICIENCY"),
        calories=_get_float(recipe_element, "CALORIES"),
        display_batch_size=_get_text(recipe_element, "DISPLAY_BATCH_SIZE"),
        display_boil_size=_get_text(recipe_element, "DISPLAY_BOIL_SIZE"),
        display_og=_get_text(recipe_element, "DISPLAY_OG"),
        display_fg=_get_text(recipe_element, "DISPLAY_FG"),
        display_primary_temp=_get_text(recipe_element, "DISPLAY_PRIMARY_TEMP"),
        display_secondary_temp=_get_text(recipe_element, "DISPLAY_SECONDARY_TEMP"),
        display_tertiary_temp=_get_text(recipe_element, "DISPLAY_TERTIARY_TEMP"),
        display_age_temp=_get_text(recipe_element, "DISPLAY_AGE_TEMP"),
        equipment=_parse_equipment(recipe_element.find("EQUIPMENT")),
        mash=_parse_mash(recipe_element.find("MASH")),
        waters=[_parse_water(water) for water in recipe_element.findall("WATERS/WATER")],
        style=_parse_style(recipe_element.find("STYLE")),
        unread=_unread(recipe_element),
        left_out=_left_out(recipe_element),
    )
    return _with_abv(_with_planned_gravities(recipe, recipe_element))


def parse_beerxml(xml_content: bytes) -> List[BeerXMLRecipe]:
    """
    Parse BeerXML content and return a list of recipes.

    Args:
        xml_content: Raw XML content as bytes

    Returns:
        List of BeerXMLRecipe objects

    Raises:
        BeerXMLParseError: If XML is malformed or invalid
    """
    try:
        tree = ET.ElementTree(safe_fromstring(xml_content))
    except (ET.ParseError, DefusedXmlException) as e:
        raise BeerXMLParseError(f"Invalid XML format: {str(e)}")

    root = tree.getroot()

    # Handle both RECIPES and RECIPE as root elements
    if root.tag == "RECIPE":
        recipe_elements = [root]
    elif root.tag == "RECIPES":
        recipe_elements = root.findall("RECIPE")
    else:
        raise BeerXMLParseError(
            f"Invalid root element: expected RECIPES or RECIPE, got {root.tag}"
        )

    if not recipe_elements:
        raise BeerXMLParseError("No valid recipes found")

    recipes = []
    for recipe_elem in recipe_elements:
        try:
            recipe = _parse_recipe(recipe_elem)
            recipes.append(recipe)
        except ValidationError:
            # Skip recipes that fail validation
            pass

    if not recipes:
        raise BeerXMLParseError("No valid recipes could be parsed from XML")

    return recipes


def validate_beerxml(xml_content: bytes) -> Dict[str, Any]:
    """
    Validate BeerXML content without parsing into full objects.

    Args:
        xml_content: Raw XML content as bytes

    Returns:
        Dictionary with validation results:
        {
            "valid": bool,
            "recipe_count": int,
            "errors": List[str],
            "warnings": List[str]
        }
    """
    result = {"valid": True, "recipe_count": 0, "errors": [], "warnings": []}

    try:
        tree = ET.ElementTree(safe_fromstring(xml_content))
    except (ET.ParseError, DefusedXmlException) as e:
        result["valid"] = False
        result["errors"].append(f"Invalid XML format: {str(e)}")
        return result

    root = tree.getroot()

    # Check root element
    if root.tag not in ("RECIPES", "RECIPE"):
        result["valid"] = False
        result["errors"].append(
            f"Invalid root element: expected RECIPES or RECIPE, got {root.tag}"
        )
        return result

    # Get recipe elements
    if root.tag == "RECIPE":
        recipe_elements = [root]
    else:
        recipe_elements = root.findall("RECIPE")

    if not recipe_elements:
        result["valid"] = False
        result["errors"].append("No RECIPE elements found in XML")
        return result

    result["recipe_count"] = len(recipe_elements)

    # Validate each recipe has required fields
    for i, recipe_elem in enumerate(recipe_elements, 1):
        name = _get_text(recipe_elem, "NAME")
        if not name:
            result["warnings"].append(f"Recipe {i} missing NAME field")

        version = _get_text(recipe_elem, "VERSION")
        if not version:
            result["warnings"].append(
                f"Recipe {i} ({name or 'unnamed'}) missing VERSION field"
            )

    return result
