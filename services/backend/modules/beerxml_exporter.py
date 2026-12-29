"""
BeerXML Exporter Module

This module provides functionality to export brewing recipes to BeerXML format.
"""

import re
import xml.etree.ElementTree as ET
from types import SimpleNamespace
from typing import List, Optional, Any
# defusedxml's minidom only for the pretty-print re-parse below. That input is
# this module's own output, but the safe parser costs nothing and keeps the
# stdlib XML parsers out of the backend altogether.
from defusedxml import minidom
import Database.Models as models
from modules.addition_units import amount_text, recipe_unit_of
from modules.brew_losses import weight_of_litres
from modules.brewing_calculations import HOP_USE_HOP_STAND, hop_use_kind
from modules.colour import beerxml_fermentable_colour_unit, stored_malt_colour_in
from modules.dry_hop_time import (
    MINUTES_PER_DAY, addition_minutes, days_text, dry_hop_days, is_dry_hop, is_fermenter_use,
)
from modules.recipe_estimates import recipe_efficiency
from modules.shared_recipe_format import stated_volumes
from modules.style_matching import srm_bound


class BeerXMLExportError(Exception):
    """Custom exception for BeerXML export errors"""


GRAMS_PER_KILOGRAM = 1000.0
MILLILITRES_PER_LITRE = 1000.0

_SHOWN_AMOUNT = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*([^\W\d_].*?)\s*$")
MILLILITRE_WORDS = {"ml", "millilitre", "millilitres", "milliliter", "milliliters"}
LITRE_WORDS = {"l", "lt", "ltr", "litre", "litres", "liter", "liters"}


def shown_unit_of_same_number(amount: Any, display_amount: Optional[str]) -> Optional[str]:
    """The unit a row's display text gives to the very number in ``amount``.

    "2 items" beside 2 answers "items"; "1 tsp" beside 4.93 (which is that
    teaspoon in millilitres) answers None, and so does a row without the text.
    """
    shown = _SHOWN_AMOUNT.match(display_amount or "")
    if not shown or not amount:
        return None
    if abs(float(shown.group(1).replace(",", ".")) - amount) >= 0.01 * amount:
        return None
    return shown.group(2).lower()


def _grams_to_kg(amount: Any) -> Any:
    """Convert grams back to BeerXML kilograms (#113, #153).

    Hops and weighed yeasts and miscs are stored in grams; BeerXML AMOUNT must
    be kg, so divide on export to keep round-trips valid.
    """
    if amount is None:
        return None
    try:
        return float(amount) / GRAMS_PER_KILOGRAM
    except (TypeError, ValueError):
        return amount


# The words BeerXML 1.0 allows, and what HoppyBrew's own ones come to there.
# Other programs refuse or misfile a word they do not know.
_MISC_USES = ("Boil", "Mash", "Primary", "Secondary", "Bottling")
_OWN_MISC_USES = {
    # In the fermenter before the yeast, and there again once it is done.
    "must": "Primary",
    "stabilise": "Secondary",
    "whirlpool": "Boil",
}
_MISC_TYPES = ("Spice", "Fining", "Water Agent", "Herb", "Flavor", "Other")
_OWN_MISC_TYPES = {
    "water treatment": "Water Agent",
    **dict.fromkeys(("nutrient", "enzyme", "stabiliser", "acid", "tannin"), "Other"),
}


def _add_word(
    parent: ET.Element, tag: str, word: Optional[str], allowed: tuple, own: dict
) -> None:
    """``word`` as the format has it, and HoppyBrew's own beside it.

    ``HOPPYBREW_USE`` and ``HOPPYBREW_TYPE`` are for our own import only; others
    pass over a name they don't know. A word nobody can place stays as it is.
    """
    key = (word or "").strip().lower()
    standard = {name.lower(): name for name in allowed}
    _add_element(parent, tag, standard.get(key) or own.get(key) or word)
    if key in own:
        _add_element(parent, f"HOPPYBREW_{tag}", word)


#: What XML has no place for, such as the line break Word leaves in a pasted
#: text. One of them in one note, and no recipe could be exported.
_NOT_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def _for_xml(text: str) -> str:
    """``text`` with only the characters an XML file can hold."""
    # Half a character (a lone surrogate) cannot be written as UTF-8 at all.
    whole = text.encode("utf-8", "ignore").decode("utf-8")
    return _NOT_XML.sub("", whole.replace("\v", "\n"))


