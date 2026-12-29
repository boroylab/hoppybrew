"""A recipe's estimated OG, FG and ABV, worked out from its ingredients.

Until this a recipe built in the app had no OG unless the brewer typed one when
creating it, and with no OG it had no IBU and no ABV either: nothing turned a
grain bill into a gravity. This module does, and ``recipe_service`` stores the
result in ``recipes.est_og``, ``est_fg`` and ``est_abv`` -- the columns the
importers already fill with the exporting program's estimates. No marker
column says which wrote them (that would need a migration): the ``est_``
prefix is the mark that they are estimates, kept apart from the brewer's own
``og``, ``fg`` and ``abv``.

The three figures
-----------------
- **OG** is ``brew_losses.estimated_og``: the brewhouse efficiency the batch
  page measures (#457, #543), solved for the OG, with the same extract maths::

      OG points = (grain points x efficiency + kettle points) / batch size L

  Mashed grain counts at the efficiency, sugar and extract at 100 %. One
  formula, so the OG the recipe page estimates and the OG the batch planner
  re-works at a measured efficiency cannot drift apart. A malt or sugar that
  states no yield counts with the usual one of its kind, where the table of
  "Make it mine" knows it: both pages estimate with this function (#254).
- **FG** from the OG the recipe is shown with -- its own ``og`` when it has
  one, the estimate otherwise -- and the yeast's apparent attenuation::

      FG = 1 + (OG - 1) x (1 - attenuation / 100)

  With more than one yeast the attenuation is the **average** of those that
  state one: a recipe that lists two strains is most often a co-pitch or a
  blend, and the average is the middle of what the two would do alone. A
  yeast without an attenuation is left out of the average. With none at all,
  :data:`TYPICAL_ATTENUATION_PCT` (75 %, a typical ale yeast) is used.
  What the yeast leaves alone, lactose above all, stays in full: only the rest
  of the points is attenuated (:func:`unfermented_share`).
- **ABV** from that OG and the FG the recipe is shown with (its ``fg``, else
  the estimate), with ``brewing_calculations.calculate_abv``.

What goes in after the boil (``add_after_boil``) is not in the OG, which is
read before it, but its sugar ferments all the same (#453). The FG and the ABV
count it on top of the OG (:func:`sugar_after_the_boil`), so they are what the
same recipe gives with that sugar in the kettle.

The efficiency is the recipe's own, else the brewhouse efficiency of its
equipment profile, else :data:`TYPICAL_EFFICIENCY_PCT` (75 %), so a recipe
built from scratch gets a figure; the page says which applies.

Cider
-----
A cider recipe (``beverage_type``) has no grain bill and no efficiency: its
three figures are the must's (``modules.must``), with the same rule about the
recipe's own ``og`` and ``fg``. Beer is everything above, unchanged.

What is never touched
---------------------
``og``, ``fg`` and ``abv`` are the brewer's own figures, typed or imported; this
module only reads them. An imported recipe's figures display as before.

Pure: no database access; the functions take ORM rows or schema objects and
read attributes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any, Iterable, Optional

from modules.brew_losses import bill_points, estimated_og, fermentables_from_rows
from modules.brewing_calculations import ABV_FACTOR, calculate_abv
from modules.colour import stored_malt_colour_in
from modules.make_it_mine import equivalents
from modules.must import estimate_must, must_abv, must_rows

#: The estimate columns: a request that writes one itself is not re-estimated over.
ESTIMATE_COLUMNS = ("est_og", "est_fg", "est_abv")

#: Apparent attenuation used when no yeast states one: a typical ale yeast.
TYPICAL_ATTENUATION_PCT = 75.0
#: Brewhouse efficiency used when neither the recipe nor its equipment has one.
TYPICAL_EFFICIENCY_PCT = 75.0

# Sugars and sweeteners beer yeast does not ferment, by name: a beer's row is
# seldom marked ``not_fermentable``. The words of ``lib/must.ts``, and lactose in
# Slovak and Czech.
_NOT_FERMENTED = re.compile(
    r"\bla[ck]t[oó]s|lakt[oó]z|milk sugar|mliečny cukor|mléčný cukr"
    r"|erythritol|xylitol|stevia|sucralose|sorbitol|maltodextrin",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class AfterTheBoil:
    """What went in after the boil, as gravity on top of the OG (0.0072 is 7.2 points)."""

    gravity: float = 0.0
    #: The part of ``gravity`` that no yeast ferments.
    unfermented: float = 0.0
    names: tuple = ()
    #: What cannot be counted: no amount, or nothing that says how much sugar it has.
    unknown: tuple = ()


NOTHING_AFTER_THE_BOIL = AfterTheBoil()


@dataclass(frozen=True)
class RecipeEstimates:
    """What :func:`estimate_recipe` worked out; any figure may be None."""

    og: Optional[float] = None
    fg: Optional[float] = None
    abv: Optional[float] = None
    efficiency_pct: Optional[float] = None
    attenuation_pct: Optional[float] = None

    @property
    def any(self) -> bool:
        return any(value is not None for value in (self.og, self.fg, self.abv))


def _number(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number else None  # NaN is not a number here


def _gravity(value: Any) -> Optional[float]:
    """A plausible specific gravity, or None. ``Gravity`` refuses below 0.9."""
    number = _number(value)
    return number if number is not None and 0.9 <= number < 1.2 else None


def _with_usual_yield(row: Any) -> Any:
    """``row``, with the yield its kind usually has when it states none."""
    if getattr(row, "yield_", None) or getattr(row, "potential", None):
        return row
    match = equivalents.classify(
        equivalents.FERMENTABLE,
        getattr(row, "name", None),
        maker=getattr(row, "supplier", None),
        ebc=stored_malt_colour_in(getattr(row, "color", None), "ebc"),
    )
    extract = (equivalents.group(equivalents.FERMENTABLE, match.key) or {}).get("extract") if match else None
    if not extract:
        return row
    return SimpleNamespace(
        name=getattr(row, "name", None),
        amount=getattr(row, "amount", None),
        amount_is_weight=getattr(row, "amount_is_weight", None),
        type=getattr(row, "type", None),
        add_after_boil=getattr(row, "add_after_boil", False),
        yield_=extract,
    )


def recipe_efficiency(recipe: Any) -> Optional[float]:
    """The brewhouse efficiency an estimate uses: the recipe's, else its equipment's.

    None when neither has a usable one (above 0, at most 100); the caller
    then falls back to :data:`TYPICAL_EFFICIENCY_PCT`.
    """
    for value in (
        getattr(recipe, "efficiency", None),
        getattr(getattr(recipe, "equipment", None), "brewhouse_efficiency", None),
    ):
        number = _number(value)
        if number is not None and 0 < number <= 100:
            return number
    return None


def yeast_attenuation(yeasts: Optional[Iterable[Any]]) -> Optional[float]:
    """Average apparent attenuation of the yeasts that state one, in percent.

    A value at or below 1 is read as a fraction (0.78 is 78 %), which some
    exports write; anything outside (0, 100] after that is ignored.
    """
    values = []
    for yeast in yeasts or ():
        number = _number(getattr(yeast, "attenuation", None))
        if number is None:
            continue
        if 0 < number <= 1:
            number *= 100.0
        if 0 < number <= 100:
            values.append(number)
    if not values:
        return None
    return sum(values) / len(values)


def _stays(row: Any) -> bool:
    """Whether the yeast leaves this row: its mark, else its name."""
    marked = getattr(row, "not_fermentable", None)
    return marked if marked is not None else bool(_NOT_FERMENTED.search(getattr(row, "name", None) or ""))


def what_it_gives(row: Any) -> tuple:
    """What an estimate reads of a malt or sugar beside its amount, its name included."""
    return _stays(row), fermentables_from_rows([_with_usual_yield(row)])[0].points_per_kg()


def unfermented_share(rows: Iterable[Any], efficiency_pct: float) -> float:
    """The share of the wort's points, 0 to 1, that no beer yeast ferments."""
    rows = [(_stays(row), _with_usual_yield(row)) for row in rows]

    def points(bill) -> float:
        grain, kettle, _ = bill_points(fermentables_from_rows(bill))
        return grain * efficiency_pct / 100.0 + kettle

    total = points(row for _, row in rows)
    return points(row for stays, row in rows if stays) / total if total > 0 else 0.0


