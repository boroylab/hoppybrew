"""The equipment, mash, water and style of a BeerXML recipe (#276).

Profiles are shared by all recipes, so one that is here already is used and
never copied: the same name (without the ``(2)`` an import adds) and every
figure the file states, as ``0114`` joined the waters. A mash is known by its
steps alone, whatever it is called, as in the Brewfather import (#137).

The file is not trusted. A figure outside what the profile's own form takes
is left empty and named in the notes, which the import shows.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Tuple, Type

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session, selectinload

import Database.Models as models
import Database.Schemas as schemas
from Database.Schemas.mash_profiles import MashStepBase
from modules.beerxml_parser import BeerXMLRecipe, UnreadFigure
from modules.brewfather_importer import _base_name, _unique_name, capacity_from_name

#: ``String(255)``, with room for the number a second one of a name gets.
_NAME_MAX = 240
_TEXT_MAX = 255


def _fitting(
    schema: Type[BaseModel], fields: Dict[str, Any], name: str
) -> Tuple[Dict[str, Any], List[UnreadFigure]]:
    """``fields`` without the figures the profile's form would refuse."""
    try:
        schema(**{"name": name, **fields})
    except ValidationError as refused:
        wrong = {error["loc"][0] for error in refused.errors() if error["loc"]} & set(fields)
        return (
            {column: value for column, value in fields.items() if column not in wrong},
            [
                UnreadFigure(ingredient=name, tag=column.upper(), text=str(fields[column]))
                for column in fields
                if column in wrong
            ],
        )
    return fields, []


def _same(kept: Any, stated: Any) -> bool:
    """Whether a row says what the file says. Water is kept with two decimals."""
    if kept is None:
        return False
    if isinstance(stated, str):
        return str(kept).strip().lower() == stated.lower()
    return abs(float(kept) - float(stated)) < 0.0051


def _says(row: Any, fields: Dict[str, Any]) -> bool:
    return all(_same(getattr(row, column), value) for column, value in fields.items())


def _same_steps(kept: List[Any], stated: List[Dict[str, Any]]) -> bool:
    if len(kept) != len(stated):
        return False
    for row, step in zip(kept, stated):
        told = {
            column: value
            for column, value in step.items()
            # A label, and a ramp of no minutes, make no other mash.
            if column not in ("name", "description") and not (column == "ramp_time" and not value)
        }
        if not _says(row, told) or (row.ramp_time and not step.get("ramp_time")):
            return False
    return True


def _short(fields: Dict[str, Any], *columns: str) -> Dict[str, Any]:
    return {
        column: value[:_TEXT_MAX].strip() if column in columns else value
        for column, value in fields.items()
    }


def _equipment(db: Session, stated: Dict[str, Any], owner_id: Optional[int]):
    name = stated.get("name", "")[:_NAME_MAX].strip() or "Imported equipment"
    fields = _short({k: v for k, v in stated.items() if k != "name"}, "notes")
    fields, unread = _fitting(schemas.EquipmentProfileBase, fields, name)
    for row in db.query(models.EquipmentProfiles).order_by(models.EquipmentProfiles.id):
        if _base_name(row.name) == _base_name(name) and _says(row, fields):
            return row, unread
    row = models.EquipmentProfiles(
        name=_unique_name(db, models.EquipmentProfiles, name, fallback=name),
        max_volume=capacity_from_name(name),
        owner_id=owner_id,
        **fields,
    )
    db.add(row)
    return row, unread


def _water(db: Session, stated: Dict[str, Any], owner_id: Optional[int]):
    kind = stated["profile_type"]
    name = stated.get("name", "")[:_NAME_MAX].strip() or f"{kind.title()} water"
    fields = {k: v for k, v in stated.items() if k not in ("name", "amount")}
    fields, unread = _fitting(schemas.WaterProfileBase, fields, name)
    for row in db.query(models.WaterProfiles).order_by(models.WaterProfiles.id):
        if _base_name(row.name) == _base_name(name) and _says(row, fields):
            return row, unread
    row = models.WaterProfiles(
        name=_unique_name(db, models.WaterProfiles, name, fallback=name),
        is_default=False,
        is_custom=True,
        owner_id=owner_id,
        **fields,
    )
    db.add(row)
    return row, unread