def _add_element(
    parent: ET.Element, tag: str, text: Any, optional: bool = True
) -> Optional[ET.Element]:
    """
    Add a child element with text content to a parent element.

    Args:
        parent: Parent XML element
        tag: Tag name for the new element
        text: Text content (will be converted to string)
        optional: If True, skip if text is None or empty

    Returns:
        The created element or None if skipped
    """
    if optional and (text is None or text == ""):
        return None

    elem = ET.SubElement(parent, tag)
    if text is not None:
        elem.text = _for_xml(str(text))
    return elem


def _hop_use(use: Optional[str]) -> Optional[str]:
    """``USE`` in the format's words: Boil, Dry Hop, Mash, First Wort, Aroma.

    A whirlpool, hop stand or flameout addition is its Aroma. The import reads
    that as a whirlpool again.
    """
    return "Aroma" if hop_use_kind(use) == HOP_USE_HOP_STAND else use


def _export_hop(parent: ET.Element, hop: models.RecipeHop) -> None:
    """Export a hop to BeerXML format"""
    hop_elem = ET.SubElement(parent, "HOP")
    time, display_time = hop.time, hop.display_time
    if time is not None and is_dry_hop(hop.use):
        # Days here, minutes in BeerXML; the text says how long it is (#222).
        days = dry_hop_days(time, display_time)
        time, display_time = float(round(days * MINUTES_PER_DAY)), days_text(days)

    _add_element(hop_elem, "NAME", hop.name, optional=False)
    _add_element(hop_elem, "VERSION", hop.version or 1)
    _add_element(hop_elem, "ALPHA", hop.alpha)
    # Stored canonically in grams; BeerXML AMOUNT is kilograms (#113).
    _add_element(hop_elem, "AMOUNT", _grams_to_kg(hop.amount))
    _add_element(hop_elem, "USE", _hop_use(hop.use))
    _add_element(hop_elem, "TIME", time)
    _add_element(hop_elem, "NOTES", hop.notes)
    _add_element(hop_elem, "TYPE", hop.type)
    _add_element(hop_elem, "FORM", hop.form)
    _add_element(hop_elem, "BETA", hop.beta)
    _add_element(hop_elem, "HSI", hop.hsi)
    _add_element(hop_elem, "ORIGIN", hop.origin)
    _add_element(hop_elem, "SUBSTITUTES", hop.substitutes)
    _add_element(hop_elem, "HUMULENE", hop.humulene)
    _add_element(hop_elem, "CARYOPHYLLENE", hop.caryophyllene)
    _add_element(hop_elem, "COHUMULONE", hop.cohumulone)
    _add_element(hop_elem, "MYRCENE", hop.myrcene)
    _add_element(hop_elem, "DISPLAY_AMOUNT", hop.display_amount)
    _add_element(hop_elem, "INVENTORY", hop.inventory)
    _add_element(hop_elem, "DISPLAY_TIME", display_time)