def sugar_after_the_boil(rows: Optional[Iterable[Any]], litres: Optional[float]) -> AfterTheBoil:
    """The gravity that the rows marked ``add_after_boil`` add in ``litres``.

    Sugar dissolves completely, so it counts at 100 %. A grain gives nothing
    without a mash and is left out.
    """
    late = [row for row in rows or () if getattr(row, "add_after_boil", False)]
    litres = _number(litres)
    if not late or litres is None or litres <= 0:
        return NOTHING_AFTER_THE_BOIL
    gravity = unfermented = 0.0
    names, unknown = [], []
    for row in late:
        if (getattr(row, "type", None) or "").strip().lower() == "grain":
            continue
        name = getattr(row, "name", None) or "?"
        per_kg = fermentables_from_rows([_with_usual_yield(row)])[0].points_per_kg()
        amount = _number(getattr(row, "amount", None))
        if per_kg is None or amount is None or amount < 0:
            unknown.append(name)
        elif per_kg and amount:
            adds = amount * per_kg / litres / 1000.0
            gravity += adds
            unfermented += adds if _stays(row) else 0.0
            names.append(name)
    return AfterTheBoil(gravity, unfermented, tuple(names), tuple(unknown))


def after_the_boil(recipe: Any) -> AfterTheBoil:
    """:func:`sugar_after_the_boil` of a recipe; none in a cider, whose OG has all its sugar."""
    if getattr(recipe, "beverage_type", None) == "cider":
        return NOTHING_AFTER_THE_BOIL
    return sugar_after_the_boil(getattr(recipe, "fermentables", None), getattr(recipe, "batch_size", None))