def _mash(db: Session, stated: Dict[str, Any], owner_id: Optional[int]):
    name = stated.get("name", "")[:_NAME_MAX].strip() or "Imported mash"
    fields = _short({k: v for k, v in stated.items() if k not in ("name", "steps")}, "notes")
    fields, unread = _fitting(schemas.MashProfileBase, fields, name)
    steps = []
    for step in stated["steps"]:
        step = _short(step, "name", "type", "description")
        kept, wrong = _fitting(MashStepBase, step, step.get("name") or name)
        steps.append(kept)
        unread += wrong
    same = [
        row
        for row in db.query(models.MashProfiles)
        .options(selectinload(models.MashProfiles.steps))
        .order_by(models.MashProfiles.id)
        if _says(row, fields) and _same_steps(row.steps, steps)
    ]
    # Of two that are the same, the one with the file's name.
    same.sort(key=lambda row: _base_name(row.name) != _base_name(name))
    if same:
        return same[0], unread
    row = models.MashProfiles(
        name=_unique_name(db, models.MashProfiles, name, fallback=name),
        owner_id=owner_id,
        steps=[models.MashStep(**step) for step in steps],
        **fields,
    )
    db.add(row)
    return row, unread


def _style(db: Session, recipe: "models.Recipes", stated: Dict[str, Any]) -> None:
    """The style as the file has it, and the one here with its name, if any."""
    from modules.shared_recipes import match_style

    if not stated.get("name"):
        return
    long_texts = ("notes", "profile", "ingredients", "examples")
    recipe.style_profile = models.Styles(
        **_short(stated, *(c for c, v in stated.items() if isinstance(v, str) and c not in long_texts))
    )
    number, letter = stated.get("category_number"), stated.get("style_letter", "")
    recipe.style = match_style(
        db,
        SimpleNamespace(
            name=stated["name"],
            guide=stated.get("style_guide"),
            code=f"{number}{letter}" if number else None,
        ),
        recipe.beverage_type or "beer",
    )


def add_profiles(
    db: Session, recipe: "models.Recipes", parsed: BeerXMLRecipe, owner_id: Optional[int]
) -> Tuple[List[UnreadFigure], List[str]]:
    """Give ``recipe`` what the file says beside its ingredients.

    Returns the figures that could not be used and the notes to show. Does not
    commit: a recipe that fails takes the profiles made for it along.
    """
    unread: List[UnreadFigure] = []
    notes: List[str] = []

    if parsed.equipment:
        recipe.equipment, wrong = _equipment(db, parsed.equipment, owner_id)
        unread += wrong

    # A recipe has one water to brew with and one to aim for. Of a blend it
    # gets the one there is most of.
    for kind in ("source", "target"):
        waters = [water for water in parsed.waters if water["profile_type"] == kind]
        if not waters:
            continue
        waters.sort(key=lambda water: -water.get("amount", 0))
        water, wrong = _water(db, waters[0], owner_id)
        setattr(recipe, f"{kind}_water_profile", water)
        unread += wrong
        notes += [
            f"{recipe.name}: the water \"{other}\" is left out, because a recipe has "
            "one water to brew with."
            for other in (water.get("name", "") for water in waters[1:])
        ]

    if parsed.style:
        _style(db, recipe, parsed.style)

    if parsed.mash.get("steps"):
        mash, wrong = _mash(db, parsed.mash, owner_id)
        unread += wrong
        notes.append(
            f"{recipe.name}: a recipe has no mash of its own. \"{mash.name}\" is in your mash "
            "profiles; choose it when you plan a batch."
        )

    if parsed.measured:
        og, fg = parsed.measured
        notes.append(
            f"{recipe.name}: the file also has gravities measured once, OG {og:.3f} and FG {fg:.3f}. "
            f"The recipe uses the planned ones, OG {parsed.est_og:.3f} and FG {parsed.est_fg:.3f}."
        )

    notes += [
        f"{recipe.name}: the file also has a planned {name} of {planned:.3f}. "
        f"The recipe uses the one that was measured, {measured:.3f}."
        for name, planned, measured in parsed.not_planned
    ]
    notes += [
        f"{recipe.name}: the {left.what} ({left.text}) is left out, because a recipe has no place for it."
        for left in parsed.left_out
    ]
    db.flush()
    return unread, notes