def _export_fermentable(
    parent: ET.Element, fermentable: models.RecipeFermentable
) -> None:
    """Export a fermentable to BeerXML format"""
    ferm_elem = ET.SubElement(parent, "FERMENTABLE")
    amount, potential, display_amount = (
        fermentable.amount, fermentable.potential, fermentable.display_amount
    )
    # The format has kilograms only. Our own import reads the litres back (#461).
    litres = amount if fermentable.amount_is_weight is False else None
    if litres is not None:
        kilograms, by_weight = weight_of_litres(litres, potential)
        amount = round(kilograms, 4)
        potential = None if by_weight is None else round(by_weight, 5)
        display_amount = display_amount or f"{litres:g} L"

    _add_element(ferm_elem, "NAME", fermentable.name, optional=False)
    _add_element(ferm_elem, "VERSION", fermentable.version or 1)
    _add_element(ferm_elem, "TYPE", fermentable.type)
    _add_element(ferm_elem, "AMOUNT", amount)
    _add_element(ferm_elem, "YIELD", fermentable.yield_)
    # Stored as SRM; BeerXML's COLOR is Lovibond (SRM for a liquid extract).
    colour = stored_malt_colour_in(
        fermentable.color, beerxml_fermentable_colour_unit(fermentable.type)
    )
    _add_element(ferm_elem, "COLOR", None if colour is None else round(colour, 2))

    if fermentable.add_after_boil is not None:
        _add_element(
            ferm_elem,
            "ADD_AFTER_BOIL",
            "TRUE" if fermentable.add_after_boil else "FALSE",
        )

    _add_element(ferm_elem, "ORIGIN", fermentable.origin)
    _add_element(ferm_elem, "SUPPLIER", fermentable.supplier)
    _add_element(ferm_elem, "NOTES", fermentable.notes)
    _add_element(ferm_elem, "COARSE_FINE_DIFF", fermentable.coarse_fine_diff)
    _add_element(ferm_elem, "MOISTURE", fermentable.moisture)
    _add_element(ferm_elem, "DIASTATIC_POWER", fermentable.diastatic_power)
    _add_element(ferm_elem, "PROTEIN", fermentable.protein)
    _add_element(ferm_elem, "MAX_IN_BATCH", fermentable.max_in_batch)

    if fermentable.recommend_mash is not None:
        _add_element(
            ferm_elem,
            "RECOMMEND_MASH",
            "TRUE" if fermentable.recommend_mash else "FALSE",
        )

    # BeerXML has no words for these two. Others pass over a name they don't
    # know; HoppyBrew reads them back (#276).
    if fermentable.exclude_from_total:
        _add_element(ferm_elem, "EXCLUDE_FROM_TOTAL", "TRUE")
    if fermentable.not_fermentable:
        _add_element(ferm_elem, "NOT_FERMENTABLE", "TRUE")
    if litres is not None:
        _add_element(ferm_elem, "HOPPYBREW_LITRES", litres)
        _add_element(ferm_elem, "HOPPYBREW_GRAVITY", fermentable.potential)

    _add_element(ferm_elem, "IBU_GAL_PER_LB", fermentable.ibu_gal_per_lb)
    _add_element(ferm_elem, "DISPLAY_AMOUNT", display_amount)
    _add_element(ferm_elem, "POTENTIAL", potential)
    _add_element(ferm_elem, "INVENTORY", fermentable.inventory)
    _add_element(ferm_elem, "DISPLAY_COLOR", fermentable.display_color)


def _yeast_text(yeast: models.RecipeYeast) -> Optional[str]:
    """What the amount is, in words: AMOUNT alone reads as litres for packs."""
    if yeast.amount is None:
        return yeast.display_amount
    return f"{yeast.amount:g} {'g' if yeast.amount_is_weight else 'pkg'}"


def _export_yeast(parent: ET.Element, yeast: models.RecipeYeast) -> None:
    """Export a yeast to BeerXML format"""
    yeast_elem = ET.SubElement(parent, "YEAST")

    _add_element(yeast_elem, "NAME", yeast.name, optional=False)
    _add_element(yeast_elem, "VERSION", yeast.version or 1)
    _add_element(yeast_elem, "TYPE", yeast.type)
    _add_element(yeast_elem, "FORM", yeast.form)
    _add_element(
        yeast_elem,
        "AMOUNT",
        _grams_to_kg(yeast.amount) if yeast.amount_is_weight else yeast.amount,
    )

    if yeast.amount_is_weight is not None:
        _add_element(
            yeast_elem,
            "AMOUNT_IS_WEIGHT",
            "TRUE" if yeast.amount_is_weight else "FALSE",
        )

    _add_element(yeast_elem, "LABORATORY", yeast.laboratory)
    _add_element(yeast_elem, "PRODUCT_ID", yeast.product_id)
    _add_element(yeast_elem, "MIN_TEMPERATURE", yeast.min_temperature)
    _add_element(yeast_elem, "MAX_TEMPERATURE", yeast.max_temperature)
    _add_element(yeast_elem, "FLOCCULATION", yeast.flocculation)
    _add_element(yeast_elem, "ATTENUATION", yeast.attenuation)
    _add_element(yeast_elem, "NOTES", yeast.notes)
    _add_element(yeast_elem, "BEST_FOR", yeast.best_for)
    _add_element(yeast_elem, "MAX_REUSE", yeast.max_reuse)
    _add_element(yeast_elem, "TIMES_CULTURED", yeast.times_cultured)

    if yeast.add_to_secondary is not None:
        _add_element(
            yeast_elem,
            "ADD_TO_SECONDARY",
            "TRUE" if yeast.add_to_secondary else "FALSE",
        )

    _add_element(yeast_elem, "DISPLAY_AMOUNT", _yeast_text(yeast))
    _add_element(yeast_elem, "DISP_MIN_TEMP", yeast.disp_min_temp)
    _add_element(yeast_elem, "DISP_MAX_TEMP", yeast.disp_max_temp)
    _add_element(yeast_elem, "INVENTORY", yeast.inventory)
    _add_element(yeast_elem, "CULTURE_DATE", yeast.culture_date)