def after_the_boil_note(
    late: AfterTheBoil, og: Optional[float], fg: Optional[float], abv: Optional[float]
) -> Optional[str]:
    """Whether ``abv`` counts what went in after the boil, for the brewer; else None.

    An ABV stored before it did, or by a program that does not, says so. One
    that is neither, such as a figure typed by hand, is not ours to explain.
    """
    if not (late.names or late.unknown) or og is None or fg is None or abv is None:
        return None

    def is_it(start: float) -> bool:
        return abs((start - fg) * ABV_FACTOR - abv) < 0.03

    names, unknown = ", ".join(late.names), ", ".join(late.unknown)
    if names and is_it(og + late.gravity):
        if unknown:
            return (
                f"The ABV counts what went in after the boil: {names}, but not {unknown}, "
                "whose sugar is not known."
            )
        return f"The ABV counts what went in after the boil: {names}. The OG is from before it."
    if is_it(og):
        return f"The ABV leaves out what went in after the boil: {', '.join(late.names + late.unknown)}."
    return None


def abv_note(recipe: Any) -> Optional[str]:
    """:func:`after_the_boil_note` for the ABV a recipe is shown with."""
    abv = getattr(recipe, "abv", None)
    return after_the_boil_note(
        after_the_boil(recipe),
        _gravity(getattr(recipe, "og", None)) or _gravity(getattr(recipe, "est_og", None)),
        _gravity(getattr(recipe, "fg", None)) or _gravity(getattr(recipe, "est_fg", None)),
        abv if abv is not None else getattr(recipe, "est_abv", None),
    )


def estimated_fg(
    og: Optional[float], attenuation_pct: Optional[float], unfermented: float = 0.0
) -> Optional[float]:
    """``1 + (OG - 1) x (1 - attenuation)``; None without an OG above 1.

    ``unfermented`` is the share of the points that is not attenuated at all.
    """
    if og is None or og <= 1:
        return None
    if attenuation_pct is None or not 0 < attenuation_pct <= 100:
        attenuation_pct = TYPICAL_ATTENUATION_PCT
    return 1.0 + (og - 1.0) * (1.0 - attenuation_pct / 100.0 * (1.0 - unfermented))


def estimated_abv(og: Optional[float], fg: Optional[float]) -> Optional[float]:
    """``calculate_abv`` of the two, or None when it cannot be worked out."""
    if og is None or fg is None:
        return None
    try:
        return calculate_abv(og, fg)
    except ValueError:
        return None


def estimate_recipe(recipe: Any) -> RecipeEstimates:
    """The recipe's estimated OG, FG and ABV; see the module docstring.

    ``recipe`` is an ORM ``Recipes`` row or a ``schemas.Recipe``: it needs
    ``fermentables``, ``yeasts``, ``batch_size``, ``efficiency``, ``og``,
    ``fg`` and optionally ``equipment``.
    """
    if getattr(recipe, "beverage_type", None) == "cider":
        return _estimate_cider(recipe)
    efficiency = recipe_efficiency(recipe)
    if efficiency is None:
        efficiency = TYPICAL_EFFICIENCY_PCT
    rows = list(getattr(recipe, "fermentables", None) or ())
    og = estimated_og(
        fermentables_from_rows(_with_usual_yield(row) for row in rows),
        _number(getattr(recipe, "batch_size", None)),
        efficiency,
    )
    og = round(og, 4) if og is not None else None

    attenuation = yeast_attenuation(getattr(recipe, "yeasts", None))
    shown_og = _gravity(getattr(recipe, "og", None)) or og
    share = unfermented_share(rows, efficiency)
    late = after_the_boil(recipe)
    full = None if shown_og is None else shown_og + late.gravity
    if late.gravity and full > 1:
        share = (share * (shown_og - 1.0) + late.unfermented) / (full - 1.0)
    fg = estimated_fg(full, attenuation, share)
    fg = round(fg, 4) if fg is not None else None
    shown_fg = _gravity(getattr(recipe, "fg", None)) or fg
    abv = estimated_abv(full, shown_fg)
    abv = round(abv, 2) if abv is not None else None
    return RecipeEstimates(
        og=og,
        fg=fg,
        abv=abv,
        efficiency_pct=efficiency,
        attenuation_pct=attenuation if attenuation is not None else TYPICAL_ATTENUATION_PCT,
    )


def _estimate_cider(recipe: Any) -> RecipeEstimates:
    """A cider's figures: the must's gravity, fermented out (``modules.must``).

    No efficiency and no attenuation: neither enters it.
    """
    must = estimate_must(must_rows(getattr(recipe, "fermentables", None)))
    og = round(must.og, 4) if must.og is not None else None
    fg = round(must.fg, 4) if must.fg is not None else None
    shown_og = _gravity(getattr(recipe, "og", None)) or og
    shown_fg = _gravity(getattr(recipe, "fg", None)) or fg
    abv = must_abv(shown_og, shown_fg)
    return RecipeEstimates(og=og, fg=fg, abv=round(abv, 2) if abv is not None else None)


def ibu_gravity(recipe: Any) -> Optional[float]:
    """The gravity the IBU is worked out at: the recipe's ``og``, else ``est_og``."""
    return _gravity(getattr(recipe, "og", None)) or _gravity(getattr(recipe, "est_og", None))