def _misc_amount(misc: models.RecipeMisc) -> Any:
    """A misc's AMOUNT: kilograms when weighed, litres when not (#153, #165).

    A row counted in something else ("2 items") keeps its number, as other
    brewing programs write it.
    """
    if misc.amount is None:
        return None
    if misc.amount_is_weight:
        return _grams_to_kg(misc.amount)
    unit = shown_unit_of_same_number(misc.amount, misc.display_amount)
    if unit is not None and unit not in MILLILITRE_WORDS:
        return misc.amount
    return misc.amount / MILLILITRES_PER_LITRE


def _export_misc(parent: ET.Element, misc: models.RecipeMisc) -> None:
    """Export a miscellaneous ingredient to BeerXML format"""
    misc_elem = ET.SubElement(parent, "MISC")
    time, display_time = addition_minutes(misc.time, misc.display_time), misc.display_time
    if time and time >= MINUTES_PER_DAY and is_fermenter_use(misc.use):
        display_time = days_text(round(time / MINUTES_PER_DAY, 2))

    display_amount = misc.display_amount
    if not display_amount and misc.amount is not None:
        # BeerXML has no word for "no unit": the number alone says it, and the
        # import reads it so (#302). A unit is said too, as 1.2 can also be the
        # grams of an old file (``recipe_service.beerxml_misc_amount``).
        unit = recipe_unit_of(misc)
        display_amount = amount_text(misc.amount, unit) if unit else f"{misc.amount:.12g}"

    _add_element(misc_elem, "NAME", misc.name, optional=False)
    _add_element(misc_elem, "VERSION", misc.version or 1)
    _add_word(misc_elem, "TYPE", misc.type, _MISC_TYPES, _OWN_MISC_TYPES)
    _add_word(misc_elem, "USE", misc.use, _MISC_USES, _OWN_MISC_USES)
    _add_element(
        misc_elem,
        "AMOUNT",
        _misc_amount(misc),
    )
    _add_element(misc_elem, "TIME", time)

    if misc.amount_is_weight is not None:
        _add_element(
            misc_elem, "AMOUNT_IS_WEIGHT", "TRUE" if misc.amount_is_weight else "FALSE"
        )

    _add_element(misc_elem, "USE_FOR", misc.use_for)
    _add_element(misc_elem, "NOTES", misc.notes)
    _add_element(misc_elem, "DISPLAY_AMOUNT", display_amount)
    _add_element(misc_elem, "INVENTORY", misc.inventory)
    _add_element(misc_elem, "DISPLAY_TIME", display_time)
    _add_element(misc_elem, "BATCH_SIZE", misc.batch_size)


def _add_columns(parent: ET.Element, row: Any, tags: str) -> None:
    """The columns of ``row`` that BeerXML calls by the same name."""
    for tag in tags.split():
        value = getattr(row, tag.lower())
        if isinstance(value, bool):
            value = "TRUE" if value else "FALSE"
        _add_element(parent, tag, value)


def _export_style(parent: ET.Element, recipe: models.Recipes) -> None:
    """The style as an import wrote it, or the one chosen since (#276)."""
    profile, chosen = recipe.style_profile, recipe.style
    if chosen is not None and (
        profile is None or (profile.name or "").lower() != chosen.name.lower()
    ):
        style_elem = ET.SubElement(parent, "STYLE")
        code = re.fullmatch(r"(\d*)(.*)", chosen.style_code or "", re.DOTALL)
        _add_element(style_elem, "NAME", chosen.name)
        _add_element(style_elem, "VERSION", 1)
        _add_element(style_elem, "CATEGORY", chosen.category.name if chosen.category else None)
        _add_element(style_elem, "CATEGORY_NUMBER", code.group(1))
        _add_element(style_elem, "STYLE_LETTER", code.group(2))
        guide = chosen.guideline_source
        _add_element(style_elem, "STYLE_GUIDE", guide.name if guide else None)
        _add_columns(style_elem, chosen, "OG_MIN OG_MAX FG_MIN FG_MAX IBU_MIN IBU_MAX")
        _add_element(style_elem, "COLOR_MIN", srm_bound(chosen.color_min_srm, chosen.color_min_ebc))
        _add_element(style_elem, "COLOR_MAX", srm_bound(chosen.color_max_srm, chosen.color_max_ebc))
        _add_columns(style_elem, chosen, "ABV_MIN ABV_MAX")
    elif profile is not None and profile.name:
        style_elem = ET.SubElement(parent, "STYLE")
        _add_element(style_elem, "NAME", profile.name)
        _add_element(style_elem, "VERSION", profile.version or 1)
        _add_columns(
            style_elem, profile,
            "CATEGORY CATEGORY_NUMBER STYLE_LETTER STYLE_GUIDE TYPE OG_MIN OG_MAX FG_MIN FG_MAX "
            "IBU_MIN IBU_MAX COLOR_MIN COLOR_MAX CARB_MIN CARB_MAX ABV_MIN ABV_MAX NOTES PROFILE "
            "INGREDIENTS EXAMPLES",
        )


def _export_equipment(parent: ET.Element, recipe: models.Recipes) -> None:
    equipment = recipe.equipment
    if equipment is None:
        return
    elem = ET.SubElement(parent, "EQUIPMENT")
    _add_element(elem, "NAME", equipment.name, optional=False)
    _add_element(elem, "VERSION", equipment.version or 1)
    # Required there; here they are the recipe's, not the pot's (#451).
    _add_element(elem, "BOIL_SIZE", recipe.boil_size)
    _add_element(elem, "BATCH_SIZE", recipe.batch_size)
    _add_columns(
        elem, equipment,
        "TUN_VOLUME TUN_WEIGHT TUN_SPECIFIC_HEAT TOP_UP_WATER TRUB_CHILLER_LOSS EVAP_RATE",
    )
    _add_element(elem, "BOIL_TIME", recipe.boil_time)
    _add_columns(elem, equipment, "CALC_BOIL_VOLUME")
    # The format's own tag is a loss; the dead space that reaches the kettle is
    # none, so it goes under a tag of ours that other programs skip (#310).
    _add_element(elem, "LAUTER_DEADSPACE", equipment.mash_tun_loss)
    _add_element(elem, "MASH_TUN_DEADSPACE", equipment.lauter_deadspace)
    _add_columns(elem, equipment, "TOP_UP_KETTLE HOP_UTILIZATION NOTES")


def _shared_water(recipe: models.Recipes) -> List[Any]:
    """The water a copied shared recipe says it aims for (``shared_source``)."""
    said = (recipe.shared_source or {}).get("water")
    if not said:
        return []
    ions = ("calcium", "bicarbonate", "sulfate", "chloride", "sodium", "magnesium")
    return [
        SimpleNamespace(
            name=recipe.name, version=None, ph=None, description=None,
            **{ion: said.get(f"{ion}_ppm") for ion in ions},
        )
    ]


def _export_waters(parent: ET.Element, recipe: models.Recipes) -> None:
    kept = recipe.water_profiles
    found = kept or _shared_water(recipe)
    if not found:
        return
    waters = ET.SubElement(parent, "WATERS")
    for water in found:
        elem = ET.SubElement(waters, "WATER")
        _add_element(elem, "NAME", water.name, optional=False)
        _add_element(elem, "VERSION", water.version or 1)
        target = not kept or (
            water is recipe.target_water_profile and water is not recipe.source_water_profile
        )
        # The litres used. Nothing of the water it aims for goes in the kettle.
        _add_element(elem, "AMOUNT", 0 if target else recipe.boil_size or recipe.batch_size)
        _add_columns(elem, water, "CALCIUM BICARBONATE SULFATE CHLORIDE SODIUM MAGNESIUM PH")
        _add_element(elem, "NOTES", water.description)
        # HoppyBrew's own, so that an import knows which of the two it is.
        _add_element(elem, "PROFILE_TYPE", "target" if target else "source")


def _shared_mash(recipe: models.Recipes) -> Any:
    """The mash of a copied shared recipe (``shared_source``)."""
    said = (recipe.shared_source or {}).get("mash")
    if not said:
        return None
    return SimpleNamespace(
        name=said.get("name") or recipe.name, version=None,
        grain_temp=None, tun_temp=None, sparge_temp=None, ph=None, notes=None,
        steps=[
            SimpleNamespace(
                name=step.get("name"), version=None, type=step.get("type"),
                step_time=step.get("time_min"), step_temp=step.get("temperature_c"),
                ramp_time=None, end_temp=None, description=None,
            )
            for step in said.get("steps", [])
        ],
    )


def mash_of(recipe: models.Recipes) -> Any:
    """The mash it is brewed with: a recipe has none of its own.

    A brewed copy's own batch, the batch a "Brew again" recipe starts from, what
    a copied shared recipe says, or else the newest batch of it that has one.
    """
    own = list(recipe.batches)
    if recipe.made_from_batch is not None:
        own.append(recipe.made_from_batch)
    brewed = sorted(
        (batch for copy in recipe.derived_recipes for batch in copy.batches),
        key=lambda batch: -batch.id,
    )

    def first(batches: List[Any]) -> Any:
        return next((batch.mash_profile for batch in batches if batch.mash_profile), None)

    return first(own) or _shared_mash(recipe) or first(brewed)


def _export_mash(parent: ET.Element, recipe: models.Recipes) -> None:
    mash = mash_of(recipe)
    if mash is None:
        return
    elem = ET.SubElement(parent, "MASH")
    _add_element(elem, "NAME", mash.name, optional=False)
    _add_element(elem, "VERSION", mash.version or 1)
    _add_columns(elem, mash, "GRAIN_TEMP TUN_TEMP SPARGE_TEMP PH NOTES")
    steps = ET.SubElement(elem, "MASH_STEPS")
    for step in mash.steps:
        step_elem = ET.SubElement(steps, "MASH_STEP")
        _add_element(step_elem, "NAME", step.name, optional=False)
        _add_element(step_elem, "VERSION", step.version or 1)
        _add_columns(
            step_elem, step, "TYPE STEP_TIME STEP_TEMP RAMP_TIME END_TEMP DESCRIPTION"
        )


def _export_recipe(parent: ET.Element, recipe: models.Recipes) -> None:
    """Export a single recipe to BeerXML format"""
    recipe_elem = ET.SubElement(parent, "RECIPE")

    # Required fields
    _add_element(recipe_elem, "NAME", recipe.name or "Untitled Recipe", optional=False)
    _add_element(recipe_elem, "VERSION", recipe.version or 1)

    # Optional recipe fields
    _add_element(recipe_elem, "TYPE", recipe.type)
    _add_element(recipe_elem, "BREWER", recipe.brewer)
    _add_element(recipe_elem, "ASST_BREWER", recipe.asst_brewer)
    _add_element(recipe_elem, "BATCH_SIZE", recipe.batch_size)
    _add_element(recipe_elem, "BOIL_SIZE", recipe.boil_size)
    _add_element(recipe_elem, "BOIL_TIME", recipe.boil_time)
    # The gear's when the recipe has none of its own: the figures are worked out
    # with it, and BeerXML has no place for it at the gear.
    _add_element(recipe_elem, "EFFICIENCY", recipe_efficiency(recipe))

    # Hops
    if recipe.hops:
        hops_elem = ET.SubElement(recipe_elem, "HOPS")
        for hop in recipe.hops:
            _export_hop(hops_elem, hop)

    # Fermentables
    if recipe.fermentables:
        fermentables_elem = ET.SubElement(recipe_elem, "FERMENTABLES")
        for fermentable in recipe.fermentables:
            _export_fermentable(fermentables_elem, fermentable)

    # Yeasts
    if recipe.yeasts:
        yeasts_elem = ET.SubElement(recipe_elem, "YEASTS")
        for yeast in recipe.yeasts:
            _export_yeast(yeasts_elem, yeast)

    # Miscs
    if recipe.miscs:
        miscs_elem = ET.SubElement(recipe_elem, "MISCS")
        for misc in recipe.miscs:
            _export_misc(miscs_elem, misc)

    _export_style(recipe_elem, recipe)
    _export_equipment(recipe_elem, recipe)
    _export_waters(recipe_elem, recipe)
    _export_mash(recipe_elem, recipe)

    # Additional recipe fields
    _add_element(recipe_elem, "NOTES", recipe.notes)
    _add_element(recipe_elem, "TASTE_NOTES", recipe.taste_notes)
    _add_element(recipe_elem, "TASTE_RATING", recipe.taste_rating)
    _add_element(recipe_elem, "OG", recipe.og)
    _add_element(recipe_elem, "FG", recipe.fg)
    _add_element(recipe_elem, "FERMENTATION_STAGES", recipe.fermentation_stages)
    _add_element(recipe_elem, "PRIMARY_AGE", recipe.primary_age)
    _add_element(recipe_elem, "PRIMARY_TEMP", recipe.primary_temp)
    _add_element(recipe_elem, "SECONDARY_AGE", recipe.secondary_age)
    _add_element(recipe_elem, "SECONDARY_TEMP", recipe.secondary_temp)
    _add_element(recipe_elem, "TERTIARY_AGE", recipe.tertiary_age)
    _add_element(recipe_elem, "TERTIARY_TEMP", recipe.tertiary_temp)
    _add_element(recipe_elem, "AGE", recipe.age)
    _add_element(recipe_elem, "AGE_TEMP", recipe.age_temp)
    _add_element(recipe_elem, "CARBONATION_USED", recipe.carbonation_used)
    _add_element(recipe_elem, "CARBONATION", stated_volumes(recipe.carbonation_used))
    _add_element(recipe_elem, "EST_OG", recipe.est_og)
    _add_element(recipe_elem, "EST_FG", recipe.est_fg)
    _add_element(recipe_elem, "EST_COLOR", recipe.est_color)
    _add_element(recipe_elem, "IBU", recipe.ibu)
    _add_element(recipe_elem, "IBU_METHOD", recipe.ibu_method)
    _add_element(recipe_elem, "EST_ABV", recipe.est_abv)
    _add_element(recipe_elem, "ABV", recipe.abv)
    _add_element(recipe_elem, "ACTUAL_EFFICIENCY", recipe.actual_efficiency)
    _add_element(recipe_elem, "CALORIES", recipe.calories)
    _add_element(recipe_elem, "DISPLAY_BATCH_SIZE", recipe.display_batch_size)
    _add_element(recipe_elem, "DISPLAY_BOIL_SIZE", recipe.display_boil_size)
    _add_element(recipe_elem, "DISPLAY_OG", recipe.display_og)
    _add_element(recipe_elem, "DISPLAY_FG", recipe.display_fg)
    _add_element(recipe_elem, "DISPLAY_PRIMARY_TEMP", recipe.display_primary_temp)
    _add_element(recipe_elem, "DISPLAY_SECONDARY_TEMP", recipe.display_secondary_temp)
    _add_element(recipe_elem, "DISPLAY_TERTIARY_TEMP", recipe.display_tertiary_temp)
    _add_element(recipe_elem, "DISPLAY_AGE_TEMP", recipe.display_age_temp)


def export_to_beerxml(recipes: List[models.Recipes], pretty_print: bool = True) -> str:
    """
    Export one or more recipes to BeerXML format.

    Args:
        recipes: List of Recipe model objects to export
        pretty_print: If True, format XML with indentation

    Returns:
        BeerXML formatted string

    Raises:
        BeerXMLExportError: If export fails
    """
    if not recipes:
        raise BeerXMLExportError("No recipes provided for export")

    # Create root element
    root = ET.Element("RECIPES")

    # Export each recipe
    for recipe in recipes:
        try:
            _export_recipe(root, recipe)
        except Exception as e:
            raise BeerXMLExportError(
                f"Failed to export recipe '{recipe.name}': {str(e)}"
            )

    # Convert to string
    if pretty_print:
        # Use minidom for pretty printing
        xml_str = ET.tostring(root, encoding="utf-8")
        dom = minidom.parseString(xml_str)
        return dom.toprettyxml(indent="  ", encoding="utf-8").decode("utf-8")
    else:
        # Return compact XML
        tree = ET.ElementTree(root)
        import io

        output = io.BytesIO()
        tree.write(output, encoding="utf-8", xml_declaration=True)
        return output.getvalue().decode("utf-8")


def export_recipe_to_beerxml(recipe: models.Recipes, pretty_print: bool = True) -> str:
    """
    Export a single recipe to BeerXML format.

    Args:
        recipe: Recipe model object to export
        pretty_print: If True, format XML with indentation

    Returns:
        BeerXML formatted string
    """
    return export_to_beerxml([recipe], pretty_print=pretty_print)
