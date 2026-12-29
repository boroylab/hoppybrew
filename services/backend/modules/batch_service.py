"""Batch domain service layer (#305).

The life of a batch: creating it from a recipe, reading it, editing it,
reassigning it, deleting it with what existed only for it, moving it through
the status state machine, and writing its packaging record. Extracted from
``api/endpoints/batches.py``, which now only parses requests, calls in here and
maps the errors below to HTTP (the "thin routers + service layer" pattern; see
``docs/architecture/service-layer.md``).

Functions take an explicit ``Session`` and import nothing from FastAPI. A
refusal is one of the small exception classes below; its ``detail`` is the
text the endpoint has always answered with. Every refusal is raised before
anything is committed, so a refused request writes nothing.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from types import SimpleNamespace
from typing import Any, Callable, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Query, Session, joinedload, selectinload
from sqlalchemy.orm.attributes import flag_modified

import Database.Models as models
from Database.enums import BATCH_STATUS_TRANSITIONS, READY_TO_DRINK_DAYS, BatchStatus
from Database.flavours import readable_flavours, unknown_flavours
from Database.Models.fermentation_readings import SOURCE_MANUAL, utcnow
from Database.timestamps import utc_now
from modules import (
    addition_units, as_brewed, batch_annotations, batch_steps, final_gravity,
    must, packaging_checks, recipe_photos, tasting_service,
)
from modules.batch_abv import following_gravities, following_rows, is_worked_out, worked_out_abv
from modules.brewing_calculations import co2_volumes_from_gravity_drop
from modules.co2_at_packaging import estimated_start
from modules.field_merge import merge_document, merge_fields
from modules.make_it_mine.bought import products_for
from modules.readings_that_count import counted_until, removed_device, usable_gravity
from modules.recipe_estimates import abv_note, estimate_recipe, recipe_efficiency
from modules.recipe_ownership import detach_library_rows


class BatchError(Exception):
    """A request the batch service refuses; ``detail`` is the message."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class UnknownFlavour(BatchError):
    """A tasting names a flavour that ``Database.flavours`` does not have."""

    def __init__(self, keys: List[str]):
        super().__init__("Unknown flavour: %s" % ", ".join(keys))


class BatchNotFound(BatchError):
    def __init__(self):
        super().__init__("Batch not found")


class BatchHasNoRecipe(BatchError):
    def __init__(self):
        super().__init__("Batch has no recipe assigned")


class InvalidBatchStatus(BatchError):
    """The requested status is not a ``BatchStatus`` value."""


class InvalidStatusTransition(BatchError):
    """The state machine does not allow the move (or it is a no-op)."""


class PackagingNotAllowed(BatchError):
    """A packaging record was sent for a batch not fermenting or conditioning."""


class PackagingKegsRefused(BatchError):
    """The kegs listed and the rest of the packaging record do not agree."""


class ChangedElsewhere(BatchError):
    """A figure this save changes was changed by somebody else in the meantime."""


class ProfileNotFound(BatchError):
    """A batch was given an equipment, mash, water or fermentation profile that
    was deleted: the choice may have waited for a connection (#352)."""

    def __init__(self):
        super().__init__("This profile is not there any more. Choose another one.")


class RecipeNotFound(BatchError):
    """The recipe a new batch is to be brewed from does not exist."""

    def __init__(self):
        super().__init__("Recipe not found")


class RecipeIsBrewedSnapshot(BatchError):
    """A new batch was asked for from a brewed snapshot (#566).

    A 409 in the same words #551 refuses an edit of one with
    (``recipe_service.ensure_not_brewed``): the snapshot is the record of
    another batch's brew.
    """

    def __init__(self):
        super().__init__(
            "This is the recipe a batch was brewed from, so it is a record "
            "of that brew and cannot start a new batch. Start the batch from "
            "the recipe it came from instead."
        )


class BatchIngredientNotFound(BatchError):
    """The id names none of this batch's rows of that kind (#604)."""

    def __init__(self):
        super().__init__("Ingredient not found on this batch")


class BatchHasNoSize(BatchError):
    """Scaling needs a size to scale from (#604)."""

    def __init__(self):
        super().__init__(
            "This batch has no batch size to scale from. Set its size first, "
            "then scale it."
        )


class SupplierProductNotFound(BatchError):
    """An ingredient pairing names a supplier product that does not exist."""

    def __init__(self, supplier_product_id: int):
        super().__init__(f"Supplier product {supplier_product_id} not found")


# --------------------------------------------------------------------------
# Creating
# --------------------------------------------------------------------------


def copy_recipe_ingredients(db: Session, recipe, snapshot_id: int) -> int:
    """Copy ``recipe``'s hop, fermentable, yeast and misc rows onto the
    snapshot ``snapshot_id``; return how many. No flush, no commit.

    Until #577 ``create_batch`` copied the recipe row and none of these, so a
    batch's snapshot -- the read-only "recipe as brewed" page (#565) -- listed
    no ingredients, and the availability check on its id listed nothing. A
    Brewfather-imported batch's snapshot has always had them (the importer
    builds a snapshot exactly as it builds a recipe), so this makes the two
    kinds of batch alike.

    Every column is copied but the row's id and its recipe, the rule
    ``recipe_service.clone_recipe`` uses: ``stock_item_id`` is kept, because
    the link to a stock item is part of how the brewer set the recipe up.
    The batch's own ``Inventory*`` rows are still written beside these by
    ``create_batch``; they are what the planning card edits and what
    ``consume_ingredients`` consumes.
    """
    # Imported here, as ``create_batch`` imports ``inventory_service``.
    from modules.recipe_service import (
        CLONE_SKIPPED_INGREDIENT_COLUMNS,
        RECIPE_INGREDIENTS,
        column_values,
    )

    copied = 0
    for attr, (model_cls, _schema, _label) in RECIPE_INGREDIENTS.items():
        for row in getattr(recipe, attr):
            db.add(
                model_cls(
                    **column_values(row, CLONE_SKIPPED_INGREDIENT_COLUMNS),
                    recipe_id=snapshot_id,
                )
            )
            copied += 1
    return copied


#: The four kinds of a batch's ingredient rows, as ``copy_ingredients_to_batch``
#: takes them: the recipe relationship each is copied from.
BATCH_INGREDIENT_KINDS = ("hops", "fermentables", "miscs", "yeasts")


def copy_ingredients_to_batch(
    db: Session,
    recipe,
    batch_id: int,
    parse_numeric: Optional[Callable[[object], float]] = None,
    kinds=BATCH_INGREDIENT_KINDS,
) -> int:
    """Copy ``recipe``'s ingredient rows into the batch's ``Inventory*`` rows.

    These are the batch's own ingredients: what the planning card shows and
    edits, what the brew-day workflow reads and what ``consume_ingredients``
    consumes. ``kinds`` picks which of ``BATCH_INGREDIENT_KINDS`` to copy.
    Returns how many rows were added. No flush, no commit.

    One copy for every writer, so a batch's rows have the same columns
    whichever way it was made: ``create_batch`` copies the recipe it brews,
    and the Brewfather import (#598) copies the batch's snapshot recipe.
    ``parse_numeric`` reads the recipe's stock level; it defaults to
    ``inventory_service.parse_numeric_value``, as in ``create_batch``.
    """
    if parse_numeric is None:
        # Imported here: ``inventory_service`` imports this module.
        from modules import inventory_service

        parse_numeric = inventory_service.parse_numeric_value

    added = 0
    for hop in recipe.hops if "hops" in kinds else ():
        db_inventory_hop = models.InventoryHop(
            name=hop.name,
            origin=hop.origin,
            alpha=hop.alpha,
            type=hop.type,
            form=hop.form,
            beta=hop.beta,
            hsi=hop.hsi,
            amount=hop.amount,
            use=hop.use,
            time=hop.time,
            notes=hop.notes,
            display_amount=(hop.display_amount if hop.display_amount else ""),
            # No `if hop.inventory else 0.0` guard: `parse_numeric_value`
            # returns 0.0 for None, 0 and unreadable text itself, and two
            # copies of "falsy means no stock" is how they drift apart.
            inventory=parse_numeric(hop.inventory),
            display_time=hop.display_time if hop.display_time else "",
            batch_id=batch_id,
        )
        db.add(db_inventory_hop)
        added += 1
    for fermentable in recipe.fermentables if "fermentables" in kinds else ():
        db_inventory_fermentable = models.InventoryFermentable(
            name=fermentable.name,
            type=fermentable.type,
            yield_=fermentable.yield_,
            color=fermentable.color,
            color_source=fermentable.color_source,
            origin=fermentable.origin,
            supplier=fermentable.supplier,
            notes=fermentable.notes,
            potential=fermentable.potential,
            amount=fermentable.amount,
            cost_per_unit=fermentable.cost_per_unit,
            manufacturing_date=fermentable.manufacturing_date,
            expiry_date=fermentable.expiry_date,
            lot_number=fermentable.lot_number,
            exclude_from_total=fermentable.exclude_from_total,
            not_fermentable=fermentable.not_fermentable,
            amount_is_weight=fermentable.amount_is_weight,
            pasteurised=fermentable.pasteurised,
            has_preservatives=fermentable.has_preservatives,
            description=fermentable.description,
            substitutes=fermentable.substitutes,
            used_in=fermentable.used_in,
            # Fruit in the fermenter stays out of the mash efficiency (#602).
            # NULL where the recipe row does not say, which a row entered in
            # the app never does.
            add_after_boil=fermentable.add_after_boil,
            # The recipe's stock level, as for hops and miscs (#561). Only a
            # recorded one, though: with none, ``inventory`` stays NULL and
            # ``get_inventory_stock`` falls back to ``amount`` as it always
            # has for a fermentable, instead of a 0.0 that would make the
            # legacy stock check in ``consume_ingredients`` refuse it.
            inventory=(
                None
                if fermentable.inventory is None
                else parse_numeric(fermentable.inventory)
            ),
            batch_id=batch_id,
        )
        db.add(db_inventory_fermentable)
        added += 1
    for misc in recipe.miscs if "miscs" in kinds else ():
        db_inventory_misc = models.InventoryMisc(
            name=misc.name,
            type=misc.type,
            use=misc.use,
            amount_is_weight=misc.amount_is_weight,
            use_for=misc.use_for,
            notes=misc.notes,
            amount=misc.amount,
            time=misc.time,
            display_amount=addition_units.text_on_batch(misc),
            inventory=parse_numeric(misc.inventory),
            display_time=misc.display_time if misc.display_time else "",
            batch_size=misc.batch_size,
            batch_id=batch_id,
        )
        db.add(db_inventory_misc)
        added += 1
    for yeast in recipe.yeasts if "yeasts" in kinds else ():
        db_inventory_yeast = models.InventoryYeast(
            name=yeast.name,
            type=yeast.type,
            form=yeast.form,
            laboratory=yeast.laboratory,
            product_id=yeast.product_id,
            min_temperature=yeast.min_temperature,
            max_temperature=yeast.max_temperature,
            flocculation=yeast.flocculation,
            attenuation=yeast.attenuation,
            notes=yeast.notes,
            best_for=yeast.best_for,
            max_reuse=yeast.max_reuse,
            amount=yeast.amount,
            amount_is_weight=yeast.amount_is_weight,
            batch_id=batch_id,
        )
        db.add(db_inventory_yeast)
        added += 1
    return added


#: What a batch is set up with, besides its recipe. "Brew again" hands it on.
PROFILE_FIELDS = (
    "equipment_id",
    "mash_profile_id",
    "water_profile_id",
    "source_water_profile_id",
    "target_water_profile_id",
    "fermentation_profile_id",
    "yeast_calc_settings",
)

#: The yeast calculator's settings that hold for the next brew too. Its litres and
#: its OG are that batch's, its viability that pack's (#332).
YEAST_SETTINGS_KEPT = ("pitchRate", "cellsPerPackB")


def profiles_of(batch: "models.Batches") -> dict:
    """What a next brew of ``batch`` starts with."""
    profiles = {field: getattr(batch, field) for field in PROFILE_FIELDS}
    saved = profiles["yeast_calc_settings"] or {}
    profiles["yeast_calc_settings"] = {
        key: saved[key] for key in YEAST_SETTINGS_KEPT if saved.get(key) is not None
    } or None
    return profiles


def with_profiles_of(batch, earlier: Optional["models.Batches"]):
    """The request with what it does not mention taken from ``earlier``.

    For a recipe made from a batch (``modules/brew_again.py``): its next brew
    starts with the same profiles. A field that was sent stays as sent, also
    an empty one.
    """
    if earlier is None:
        return batch
    return batch.model_copy(update={
        field: value
        for field, value in profiles_of(earlier).items()
        if field not in batch.model_fields_set
    })


def create_batch(
    db: Session,
    batch,
    owner_id: Optional[int],
    *,
    parse_numeric: Optional[Callable[[object], float]] = None,
) -> "models.Batches":
    """Create a batch from a recipe: one transaction, or nothing (#411).

    A batch is four things written together -- an ``is_batch`` copy of the
    recipe, the batch row pointing at it, a "Batch created" workflow-history
    row, and the four inventory tables of copied ingredients. This used to
    ``db.commit()`` after each of the first three, **before** the loop that
    copies the ingredients, so a failure in that loop hit an ``except`` whose
    ``db.rollback()`` could only undo the current transaction: the three
    already-committed rows were durable.

    That is not hypothetical. #409 was a ``TypeError`` in the ingredient loop,
    and it left exactly that behind -- a batch, a recipe copy and a history row
    with no ingredients, a 500 at the client, and a half-made batch in the
    list. #409 fixed the cause of that particular raise; this fixes the shape,
    so the next one leaves nothing.

    The three commits are now ``db.flush()``. Flush is what assigned the
    generated ids in the first place -- which is all the ``db.refresh()`` calls
    after them were for -- so ``batch_recipe.id`` and ``db_batch.id`` are still
    there for the rows that reference them, while the whole thing stays one
    transaction until the single ``db.commit()`` at the end.

    **Owner (#444): the signed-in user, on both rows.** This endpoint writes
    two of the things #444 gives an owner -- the batch, and the ``is_batch``
    copy of the recipe it brews from -- and the copy is why the recipes table holds
    recipes and their snapshots. The snapshot takes the *creator's*
    id rather than the source recipe's owner: brewing somebody else's recipe
    makes your batch, not theirs, and leaving the copy unowned would show an
    "Unassigned" recipe behind a batch that has an owner.

    In the service (#305): ``batch`` is a ``schemas.BatchCreate`` and
    ``owner_id`` is the signed-in user's id (``auth.owner_id_of``). Nothing is
    committed here: the single commit, and the rollback when anything above
    it fails, are the router's, so the transaction is still one. Raises
    ``RecipeNotFound`` before anything is added. ``parse_numeric`` reads an
    ingredient's stock level; it defaults to
    ``inventory_service.parse_numeric_value``, and the router passes the name
    it holds, so a test can make it fail part-way through the loops.

    The copy takes the recipe's ingredient rows too (#577,
    ``copy_recipe_ingredients``), so the snapshot is the recipe as brewed.

    Raises ``RecipeIsBrewedSnapshot`` for an ``is_batch`` recipe (#566): a
    batch brewed from another batch's snapshot is a copy of a copy, and its
    snapshot row kept ``delete_orphaned_batch_recipe`` from ever removing the
    first one.
    """
    if parse_numeric is None:
        # Imported here: ``inventory_service`` imports this module.
        from modules import inventory_service

        parse_numeric = inventory_service.parse_numeric_value

    # Fetch the recipe to copy

    recipe = (
        db.query(models.Recipes)
        .options(
            joinedload(models.Recipes.hops),
            joinedload(models.Recipes.fermentables),
            joinedload(models.Recipes.yeasts),
            joinedload(models.Recipes.miscs),
        )
        .filter(models.Recipes.id == batch.recipe_id)
        .first()
    )
    if not recipe:
        raise RecipeNotFound()
    if recipe.is_batch:
        raise RecipeIsBrewedSnapshot()
    batch = with_profiles_of(batch, recipe.made_from_batch)
    # Create a copy of the recipe with the is_batch flag set to true

    batch_recipe = models.Recipes(
        name=recipe.name,
        is_batch=True,
        origin_recipe_id=recipe.id,
        version=recipe.version,
        # The copy makes what the recipe makes (docs/beverage-types.md).
        beverage_type=recipe.beverage_type,
        type=recipe.type,
        brewer=recipe.brewer,
        asst_brewer=recipe.asst_brewer,
        batch_size=recipe.batch_size,
        boil_size=recipe.boil_size,
        boil_time=recipe.boil_time,
        efficiency=recipe.efficiency,
        notes=recipe.notes,
        taste_notes=recipe.taste_notes,
        taste_rating=recipe.taste_rating,
        og=recipe.og,
        fg=recipe.fg,
        fermentation_stages=recipe.fermentation_stages,
        primary_age=recipe.primary_age,
        primary_temp=recipe.primary_temp,
        secondary_age=recipe.secondary_age,
        secondary_temp=recipe.secondary_temp,
        tertiary_age=recipe.tertiary_age,
        tertiary_temp=recipe.tertiary_temp,
        age=recipe.age,
        age_temp=recipe.age_temp,
        carbonation_used=recipe.carbonation_used,
        est_og=recipe.est_og,
        est_fg=recipe.est_fg,
        est_color=recipe.est_color,
        est_color_source=recipe.est_color_source,
        ibu=recipe.ibu,
        ibu_method=recipe.ibu_method,
        est_abv=recipe.est_abv,
        abv=recipe.abv,
        actual_efficiency=recipe.actual_efficiency,
        calories=recipe.calories,
        display_batch_size=recipe.display_batch_size,
        display_boil_size=recipe.display_boil_size,
        display_og=recipe.display_og,
        display_fg=recipe.display_fg,
        display_primary_temp=recipe.display_primary_temp,
        display_secondary_temp=recipe.display_secondary_temp,
        display_tertiary_temp=recipe.display_tertiary_temp,
        display_age_temp=recipe.display_age_temp,
        # These three were missing from the list (#561), not left out on
        # purpose: the list predates ``equipment_id`` (#456), and
        # ``recipe_service``'s clone comment calls the other two "quiet
        # drift". Without them a batch lost its recipe's style (the batch
        # page edits the style on this copy), its picture and its pot.
        style_id=recipe.style_id,
        image_url=recipe.image_url,
        equipment_id=recipe.equipment_id,
        source_water_profile_id=recipe.source_water_profile_id,
        target_water_profile_id=recipe.target_water_profile_id,
        # The credit of a recipe copied from the Shared Recipes page goes
        # where the recipe goes.
        shared_source=recipe.shared_source,
        owner_id=owner_id,
    )
    db.add(batch_recipe)
    # Flush, not commit: this assigns ``batch_recipe.id`` -- the only thing
    # the old commit/refresh pair was needed for -- without making the copy
    # durable before the batch that justifies it exists (#411).
    db.flush()
    copy_recipe_ingredients(db, recipe, batch_recipe.id)
    # Create a new batch

    default_source = (
        db.query(models.WaterProfiles)
        .filter(models.WaterProfiles.profile_type == "source")
        .filter(models.WaterProfiles.is_default == True)  # noqa: E712
        .order_by(models.WaterProfiles.id.asc())
        .first()
    )

    # The batch's size (#628): a size of nothing -- the new-batch form's old
    # default, 0 -- is the recipe's, so the batch can be scaled later.
    recipe_size = recipe.batch_size if recipe.batch_size and recipe.batch_size > 0 else None
    batch_size = batch.batch_size if batch.batch_size else (recipe_size or batch.batch_size)

    # The water the recipe aims for goes with it (#208). ``water_profile_id``
    # is the older name of the same choice, so one that is given wins.
    target_water_id = batch.target_water_profile_id
    if target_water_id is None and batch.water_profile_id is None:
        target_water_id = recipe.target_water_profile_id

    db_batch = models.Batches(
        recipe_id=batch_recipe.id,
        # Taken from the recipe, never from the request, and fixed from here
        # on (docs/beverage-types.md).
        beverage_type=recipe.beverage_type,
        batch_name=batch.batch_name,
        batch_number=batch.batch_number,
        batch_size=batch_size,
        brewer=batch.brewer,
        brew_date=batch.brew_date,
        status=(batch.status.value if batch.status else BatchStatus.PLANNING.value),
        # The optional profile fields of ``BatchCreate``. They were not in
        # this list, so a batch created with a fermentation profile came
        # back without one (#538). An explicit source water profile wins
        # over the default one, an explicit equipment over the recipe's.
        equipment_id=batch.equipment_id if batch.equipment_id is not None else recipe.equipment_id,
        mash_profile_id=batch.mash_profile_id,
        water_profile_id=batch.water_profile_id,
        source_water_profile_id=(
            batch.source_water_profile_id
            if batch.source_water_profile_id is not None
            # The brewer's own water before the one the recipe came with.
            else (default_source.id if default_source else recipe.source_water_profile_id)
        ),
        target_water_profile_id=target_water_id,
        fermentation_profile_id=batch.fermentation_profile_id,
        yeast_calc_settings=batch.yeast_calc_settings,
        # What was bought for this recipe, so its delivery counts as stock.
        ingredient_sourcing=products_for(db, recipe),
        owner_id=owner_id,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    db.add(db_batch)
    # Same again: the flush is what gives ``db_batch.id`` to the history
    # row and to every ingredient below (#411).
    db.flush()

    # Create initial workflow history entry
    initial_workflow = models.BatchWorkflowHistory(
        batch_id=db_batch.id,
        from_status=None,  # No previous status for new batch
        to_status=db_batch.status,
        changed_at=utc_now(),
        notes="Batch created",
    )
    db.add(initial_workflow)

    copy_ingredients_to_batch(db, recipe, db_batch.id, parse_numeric)

    # A batch made at another size than the recipe's holds amounts for its
    # own size (#628), as ``scale_batch`` would leave them. They used to be
    # the recipe's, beside the batch's size. The snapshot stays the recipe as
    # written; brew day takes it from these rows.
    if recipe_size and batch_size and batch_size > 0 and batch_size != recipe_size:
        db.flush()
        db.expire(db_batch, list(BATCH_INGREDIENT_ROWS.values()))
        _scale_rows(db_batch, float(batch_size) / float(recipe_size))
    return db_batch


# --------------------------------------------------------------------------
# Reading
# --------------------------------------------------------------------------


def get_batch(db: Session, batch_id: int) -> "models.Batches":
    """The batch row, or ``BatchNotFound``."""
    batch = db.query(models.Batches).filter(models.Batches.id == batch_id).first()
    if not batch:
        raise BatchNotFound()
    return batch


def get_batch_detail(db: Session, batch_id: int) -> "models.Batches":
    """The batch with what ``GET /batches/{id}`` renders loaded, or ``BatchNotFound``."""
    batch = (
        db.query(models.Batches)
        .options(
            joinedload(models.Batches.recipe).joinedload(models.Recipes.style),
            joinedload(models.Batches.owner),
            joinedload(models.Batches.inventory_fermentables),
            joinedload(models.Batches.inventory_hops),
            joinedload(models.Batches.inventory_miscs),
            joinedload(models.Batches.inventory_yeasts),
        )
        .filter(models.Batches.id == batch_id)
        .first()
    )
    if not batch:
        raise BatchNotFound()
    return batch


def count_batches(db: Session, beverage_type: Optional[str] = None) -> int:
    # Count on a clean query: collection joinedloads would inflate .count().
    query = db.query(func.count(models.Batches.id))
    if beverage_type is not None:
        query = query.filter(models.Batches.beverage_type == beverage_type)
    return query.scalar()


def batch_list_query(db: Session, beverage_type: Optional[str] = None) -> Query:
    """The query behind the batch list, with everything a row renders loaded.

    ``beverage_type`` narrows it to one type (``?beverage_type=`` on the
    list); ``None`` is every batch.
    """
    # selectinload (not joinedload) for the 4 inventory collections: joining
    # them all at once produced a cartesian row explosion (rows = product of
    # the 4 collection sizes per batch). selectinload issues one extra query
    # per collection instead — linear rows. recipe/style + batch_log stay
    # joinedload (they're scalar, so no explosion). See #22.
    query = db.query(models.Batches).options(
        joinedload(models.Batches.recipe).joinedload(models.Recipes.style),
        # Scalar, so joinedload: the batch list renders an owner name per
        # row, and without this that is one query per distinct owner (#444).
        joinedload(models.Batches.owner),
        # The grain bill of each batch's recipe copy, which
        # ``brew_losses`` reads for the measured efficiency (#457). One
        # query for the page, instead of one per batch that has a
        # measured OG and a volume.
        joinedload(models.Batches.recipe).selectinload(models.Recipes.fermentables),
        # And its hops and yeast, which ``planned_figures`` compares.
        joinedload(models.Batches.recipe).selectinload(models.Recipes.hops),
        joinedload(models.Batches.recipe).selectinload(models.Recipes.yeasts),
        # The planned trub loss ``as_brewed`` compares the post-boil volume
        # with; scalar, so joined.
        joinedload(models.Batches.equipment_profile),
        selectinload(models.Batches.inventory_fermentables),
        selectinload(models.Batches.inventory_hops),
        selectinload(models.Batches.inventory_miscs),
        selectinload(models.Batches.inventory_yeasts),
        # The step records a cider's ``finishing`` reads: one query for the
        # page, instead of one per cider on it.
        selectinload(models.Batches.steps),
        # The keg rows every batch answers with (``kegs``): likewise one
        # query for the page, not one per batch.
        selectinload(models.Batches.kegs),
        joinedload(models.Batches.batch_log),
    )
    if beverage_type is not None:
        query = query.filter(models.Batches.beverage_type == beverage_type)
    return query


def workflow_history(
    db: Session, batch_id: int
) -> List["models.BatchWorkflowHistory"]:
    """Every status change of a batch, most recent first."""
    get_batch(db, batch_id)
    return (
        db.query(models.BatchWorkflowHistory)
        .filter(models.BatchWorkflowHistory.batch_id == batch_id)
        .order_by(models.BatchWorkflowHistory.changed_at.desc())
        .all()
    )


def status_transitions(
    db: Session, batch_id: int
) -> Tuple[BatchStatus, List[BatchStatus]]:
    """The batch's current status and the statuses it may move to."""
    db_batch = get_batch(db, batch_id)
    current_status = BatchStatus(db_batch.status)
    return current_status, valid_transitions(current_status)


# --------------------------------------------------------------------------
# The status state machine
# --------------------------------------------------------------------------


def valid_transitions(current_status: BatchStatus) -> List[BatchStatus]:
    """The statuses a batch in ``current_status`` may move to."""
    return BATCH_STATUS_TRANSITIONS.get(current_status, [])


def ensure_transition_allowed(
    current_status: BatchStatus, new_status: BatchStatus
) -> None:
    """Raise ``InvalidStatusTransition`` unless the move is a legal one.

    The one definition of a legal move; ``api.state_machine`` delegates here.
    """
    if current_status == new_status:
        raise InvalidStatusTransition(
            f"Batch is already in {current_status.value} status"
        )

    allowed = valid_transitions(current_status)

    if new_status not in allowed:
        raise InvalidStatusTransition(
            f"Invalid status transition from {current_status.value} to {new_status.value}. "
            f"Valid transitions: {', '.join([s.value for s in allowed])}"
        )


def ensure_packaging_recorded(
    db_batch: "models.Batches", current_status: BatchStatus, new_status: BatchStatus
) -> None:
    """Raise ``InvalidStatusTransition`` for a move to complete when the batch
    has no packaging record (#640).

    ``PUT /batches/{id}/status`` used to accept a move to complete with no
    record at all, so a batch could be "complete" with no packaging date, no
    package type and nothing for the ready date or the ABV to go on. The
    record is written by ``POST /batches/{id}/package`` (``record_packaging``):
    from fermenting it is the move into conditioning, and on a batch already
    in conditioning it records what was done without moving it.

    The packaging date is the record: that endpoint requires it, and the 0065
    backfill wrote it for the batches packaged in Brewfather. Only the move to
    complete is checked. The plain move from fermenting to conditioning is
    allowed without a record (the conditioning page then asks how the beer was
    packaged), and so is every move back. Archiving is never refused here.
    The Brewfather import and ``POST /batches`` write the status they are
    given, as they did.
    """
    if db_batch.packaging_date is not None:
        return
    if new_status is BatchStatus.COMPLETE:
        raise InvalidStatusTransition(
            "This batch has no packaging record, so it cannot be marked "
            "complete. Record how it was packaged (kegs or bottles) with the "
            "Package form first."
        )


def brewer_day(today: Optional[date]) -> date:
    """The calendar day a phase that starts now starts on (#604).

    ``today`` is the brewer's local date, which the browser sends with a
    status change. The server's own day is UTC (the container has no ``TZ``),
    and for the first hour or two after local midnight (east of UTC) that is
    still yesterday -- while the app counts "days in stage" on the reader's
    calendar, so a batch moved into conditioning at 00:30 said "2 days".

    No zone is more than a day from the server's date, so a ``today``
    further off than that is a wrong clock and the server's day is used, as
    it is when none was sent. It is never a reason to refuse the change.
    """
    server_day = date.today()
    if today is None or abs((today - server_day).days) > 1:
        return server_day
    return today


def change_status(
    db: Session,
    db_batch: "models.Batches",
    requested_status: str,
    notes: Optional[str],
    today: Optional[date] = None,
    brew_date: Optional[date] = None,
    from_status: Optional[str] = None,
) -> "models.Batches":
    """
    Update batch status with state machine validation.

    Status changes are validated to ensure valid transitions and logged in workflow history.
    ``today`` is the brewer's local date, for a phase this change dates
    (``brewer_day``). ``brew_date`` is that day too, sent when brewing starts
    on another day than the batch's brew date (#240). ``from_status`` is what
    the page showed: "Move to conditioning" on a page left open is not "go
    back" for a batch that was finished elsewhere meanwhile (#402).
    """
    batch_id = db_batch.id

    # Parse and validate the new status
    try:
        new_status = BatchStatus(requested_status)
    except ValueError:
        valid_statuses = ", ".join([s.value for s in BatchStatus])
        raise InvalidBatchStatus(
            f"Invalid status '{requested_status}'. Valid statuses: {valid_statuses}"
        )

    # Get current status
    if from_status is not None:
        _lock_and_reread(db, db_batch)
        if from_status != db_batch.status:
            raise ChangedElsewhere(
                "This batch was moved to another phase after you opened it. Nothing was "
                "changed, and the page shows it as it is now."
            )
    current_status = BatchStatus(db_batch.status)

    # Validate the transition
    ensure_transition_allowed(current_status, new_status)
    ensure_packaging_recorded(db_batch, current_status, new_status)

    # Brew day takes the snapshot from the batch's ingredients (#586). Decided
    # before this transition's history row is added, because the decision
    # reads the batch's earlier history; written below, in the same commit.
    refresh_snapshot = snapshot_refresh_due(db, db_batch, current_status, new_status)
    # Brewing starts on another day than planned: that day is the brew date
    # (#240). Until then it was a plan. The browser says so, because the
    # stored date can carry a time and only the brewer's calendar tells its
    # day. A batch that has fermented keeps the day it was brewed on.
    if (
        brew_date is not None
        and current_status is BatchStatus.PLANNING
        and new_status is BatchStatus.BREWING
        and not _was_brewed(db, db_batch)
    ):
        db_batch.brew_date = datetime.combine(
            brewer_day(brew_date), time.min, tzinfo=timezone.utc
        )

    # Record the status change in workflow history
    workflow_entry = models.BatchWorkflowHistory(
        batch_id=batch_id,
        from_status=current_status.value,
        to_status=new_status.value,
        changed_at=utc_now(),
        notes=notes,
    )
    db.add(workflow_entry)
    # A note on the fermentation timeline (0076), keyed by the history row so
    # it is written exactly once. ``flush`` for that row's id; the same commit
    # below writes both, or neither if anything after this fails.
    db.flush()
    batch_annotations.add_status_note(db, batch_id, workflow_entry, utcnow())

    # A finished batch lets go of its hydrometers, as a packaged one does: what
    # they send from now on is tap water, or the next beer.
    if new_status in (BatchStatus.COMPLETE, BatchStatus.ARCHIVED):
        unassign_devices(db, batch_id, f"batch {batch_id} {new_status.value}")

    # Update the batch status
    db_batch.status = new_status.value
    db_batch.updated_at = utc_now()

    # Entering conditioning dates the phase (#368 T7c, design note 4.3).
    #
    # Here rather than in the client, and after the transition has been
    # validated rather than before, for two reasons: a refused transition must
    # leave nothing written, and no client path can forget to send the date if
    # no client sends it at all. The fermentation card's "Start Conditioning"
    # button is one caller today; the phase navigation and any future one get
    # the same behaviour for free.
    #
    # Only when it is empty. A batch moved back to conditioning to re-record a
    # packaging run keeps the date it actually started conditioning on -- the
    # column answers "when did this beer go into conditioning", not "when was
    # this status last set", which is what `batch_workflow_history` is for.
    #
    # The day is the brewer's when the browser sent one (#604): the client
    # still cannot forget the date, only say which side of midnight it is on.
    if (
        new_status is BatchStatus.CONDITIONING
        and db_batch.conditioning_start_date is None
    ):
        db_batch.conditioning_start_date = brewer_day(today)

    # Entering fermenting anchors the fermentation plan (0074), by the same
    # rules and for the same reasons: here, after validation, and only when
    # empty. "When was the yeast pitched" is a fact about the beer; moving the
    # batch back and forth between phases must not rewrite it. The brewer
    # corrects it through ``PUT /batches/{id}`` when the button and the pitch
    # were not the same moment -- they can be hours apart.
    #
    # A batch that recorded its pitch as a process step (a cider: 0100) has
    # said when the yeast went in, and that is the time used, unless it is
    # still to come. No such step, as on every beer: now, as before.
    if (
        new_status is BatchStatus.FERMENTING
        and db_batch.fermentation_started_at is None
    ):
        now = utcnow()
        db_batch.fermentation_started_at = (
            batch_steps.pitch_time(db, db_batch, now) or now
        )
        # The pitch time is set: the timeline's pitch and plan notes (#672).
        batch_annotations.sync_plan_notes(db, db_batch)

    if refresh_snapshot:
        refresh_brewed_snapshot(db, db_batch)

    db.commit()
    db.refresh(db_batch)

    return db_batch


# --------------------------------------------------------------------------
# Brew day: the snapshot becomes the recipe as brewed (#586)
# --------------------------------------------------------------------------
#
# ``create_batch`` writes the batch's ``is_batch`` snapshot and its
# ``Inventory*`` rows from the same recipe. The planning phase changes the
# ``Inventory*`` rows (the planning card adds a misc, the inventory routes
# change or remove a row), never the snapshot, so until #586 the read-only
# "recipe as brewed" page showed the recipe as it was when the batch was
# created. The decision on #597 (option B): on planning -> brewing the
# snapshot's ingredient rows are taken again from the batch's rows, and from
# then on it is frozen.
#
# This is the one writer of a snapshot's ingredient rows after
# ``create_batch``. It is internal -- ``change_status`` is its only caller --
# and the public write routes still refuse a snapshot
# (``recipe_service.ensure_not_brewed``) in every phase.

#: Per ingredient kind: the snapshot's collection, the batch's collection, the
#: columns ``create_batch`` copies from a recipe row onto the batch's row, and
#: the columns that tell two additions of the same ingredient apart.
#:
#: The column lists are ``create_batch``'s, not every column the two tables
#: share: a shared column ``create_batch`` does not copy (a yeast's
#: ``times_cultured``, say) is empty on the batch row, which says nothing about
#: what was brewed. ``inventory`` is left out too: on a batch row it is the
#: stock level consumption deducts from, not the recipe's.
SNAPSHOT_KINDS = {
    "hops": (
        "inventory_hops",
        (
            "name", "origin", "alpha", "type", "form", "beta", "hsi", "amount",
            "use", "time", "notes", "display_amount", "display_time",
        ),
        ("use", "time"),
    ),
    "fermentables": (
        "inventory_fermentables",
        (
            "name", "type", "yield_", "color", "color_source", "origin",
            "supplier", "notes",
            "potential", "amount", "cost_per_unit", "manufacturing_date",
            "expiry_date", "lot_number", "exclude_from_total", "not_fermentable",
            "description", "substitutes", "used_in", "add_after_boil",
            "amount_is_weight", "pasteurised", "has_preservatives",
        ),
        (),
    ),
    "miscs": (
        "inventory_miscs",
        (
            "name", "type", "use", "amount_is_weight", "use_for", "notes",
            "amount", "time", "display_amount", "display_time", "batch_size",
        ),
        ("use", "time"),
    ),
    "yeasts": (
        "inventory_yeasts",
        (
            "name", "type", "form", "laboratory", "product_id",
            "min_temperature", "max_temperature", "flocculation", "attenuation",
            "notes", "best_for", "max_reuse", "amount", "amount_is_weight",
        ),
        (),
    ),
}

#: A display string and the number it spells out. ``create_batch`` writes ""
#: for a missing one, and the recipe page shows the string in preference to
#: the number, so a "20 g" left beside an amount of 30 would show 20 g.
_DISPLAY_OF = {"display_amount": "amount", "display_time": "time"}

#: Statuses a batch reaches only after it has been brewed.
_BREWED_STATUSES = frozenset(
    s.value for s in (
        BatchStatus.FERMENTING,
        BatchStatus.CONDITIONING,
        BatchStatus.PACKAGING,
        BatchStatus.COMPLETE,
    )
)


def snapshot_refresh_due(
    db: Session,
    batch: "models.Batches",
    current_status: BatchStatus,
    new_status: BatchStatus,
) -> bool:
    """Whether this status change takes the snapshot from the batch (#586).

    Only planning -> brewing, which is the only way out of planning that is a
    brew (the other is archived). A batch created straight into a later
    status never had a planning phase: its ``Inventory*`` rows and its
    snapshot are the same copy of the recipe.

    Not for:

    - a Brewfather-imported batch (``brewfather_data`` set): its snapshot is
      Brewfather's own as-brewed recipe;
    - a snapshot another batch also points at (nothing makes one, but a
      restored dump could): it would rewrite the other batch's record;
    - a batch that was brewed already: it has been fermenting or later. Moved
      back to planning and forward again, it keeps the record of the brew
      that happened.

    A batch that only got as far as brew day is taken again on every start
    (#237). Ingredient use recorded for it used to count as brewed as well,
    but Start Brew Day takes the ingredients out of stock before anything is
    in the kettle: a batch put back to planning, changed and started again
    kept the amounts of the first start.

    So there is one rule for what the record says. Until the batch has
    fermented, every start of the brew day takes the batch's rows; from brew
    day on, a correction of those rows follows at once
    (``follow_on_brewed_snapshot``).
    """
    if current_status is not BatchStatus.PLANNING:
        return False
    if new_status is not BatchStatus.BREWING:
        return False
    return _snapshot_is_the_batch_s_own(batch) and not _was_brewed(db, batch)


def _was_brewed(db: Session, batch: "models.Batches") -> bool:
    """Whether the batch has been fermenting or later: a brew that happened."""
    reached = {
        to_status
        for (to_status,) in db.query(models.BatchWorkflowHistory.to_status).filter(
            models.BatchWorkflowHistory.batch_id == batch.id
        )
    }
    return (
        bool(reached & _BREWED_STATUSES)
        or batch.fermentation_started_at is not None
        or batch.packaging_date is not None
    )


def _snapshot_is_the_batch_s_own(batch: "models.Batches") -> bool:
    """Whether the batch's snapshot may be taken from the batch's rows.

    An ``is_batch`` copy that only this batch points at, and not a
    Brewfather import's (that one is Brewfather's own as-brewed record).
    """
    snapshot = batch.recipe
    if snapshot is None or not snapshot.is_batch:
        return False
    if batch.brewfather_data is not None:
        return False
    return not any(other.id != batch.id for other in snapshot.batches)


def follow_on_brewed_snapshot(db: Session, batch: "models.Batches") -> bool:
    """After brew day, take the snapshot from the batch's rows again; no commit.

    #628 item 6: the planning card stays open after brew day for
    corrections, and an amount changed or a batch scaled there was saved on
    the batch's rows only, so the brewed-recipe copy kept the brew-day
    amounts. Such a correction is allowed, and the copy follows it in the
    same transaction. So does a row put on the batch, changed as a whole or
    taken off it (``follow_ingredient_rows``, #237).

    A batch in planning is left alone: brew day takes the snapshot
    (``snapshot_refresh_due``), and until then it is the recipe as written.
    So is a snapshot that is not the batch's own
    (``_snapshot_is_the_batch_s_own``). Returns whether the snapshot changed.
    """
    if batch.status == BatchStatus.PLANNING.value:
        return False
    if not _snapshot_is_the_batch_s_own(batch):
        return False
    db.flush()
    return refresh_brewed_snapshot(db, batch)


def follow_ingredient_rows(db: Session, *batch_ids: Optional[int]) -> None:
    """One of these batches' ``Inventory*`` rows was added, changed or removed.

    For the routes that write such a row themselves (``/inventory/miscs`` and
    its three siblings), before their commit. ``None`` is a row of no batch.
    """
    on = {found for found in batch_ids if found is not None}
    if on:
        db.flush()
    for batch_id in on:
        batch = db.get(models.Batches, batch_id)
        if batch is None:
            continue
        # Loaded before the row was written, the collections would miss it.
        db.expire(batch, list(BATCH_INGREDIENT_ROWS.values()))
        follow_on_brewed_snapshot(db, batch)


def _name_key(row) -> str:
    return (row.name or "").strip().casefold()


def _recipe_rows(batch: "models.Batches", batch_attr: str) -> list:
    """The batch's rows of one kind that are the recipe it was brewed from.

    Every row, but for a fermentable that went in at back-sweetening
    (``must.BACK_SWEETEN_STAGE``): that is an addition to the finished cider,
    recorded with the amount that went in. It is no part of the starting must,
    so the brewed-recipe snapshot does not take it and scaling the batch does
    not multiply it. Without this, the litre of juice a cider was sweetened
    with would pair by name with the juice of the must, or be added to the
    snapshot as more must.
    """
    rows = list(getattr(batch, batch_attr))
    if batch_attr == "inventory_fermentables":
        return must.starting_rows(rows)
    return rows


#: Columns where no value on the batch row means "not known" rather than
#: "none": the snapshot keeps what it has. A batch fermentable's
#: ``add_after_boil`` is NULL on a row from before the column (#602) and on
#: one added on the planning card, and ``brew_losses.batch_grain_bill`` then
#: reads the flag from the snapshot -- which must still have it afterwards.
_UNKNOWN_WHEN_NULL = frozenset({"add_after_boil"})


def _same(column: str, snapshot_value, batch_value) -> bool:
    """Whether the batch row still holds what ``create_batch`` copied.

    Two differences are not edits: ``create_batch`` writes "" for a missing
    display string, and a NULL in a column of ``_UNKNOWN_WHEN_NULL`` says
    nothing.

    (Until ``0089_column_types`` there was a third: ``inventory_miscs.amount``
    and ``.time`` were integers beside the recipe's floats, so the batch's
    copy was compared rounded. Every column compared here is one type on
    both rows now, and the migration put the decimals back on the batch rows
    whose snapshot still had them.)
    """
    if column in _DISPLAY_OF:
        return (snapshot_value or "") == (batch_value or "")
    if column in _UNKNOWN_WHEN_NULL and batch_value is None:
        return True
    return snapshot_value == batch_value


def pair_rows(snapshot_rows, batch_rows, columns, identity):
    """Match the batch's rows to the snapshot's: ``(pairs, added, removed)``.

    Rows pair only within one ingredient name (any case or spacing). Within a
    name, an unchanged row pairs first, then one with the same identity (a
    hop's use and time, so the dry-hop Citra keeps the dry-hop row's stage
    when the 10-minute Citra is dropped), then the rest in row order, which
    is the order ``create_batch`` wrote them in.
    """
    compared = [c for c in columns if c != "name"]

    def unchanged(snap, row):
        return all(_same(c, getattr(snap, c), getattr(row, c)) for c in compared)

    def same_identity(snap, row):
        return all(_same(c, getattr(snap, c), getattr(row, c)) for c in identity)

    passes = [unchanged] + ([same_identity] if identity else []) + [
        lambda snap, row: True
    ]
    snaps = sorted(snapshot_rows, key=lambda r: r.id or 0)
    rows = sorted(batch_rows, key=lambda r: r.id or 0)
    pairs = []
    for matches in passes:
        for row in list(rows):
            snap = next(
                (
                    s for s in snaps
                    if _name_key(s) == _name_key(row) and matches(s, row)
                ),
                None,
            )
            if snap is not None:
                pairs.append((snap, row))
                snaps.remove(snap)
                rows.remove(row)
    return pairs, rows, snaps


def _update_row(snap, row, columns) -> set:
    """Write the batch row's edits onto its snapshot row; return the columns."""
    changed = set()
    for column in columns:
        if column == "name" or column in _DISPLAY_OF:
            continue
        value = getattr(row, column)
        if not _same(column, getattr(snap, column), value):
            setattr(snap, column, value)
            changed.add(column)
    for display, number in _DISPLAY_OF.items():
        if display not in columns:
            continue
        value = getattr(row, display) or None
        if not _same(display, getattr(snap, display), value):
            setattr(snap, display, value)
            changed.add(display)
        elif number in changed and getattr(snap, display) is not None:
            setattr(snap, display, None)
            changed.add(display)
    return changed


def size_ratio(batch: "models.Batches", snapshot) -> float:
    """The batch's size over its snapshot's, or 1.0 when either has none."""
    batch_size = batch.batch_size
    planned_size = snapshot.batch_size
    if not batch_size or not planned_size or batch_size <= 0 or planned_size <= 0:
        return 1.0
    return float(batch_size) / float(planned_size)


def follows_size(planned_amount, amount, ratio: float, kind: Optional[str] = None) -> bool:
    """Whether ``amount`` is ``planned_amount`` scaled by ``ratio`` (#604).

    To within what the planning card shows of a ``kind`` (``SCALED_KINDS``;
    a gram or millilitre in a thousand without one). A whole gram of hops
    follows too: before #231 ``scale_batch`` saved 56.25 g as 56 g. A missing
    amount on either side follows only a missing one.
    """
    if planned_amount is None or amount is None:
        return planned_amount is None and amount is None
    off = abs(float(amount) - float(planned_amount) * ratio)
    if kind == "hops" and ratio != 1.0 and amount and float(amount).is_integer():
        return off <= 0.5 + 1e-9
    return off <= 10 ** -SCALED_KINDS.get(kind, 3) / 2 + 1e-9


#: The figures of a recipe that are worked out from its ingredients.
FIGURE_COLUMNS = ("est_og", "est_fg", "est_abv", "ibu", "est_color", "est_color_source")


def planned_figures(batch: "models.Batches") -> Optional[SimpleNamespace]:
    """The recipe's figures at the batch's own malt, hops and yeast (#298).

    None when the batch's rows give the figures its snapshot has: nothing was
    changed, or everything was scaled together. Then the stored ones stay, for
    working them out again would only swap an imported IBU or colour for the
    app's own. An amount is judged per litre (``follows_size``): a hop scaled
    with the batch is the same beer, one left as it was in a bigger batch is
    not. ``recipe_service.METRIC_INPUTS`` says which columns count.

    Otherwise the figures follow the rules of a recipe that is edited
    (``recipe_service.refresh_figures``): the estimates, the IBU and the colour
    follow, at the batch's size and pot, and an OG, FG or ABV that was typed or
    imported (``og``, ``fg``, ``abv``) stays. ``worked_out`` has what the
    ingredients alone give for each figure that stays though its malt or yeast
    changed: nobody can say what the brewer or the other program would make of
    it now, so the page names both. Writes nothing.
    """
    from modules.recipe_service import METRIC_INPUTS, refresh_figures

    snapshot = batch.recipe
    ratio = size_ratio(batch, snapshot)
    draft = SimpleNamespace(
        **{column: getattr(snapshot, column) for column in FIGURE_COLUMNS},
        og=snapshot.og, fg=snapshot.fg, abv=snapshot.abv,
        beverage_type=snapshot.beverage_type,
        batch_size=snapshot.batch_size if ratio == 1.0 else batch.batch_size,
        boil_size=snapshot.boil_size, boil_time=snapshot.boil_time,
        efficiency=snapshot.efficiency, equipment=snapshot.equipment,
    )

    def followed(kind, column, snap, row):
        if column == "amount" and ratio != 1.0 and kind in SCALED_KINDS:
            return follows_size(snap.amount, row.amount, ratio, kind)
        return _same(column, getattr(snap, column), getattr(row, column))

    changed = set()
    for kind, inputs in METRIC_INPUTS.items():
        batch_attr, columns, identity = SNAPSHOT_KINDS[kind]
        pairs, added, removed = pair_rows(
            getattr(snapshot, kind), _recipe_rows(batch, batch_attr), columns, identity
        )
        if added or removed or not all(
            followed(kind, column, snap, row) for snap, row in pairs for column in inputs
        ):
            changed.add(kind)
        rows = []
        for snap, row in pairs + [(None, row) for row in added]:
            values = {column: getattr(row, column) for column in columns}
            for column in _UNKNOWN_WHEN_NULL & set(columns):
                if values[column] is None:
                    values[column] = getattr(snap, column, None)
            rows.append(SimpleNamespace(**values))
        setattr(draft, kind, rows)
    if batch.equipment_id is not None and batch.equipment_id != snapshot.equipment_id:
        draft.equipment = batch.equipment_profile
        if recipe_efficiency(draft) != recipe_efficiency(snapshot):
            changed.add("efficiency")
    if not changed:
        return None
    refresh_figures(draft, changed)

    stays = {
        figure
        for kind, figures in (("fermentables", ("og", "fg", "abv")), ("yeasts", ("fg", "abv")))
        for figure in figures
        if kind in changed and getattr(draft, figure) is not None
    }
    alone = estimate_recipe(SimpleNamespace(**{**vars(draft), "og": None, "fg": None}))
    draft.worked_out = {figure: getattr(alone, figure) for figure in stays} or None
    draft.abv_note = abv_note(draft)
    return draft


def refresh_brewed_snapshot(db: Session, batch: "models.Batches") -> bool:
    """Take the batch's snapshot from its ``Inventory*`` rows; no commit.

    Returns whether anything changed. ``change_status`` calls it on brew day
    (``snapshot_refresh_due``); its commit writes this with the transition.

    Per ingredient kind, the batch's rows are matched to the snapshot's by
    name (``pair_rows``):

    - a matched row keeps its id and every recipe-only column -- the stock
      link, stage, duration, version, hop oils, malt analysis, culture date
      -- and takes the columns ``create_batch`` copies where the batch row
      differs. A display string that named a number the batch changed is
      cleared, so the page shows the new number;
    - a batch row with no match is added with the copied columns only (no
      stock link: the availability check matches stock by name);
    - a snapshot row with no match is removed.

    What went into a cider at back-sweetening is not read (``_recipe_rows``):
    the snapshot is the recipe that was brewed, the starting must.

    Batch-level: the batch's pot (``equipment_id``, chosen on the planning
    card) and its size go onto the snapshot. The size because the batch's
    amounts are for the batch's size since #604 (``scale_batch`` saves them
    together); the boil size follows it and the display strings that named
    the old sizes are dropped, as in ``recipe_scaling.apply_scale``. A batch
    with no size (0) leaves the snapshot's alone.

    The figures are those of :func:`planned_figures`, which the planning page
    has shown since the change.
    """
    from modules.recipe_service import RECIPE_INGREDIENTS, touch_recipe

    snapshot = batch.recipe
    ratio = size_ratio(batch, snapshot)
    # Before anything is written: they compare the batch with the snapshot.
    figures = planned_figures(batch)
    any_change = False
    for attr, (batch_attr, columns, identity) in SNAPSHOT_KINDS.items():
        model_cls = RECIPE_INGREDIENTS[attr][0]
        snapshot_rows = getattr(snapshot, attr)
        batch_rows = _recipe_rows(batch, batch_attr)
        pairs, added, removed = pair_rows(
            snapshot_rows, batch_rows, columns, identity
        )

        changed = set()
        for snap, row in pairs:
            changed |= _update_row(snap, row, columns)
        for row in added:
            values = {column: getattr(row, column) for column in columns}
            for display in _DISPLAY_OF:
                if display in values:
                    values[display] = values[display] or None
            snapshot_rows.append(model_cls(**values))
        for snap in removed:
            # ``delete-orphan`` on the collection deletes the row.
            snapshot_rows.remove(snap)

        any_change = any_change or bool(changed or added or removed)

    if batch.equipment_id is not None and batch.equipment_id != snapshot.equipment_id:
        snapshot.equipment_id = batch.equipment_id
        any_change = True

    if ratio != 1.0:
        snapshot.batch_size = batch.batch_size
        if snapshot.boil_size is not None:
            snapshot.boil_size = snapshot.boil_size * ratio
        snapshot.display_batch_size = None
        snapshot.display_boil_size = None
        any_change = True

    if figures is not None:
        for column in FIGURE_COLUMNS:
            setattr(snapshot, column, getattr(figures, column))

    if any_change:
        db.flush()
        touch_recipe(db, snapshot.id)
    return any_change


# --------------------------------------------------------------------------
# Editing
# --------------------------------------------------------------------------


def set_owner(db: Session, batch: "models.Batches", owner_id: Optional[int]) -> None:
    """Move a batch, and its recipe snapshot with it, to ``owner_id``; commit.

    **The snapshot follows the batch.** ``create_batch`` writes an ``is_batch``
    copy of the recipe for every batch, and that copy exists only to serve
    this batch -- it is not in the recipe list and nothing else points at it.
    Moving the batch and leaving the copy behind would split one thing across
    two owners and show the old name on the batch's own recipe panel.

    Only the snapshot moves. The recipe the snapshot was taken *from* is a
    real recipe with its own owner, and brewing somebody's recipe has never
    transferred it.

    ``owner_id`` is already resolved to a real account by the caller.
    """
    batch.owner_id = owner_id
    if batch.recipe is not None and batch.recipe.is_batch:
        batch.recipe.owner_id = owner_id
    db.commit()


def is_kegged(db_batch: "models.Batches") -> bool:
    """Whether the beer is (or may be) in kegs: not bottles, not primed.

    A batch with no packaging record counts as kegged, because the
    conditioning page shows it the keg's carbonation guide until it is told
    otherwise.
    """
    return (
        db_batch.package_type != "bottles"
        and db_batch.carbonation_method != "priming"
    )


def sync_keg_temperature(db_batch: "models.Batches", payload: dict) -> None:
    """One temperature for a kegged beer (2.3.0).

    The conditioning temperature (``conditioning_temp_c``) is the keg
    temperature: the conditioning sheet and the carbonation guide both edit
    it. The packaging record's ``carb_temp_c`` is the temperature the keg
    pressure was held at, which for a kegged beer is the same fact -- and the
    achieved CO2 is worked out from it -- so it follows. A write of either one
    alone sets the other; a write of both keeps what was sent.
    """
    if not is_kegged(db_batch):
        return
    sent_conditioning = "conditioning_temp_c" in payload
    sent_carb = "carb_temp_c" in payload
    if sent_conditioning and not sent_carb:
        db_batch.carb_temp_c = db_batch.conditioning_temp_c
    elif sent_carb and not sent_conditioning:
        db_batch.conditioning_temp_c = db_batch.carb_temp_c


def _checked_flavours(sent: Optional[List[str]], stored: Any) -> Optional[List[str]]:
    """The flavour keys to store: known ones, each once; None for an empty list."""
    if not sent:
        return None
    unknown = unknown_flavours(sent, readable_flavours(stored))
    if unknown:
        raise UnknownFlavour(unknown)
    return list(dict.fromkeys(sent))


def _lock_and_reread(db: Session, db_batch: "models.Batches") -> None:
    """The batch as it is now, and nobody else's until this commits.

    Two devices saving at the same moment each read before the other wrote;
    the second waits here and then merges into what the first one left.
    """
    batch_id = db_batch.id
    found = (
        db.query(models.Batches.id)
        .filter(models.Batches.id == batch_id)
        .with_for_update()
        .first()
    )
    if found is None:
        raise BatchNotFound()
    db.refresh(db_batch)


def _lock_with_rows(db: Session, db_batch: "models.Batches") -> None:
    """``_lock_and_reread``, and the ingredient rows read again with it."""
    _lock_and_reread(db, db_batch)
    db.expire_all()


#: What the brew day works with. Chosen while the batch was in another phase, it
#: does not go in: the brewer is mashing with what the batch has (#427).
BREW_DAY_PLAN = frozenset({
    "water_plan", "equipment_id", "mash_profile_id",
    "water_profile_id", "source_water_profile_id", "target_water_profile_id",
})


def _merged_with_stored(db_batch: "models.Batches", payload: dict, base: dict) -> dict:
    """What a save that says what its page had loaded writes (#212).

    A field changed elsewhere in the meantime is left out, so the answer
    shows the stored figure and the page can ask. See ``field_merge``. So is
    ``BREW_DAY_PLAN`` when ``base`` says that it was chosen in another phase.
    """
    payload = dict(payload)
    state = payload.pop("brew_day_state", None)
    stored = {key: getattr(db_batch, key, None) for key in payload}
    if db_batch.recipe is not None:
        stored["style_id"] = db_batch.recipe.style_id
    changes, conflicts = merge_fields(stored, payload, base)
    if base.get("status") not in (None, db_batch.status):
        changes = {key: value for key, value in changes.items() if key not in BREW_DAY_PLAN}
    if {"spilled_volume_l", "spilled_step"} & set(conflicts):
        # A spill is one fact in two columns: the litres and the step.
        changes.pop("spilled_volume_l", None)
        changes.pop("spilled_step", None)
    if state is not None:
        changes["brew_day_state"] = merge_document(
            db_batch.brew_day_state, state, base.get("brew_day_state")
        )
    return changes


def _planning_reason(db_batch) -> str:
    """What the planning page writes as the reason of a shopping-list line
    (``planningReason`` in ``batchIngredientRows/orderedLines.ts``)."""
    number = f" (#{db_batch.batch_number})" if db_batch.batch_number else ""
    return f"Batch planning - {db_batch.batch_name or 'Unnamed batch'}{number}"


def update_batch(
    db: Session,
    db_batch: "models.Batches",
    payload: dict,
    user_id: Optional[int] = None,
) -> "models.Batches":
    """Apply the fields a ``PUT /batches/{id}`` sent (``exclude_unset``); commit.

    ``taste_*`` is the batch's latest tasting: writing it here edits that
    tasting, or adds the first one, by ``user_id``.

    With ``base``, what the page had loaded of the fields it sends, only what
    changed is written, and nothing over a newer figure of somebody else's.
    """
    payload = dict(payload)
    base = payload.pop("base", None)
    if base is not None:
        _lock_and_reread(db, db_batch)
        payload = _merged_with_stored(db_batch, payload, base)
    for column in models.Batches.__table__.columns:
        chosen = payload.get(column.name) if column.name in PROFILE_FIELDS else None
        for key in column.foreign_keys:
            if chosen is not None and not db.query(key.column).filter(key.column == chosen).first():
                raise ProfileNotFound()
    style_id_provided = "style_id" in payload
    style_id = payload.pop("style_id", None)
    planned_packaging_provided = "planned_packaging_date" in payload
    if "taste_flavours" in payload:
        payload["taste_flavours"] = _checked_flavours(
            payload["taste_flavours"], db_batch.taste_flavours
        )
    taste = {
        column: payload.pop(column)
        for column in tasting_service.BATCH_COLUMNS
        if column in payload
    }
    if taste:
        tasting_service.save_latest(db, db_batch, taste, user_id)

    if (
        "fermentation_profile_id" in payload
        and payload["fermentation_profile_id"] != db_batch.fermentation_profile_id
    ):
        # The plan it kept was of the profile before (#359).
        db_batch.fermentation_plan = None

    # The measured OG is corrected here too: the ABV follows it (#225).
    renamed = payload.keys() & {"batch_name", "batch_number"}
    was_for = _planning_reason(db_batch) if renamed else None
    with following_gravities(db_batch):
        for key, value in payload.items():
            setattr(db_batch, key, value)
    if renamed and _planning_reason(db_batch) != was_for:
        # What was ordered for the batch is still for it under its new name (#381).
        db.query(models.WantedItem).filter(models.WantedItem.reason == was_for).update(
            {"reason": _planning_reason(db_batch)}, synchronize_session=False
        )

    # Persist style selection on the batch's associated recipe (batch recipe copy).
    # Allow explicit null to clear the selection.
    if style_id_provided:
        if db_batch.recipe is None:
            raise BatchHasNoRecipe()
        db_batch.recipe.style_id = style_id

    # Keep the `keg_day` milestone on the planned packaging date (#368 T7c).
    #
    # `planned_packaging_date` and the `keg_day` task are the same fact, and the
    # design note's rule for that (4.2 part 3) is that the column is
    # authoritative and the write path upserts the milestone -- in one place, so
    # the two cannot drift. This is that one place for the planned date, as
    # `record_packaging` is for the real one.
    #
    # Skipped once the batch has actually been packaged: `packaging_date` always
    # wins, and `record_packaging` has already pointed `keg_day` at it. Without
    # this guard, editing the planned date on a packaged batch would drag its
    # Kegging Day task back off the date it really happened on.
    if planned_packaging_provided and db_batch.packaging_date is None:
        upsert_milestone(db, db_batch.id, "keg_day", db_batch.planned_packaging_date)

    sync_keg_temperature(db_batch, payload)

    # The pitch time or the profile changed: the timeline's pitch and plan
    # notes follow, here rather than on the next read (#672).
    if {"fermentation_started_at", "fermentation_profile_id"} & set(payload):
        batch_annotations.sync_plan_notes(db, db_batch)

    db.commit()
    db.refresh(db_batch)
    return db_batch


#: Where ``batches.ingredient_sourcing`` keeps the stock items the brewer said
#: an ingredient is, beside its four buckets of shop products (#250).
STOCK_CHOICES = "stock_items"


class StockChoiceNotFound(BatchError):
    def __init__(self, stock_item_id: int):
        super().__init__(f"Stock item {stock_item_id} not found")


class StockChoiceOfAnotherKind(BatchError):
    def __init__(self, item: "models.StockItem", ingredient_type: str):
        super().__init__(f"{item.name} is kept as {item.category}, not as {ingredient_type}.")


def set_ingredient_stock(
    db: Session,
    batch: "models.Batches",
    ingredient_type: str,
    ingredient_name: str,
    stock_item_id: Optional[int],
) -> "models.Batches":
    """Say which stock item an ingredient of this batch is; ``None`` takes it back.

    For stock under another name (#250). Beside a shop's product linked to the
    same ingredient, not instead of it: see ``StockBook.find``.
    """
    if stock_item_id is not None:
        item = db.get(models.StockItem, stock_item_id)
        if item is None:
            raise StockChoiceNotFound(stock_item_id)
        if item.category != ingredient_type:
            raise StockChoiceOfAnotherKind(item, ingredient_type)
    sourcing = {k: dict(v) for k, v in (batch.ingredient_sourcing or {}).items()}
    chosen = {k: dict(v) for k, v in sourcing.get(STOCK_CHOICES, {}).items()}
    bucket = chosen.setdefault(ingredient_type, {})
    bucket.pop(ingredient_name, None)
    if stock_item_id is not None:
        bucket[ingredient_name] = stock_item_id
    sourcing[STOCK_CHOICES] = chosen
    batch.ingredient_sourcing = sourcing
    flag_modified(batch, "ingredient_sourcing")
    batch.updated_at = utc_now()
    db.commit()
    db.refresh(batch)
    return batch


def set_ingredient_sourcing(
    db: Session,
    batch: "models.Batches",
    ingredient_type: str,
    ingredient_name: str,
    supplier_product_id: Optional[int],
) -> "models.Batches":
    """Link (or unlink) a recipe ingredient to a specific supplier product for this batch.

    Raises ``SupplierProductNotFound`` before writing anything when
    ``supplier_product_id`` names no product (#523). Unlinking (``None``)
    needs no product.
    """
    if supplier_product_id is not None:
        exists = (
            db.query(models.SupplierProduct.id)
            .filter(models.SupplierProduct.id == supplier_product_id)
            .first()
        )
        if exists is None:
            raise SupplierProductNotFound(supplier_product_id)
    sourcing = {k: dict(v) for k, v in (batch.ingredient_sourcing or {}).items()}
    bucket = sourcing.setdefault(ingredient_type, {})
    if supplier_product_id is None:
        bucket.pop(ingredient_name, None)
    else:
        bucket[ingredient_name] = supplier_product_id
    sourcing[ingredient_type] = bucket
    batch.ingredient_sourcing = sourcing
    flag_modified(batch, "ingredient_sourcing")
    batch.updated_at = utc_now()
    db.commit()
    db.refresh(batch)
    return batch


# --------------------------------------------------------------------------
# The batch's ingredient amounts (#604)
# --------------------------------------------------------------------------
#
# The batch's ``Inventory*`` rows are its own ingredients: what the planning
# card shows, what brew day reads and consumes, and what the brew-day snapshot
# is taken from (``refresh_brewed_snapshot``). Until #604 the planning card
# changed them on the page only: an amount typed on the malt or hop card was
# gone on reload, and scaling saved ``batch_size`` and no amount, so after a
# reload the recipe's amounts stood beside the new size.
#
# Two writers, each one commit:
#
# - ``set_ingredient_amount``: one amount on one row;
# - ``scale_batch``: every weighed amount and the size together, so a batch
#   cannot be left half scaled.

#: The collection on ``Batches`` behind each kind the routes name.
BATCH_INGREDIENT_ROWS = {
    "fermentables": "inventory_fermentables",
    "hops": "inventory_hops",
    "miscs": "inventory_miscs",
    "yeasts": "inventory_yeasts",
}

#: What ``scale_batch`` scales, and the decimals the planning card shows of a
#: scaled amount: what a brewer can weigh. Malts are kilograms (so 10 g), hops
#: are grams (``inventory_service.RECIPE_AMOUNT_UNIT``). The amount itself is
#: saved unrounded, so that scaling back gives the recipe's own (#231).
#:
#: The yeast is not here. The planning card has never scaled it: the yeast
#: card works the pitch out from the batch size, and reads the row's amount
#: as the size of one pack.
SCALED_KINDS = {"fermentables": 2, "hops": 1, "miscs": 2}


def _round_half_up(value: float, decimals: int) -> float:
    """``value`` to ``decimals`` places, a half going up.

    Python's ``round`` sends a half to the even digit.
    """
    quantum = Decimal(1).scaleb(-decimals)
    return float(Decimal(value).quantize(quantum, rounding=ROUND_HALF_UP))


def _store_amount(row, amount) -> None:
    """Write ``amount`` on a batch ingredient row, if it differs.

    As given: every ``amount`` column is a float since ``0089_column_types``
    (a misc's was an integer, and took the rounded value). A changed amount
    drops the row's ``display_amount``, where it has one: the text named the
    old number. A misc's gets the new number, because its unit is nowhere
    else (#227).
    """
    if amount == row.amount:
        return
    text = None
    if isinstance(row, models.InventoryMisc):
        text = addition_units.text_at(row, amount)
    row.amount = amount
    if hasattr(row, "display_amount"):
        row.display_amount = text


def scaled_amount(row, factor: float):
    """``row.amount`` times ``factor``; a missing amount stays missing.

    Not rounded to what can be weighed: that is for the page. Each rounding
    was the start of the next scaling, so 7 g went to 2 g at a quarter and
    came back as 8 g (#231). Only the float's own tail goes: 3 g at a tenth is
    0.3 g, not 0.30000000000000004.
    """
    if row.amount is None:
        return None
    exact = float(row.amount) * factor
    clean = round(exact, 6)
    return clean if math.isclose(clean, exact, rel_tol=1e-9) else exact


def _refuse_if_replanned(batch: "models.Batches", base: dict) -> None:
    """Refuse an amount or a size typed on an outdated planning page (#307).

    An amount belongs to the batch size it was typed for, and once brew day
    has started the amounts are what is being brewed. A page that shows the
    brew day may still correct them.
    """
    planning = BatchStatus.PLANNING.value
    if base.get("status") == planning and batch.status != planning:
        raise ChangedElsewhere(
            "Brew day has started since you opened this batch."
        )
    size = base.get("batch_size")
    if size is not None and not math.isclose(size, batch.batch_size or 0):
        raise ChangedElsewhere(
            "This batch was scaled to {size} after you opened it.".format(
                size=_litres(batch.batch_size or 0)
            )
        )


def set_ingredient_amount(
    db: Session,
    batch: "models.Batches",
    kind: str,
    ingredient_id: int,
    amount: float,
    base: Optional[dict] = None,
) -> "models.Batches":
    """Save one amount on one of the batch's own ingredient rows; commit.

    ``kind`` is a key of ``BATCH_INGREDIENT_ROWS``. Raises
    ``BatchIngredientNotFound`` when ``ingredient_id`` is not one of this
    batch's rows of that kind -- another batch's row included -- before
    anything is written. Only the amount is written (and the display text
    that named the old one is dropped); of the batch row only ``updated_at``
    moves, by which another device sees that there is something newer. After
    brew day the brewed-recipe copy takes the new amount too
    (``follow_on_brewed_snapshot``, #628).

    With ``base``, the amount, size and status the page had shown, an amount
    is not written over a newer one, nor on a batch that was scaled or brewed
    in the meantime: ``ChangedElsewhere``.
    """
    _lock_with_rows(db, batch)
    if base is not None:
        _refuse_if_replanned(batch, base)
    row = next(
        (
            candidate
            for candidate in getattr(batch, BATCH_INGREDIENT_ROWS[kind])
            if candidate.id == ingredient_id
        ),
        None,
    )
    if row is None:
        raise BatchIngredientNotFound()
    if "amount" in (base or {}):
        _, conflicts = merge_fields(
            {"amount": row.amount}, {"amount": amount}, {"amount": base["amount"]}
        )
        if conflicts:
            raise ChangedElsewhere(
                "This amount was changed on another device after you opened this "
                "batch."
            )
    # A back-sweetening's litres are in the final ABV (#225).
    with following_rows(db, batch):
        _store_amount(row, amount)
    batch.updated_at = utc_now()
    follow_on_brewed_snapshot(db, batch)
    db.commit()
    db.refresh(batch)
    return batch


def _scale_rows(batch: "models.Batches", factor: float) -> None:
    """Multiply the batch's malt, hop and misc amounts by ``factor``; no commit.

    A misc's ``batch_size`` follows. The batch's own size is the caller's. What went
    in at back-sweetening is left as recorded (``_recipe_rows``).
    """
    for kind in SCALED_KINDS:
        for row in _recipe_rows(batch, BATCH_INGREDIENT_ROWS[kind]):
            _store_amount(row, scaled_amount(row, factor))
            if kind == "miscs" and row.batch_size is not None:
                # Litres, to 10 ml: 23 L scaled to 19 is 19, not
                # 19.000000000000004.
                row.batch_size = _round_half_up(row.batch_size * factor, 2)


def scale_batch(
    db: Session,
    batch: "models.Batches",
    target_batch_size: float,
    base: Optional[dict] = None,
) -> "models.Batches":
    """Scale the batch to ``target_batch_size`` litres: amounts and size; commit.

    Every malt, hop and misc amount is multiplied by ``target / current size``
    (unrounded, see ``scaled_amount``), and the size is saved with them in
    the one commit, so there is no half-scaled batch: if anything fails,
    neither the size nor any amount is written. The factor is from the
    batch's current size and its current amounts, so an amount changed on the
    planning card first is scaled like the rest.

    Like ``recipe_scaling.apply_scale``: a missing amount stays missing, the
    ``display_amount`` that named the old amount is dropped (a misc's is
    rewritten), and a misc's ``batch_size`` follows. Times, alpha acids and the yeast are carried.

    Raises ``BatchHasNoSize`` for a batch with no size (0 or none): there is
    no factor from nothing. ``PUT /batches/{id}`` sets a size without
    touching the amounts.

    After brew day the brewed-recipe copy is scaled with it
    (``follow_on_brewed_snapshot``, #628).

    Two devices scaling at once run one after the other. With ``base``, the
    size and status the page had shown, a batch that was scaled or brewed in
    the meantime is not scaled again: ``ChangedElsewhere``. Without it the
    second starts from the size and the amounts the first one left.
    """
    _lock_with_rows(db, batch)
    if base is not None:
        _refuse_if_replanned(batch, base)
    current = batch.batch_size
    if not current or current <= 0:
        raise BatchHasNoSize()
    factor = target_batch_size / float(current)
    if factor != 1:
        _scale_rows(batch, factor)
        # The size can stand in for a cider's volume before sweetening (#225).
        with following_gravities(batch):
            batch.batch_size = target_batch_size
        batch.updated_at = utc_now()
        follow_on_brewed_snapshot(db, batch)
    db.commit()
    db.refresh(batch)
    return batch


# --------------------------------------------------------------------------
# Batches scaled before #627 (#628 item 7)
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class UnscaledBatch:
    """A batch whose size was changed without its amounts."""

    batch_id: int
    batch_name: str
    status: str
    batch_size: float
    snapshot_size: float

    @property
    def repair_hint(self) -> str:
        return (
            f"set the size back to {self.snapshot_size:g} L in Edit Batch "
            f"Details, then scale it to {self.batch_size:g} L on the planning card"
        )


#: The kinds judged: the ones that make the beer and are scaled.
_JUDGED_KINDS = ("fermentables", "hops")


def unscaled_batch_candidates(db: Session) -> List[UnscaledBatch]:
    """Batches whose size differs from their snapshot's, amounts unscaled.

    Before #627 the planning card's "Apply scaling" saved the size alone, so
    such a batch holds the recipe's malt and hop amounts beside a new size.
    Nothing can tell that apart from a brewer who chose those amounts, so
    this only lists candidates; it writes nothing.

    A candidate: an ``is_batch`` snapshot of its own, not a Brewfather
    import (its snapshot is Brewfather's record), both sizes above 0 and
    different, and every malt and hop row with an amount, matched to the
    snapshot by name, holding exactly the snapshot's amount -- not the
    amount scaled to the batch's size (``follows_size``). A batch with no
    row to compare is not listed.
    """
    found: List[UnscaledBatch] = []
    batches = (
        db.query(models.Batches)
        .filter(models.Batches.brewfather_data.is_(None))
        .order_by(models.Batches.id.asc())
    )
    for batch in batches:
        if not _snapshot_is_the_batch_s_own(batch):
            continue
        snapshot = batch.recipe
        ratio = size_ratio(batch, snapshot)
        if ratio == 1.0:
            continue
        compared = 0
        unscaled = True
        for attr in _JUDGED_KINDS:
            planned = {}
            for snap in getattr(snapshot, attr):
                planned.setdefault(_name_key(snap), snap.amount)
            for row in _recipe_rows(batch, BATCH_INGREDIENT_ROWS[attr]):
                key = _name_key(row)
                if key not in planned or not row.amount or not planned[key]:
                    continue
                compared += 1
                same = follows_size(planned[key], row.amount, 1.0, attr)
                scaled = follows_size(planned[key], row.amount, ratio, attr)
                if not same or scaled:
                    unscaled = False
        if compared and unscaled:
            found.append(
                UnscaledBatch(
                    batch_id=batch.id,
                    batch_name=batch.batch_name,
                    status=batch.status,
                    batch_size=float(batch.batch_size),
                    snapshot_size=float(snapshot.batch_size),
                )
            )
    return found


# --------------------------------------------------------------------------
# Deleting
# --------------------------------------------------------------------------


def delete_batch(
    db: Session, batch_id: int, return_stock: bool = False
) -> List[str]:
    """Delete a batch, and the recipe copy that existed only for it (#411).

    ``create_batch`` writes a second ``recipes`` row -- ``is_batch=True``,
    ``origin_recipe_id`` pointing at the original -- and the batch points at
    the copy, not at the recipe the brewer chose. This function deleted the
    batch and left the copy behind forever, referenced by nothing: every
    create/delete round trip left ``recipes`` one orphan row heavier.

    They are invisible rather than harmless. ``GET /recipes`` filters on
    ``is_batch``, so nothing in the UI shows them, while each one carries a
    full set of copied ingredient rows and anything that scans ``recipes``
    still sees them. An install where no batch was ever deleted has none,
    which is why this went unnoticed.

    ``return_stock`` puts what was taken from stock for the batch back, for one
    that was never brewed (#238). Without it the ingredients stay used, and
    their uses stay in the stock ledger with no batch on them.

    Returns the ``file_path`` of every attachment the copy took with it
    (#552), as ``recipe_service.delete_recipe`` does: the caller removes the
    files once this has committed.
    """
    db_batch = get_batch(db, batch_id)
    _lock_and_reread(db, db_batch)
    recipe_id = db_batch.recipe_id
    photo = db_batch.recipe.image_url if db_batch.recipe else None
    if return_stock:
        # Imported here: ``inventory_service`` imports this module.
        from modules import inventory_service

        inventory_service.return_everything(db, batch_id)
    # Delete related inventory items

    db.query(models.InventoryHop).filter(
        models.InventoryHop.batch_id == batch_id
    ).delete()
    db.query(models.InventoryFermentable).filter(
        models.InventoryFermentable.batch_id == batch_id
    ).delete()
    db.query(models.InventoryMisc).filter(
        models.InventoryMisc.batch_id == batch_id
    ).delete()
    db.query(models.InventoryYeast).filter(
        models.InventoryYeast.batch_id == batch_id
    ).delete()

    # Disassociate yeast harvests: source_batch_id has no ON DELETE rule, so a
    # harvest taken from this batch would otherwise block the delete with an FK
    # violation (#315). Harvests are lineage records worth keeping, so NULL the
    # reference rather than deleting them.
    db.query(models.YeastHarvest).filter(
        models.YeastHarvest.source_batch_id == batch_id
    ).update({models.YeastHarvest.source_batch_id: None})

    close_device_assignments(db, batch_id)

    # What is still to come for it is from now on for whoever needs it (#381).
    db.query(models.WantedItem).filter(
        models.WantedItem.reason == _planning_reason(db_batch),
        models.WantedItem.status.notin_(("received", "cancelled")),
    ).update({"reason": None}, synchronize_session=False)

    # Delete the batch

    db.delete(db_batch)
    # Before the copy can be judged unreferenced, this delete has to have
    # reached the database -- otherwise the count below still sees this batch
    # pointing at it.
    db.flush()

    attachment_paths = delete_orphaned_batch_recipe(db, recipe_id)

    db.commit()
    recipe_photos.remove_if_unused(db, [photo])
    return attachment_paths


def delete_orphaned_batch_recipe(db: Session, recipe_id: Optional[int]) -> List[str]:
    """Delete the batch's ``is_batch`` recipe copy if nothing else needs it (#411).

    Called from ``delete_batch`` after the batch row is gone. Four conditions,
    every one of them a way of saying "this row existed only for that batch":

    1. the recipe exists (a batch with a dangling ``recipe_id`` is not this
       function's problem);
    2. it is ``is_batch`` -- **the important one**. A batch's ``recipe_id``
       normally points at the copy, but nothing in the schema stops it pointing
       at an ordinary recipe, and deleting a batch must never take the recipe
       the brewer wrote with it;
    3. no other batch points at it. Nothing creates a shared copy today, but a
       restored dump or a future import could, and a count is cheaper than the
       assumption;
    4. nothing is derived from it (``origin_recipe_id``). A copy is a leaf by
       construction; if something has been derived from one, that something is
       a recipe in its own right and deleting its ancestor would cascade into
       it.

    The ingredient rows go first, the same four deletes ``delete_recipe`` does,
    so the two paths agree on what removing a recipe means. The library rows
    the copy nominally owns are **detached** first -- see
    ``modules.recipe_ownership.detach_library_rows``, and the review finding
    that put it there.

    ``recipe_versions`` and ``recipe_attachments`` do go with the copy. Their
    ``recipe_id`` is ``NOT NULL``, so they cannot be detached, and a version
    history and an uploaded file have no meaning without the recipe they belong
    to. ``delete_recipe`` has always taken them too. Their files are on disk,
    so this returns each deleted attachment's ``file_path`` (#552) -- an empty
    list when the copy is kept -- for the caller to remove after its commit.

    No commit: the caller owns the transaction, so the batch, its copy and the
    detach are one atomic step.
    """
    if recipe_id is None:
        return []

    recipe = (
        db.query(models.Recipes).filter(models.Recipes.id == recipe_id).first()
    )
    if recipe is None or not recipe.is_batch:
        return []

    other_batches = (
        db.query(func.count(models.Batches.id))
        .filter(models.Batches.recipe_id == recipe_id)
        .scalar()
    )
    if other_batches:
        return []

    derived = (
        db.query(func.count(models.Recipes.id))
        .filter(models.Recipes.origin_recipe_id == recipe_id)
        .scalar()
    )
    if derived:
        return []

    detach_library_rows(db, recipe)

    for model_cls in (
        models.RecipeHop,
        models.RecipeFermentable,
        models.RecipeMisc,
        models.RecipeYeast,
    ):
        db.query(model_cls).filter(model_cls.recipe_id == recipe_id).delete()

    attachment_paths = [
        path
        for (path,) in db.query(models.RecipeAttachment.file_path)
        .filter(models.RecipeAttachment.recipe_id == recipe_id)
        .all()
        if path
    ]
    db.delete(recipe)
    return attachment_paths


def close_device_assignments(db: Session, batch_id: int) -> None:
    """End any device assignment that is still open on this batch.

    ``devices.batch_id`` is ON DELETE SET NULL, so deleting a batch already
    unassigns the hardware -- but ``device_assignments`` is the history, and its
    ``batch_id`` is SET NULL too. Left alone, the open row would say "this
    device is *currently* reporting into a batch" forever, and would no longer
    say which batch it was. Closing it here, before the delete, is the only
    moment both facts are still available.

    The batch id goes into the note rather than being lost with the column, and
    it is appended so that an existing note ("device created") survives.
    """
    now = utcnow()
    open_rows = (
        db.query(models.DeviceAssignment)
        .filter(
            models.DeviceAssignment.batch_id == batch_id,
            models.DeviceAssignment.unassigned_at.is_(None),
        )
        .all()
    )
    for row in open_rows:
        row.unassigned_at = now
        closed = f"batch {batch_id} deleted"
        row.note = f"{row.note}; {closed}" if row.note else closed


def _devices_on_batch(db: Session, batch_id: int) -> List["models.Device"]:
    """The devices currently reporting into this batch, by name."""
    return (
        db.query(models.Device)
        .filter(models.Device.batch_id == batch_id)
        .order_by(models.Device.name, models.Device.id)
        .all()
    )


def assigned_device_names(db: Session, batch_id: int) -> List[str]:
    """Names of the devices assigned to this batch right now.

    Read by the packaging endpoint before it packages, so its answer can say
    which devices packaging took off the batch (``unassign_devices``).
    """
    return [device.name for device in _devices_on_batch(db, batch_id)]


def unassign_devices(db: Session, batch_id: int, reason: str) -> List[str]:
    """Take every device off this batch, closing its assignment row.

    A hydrometer such as an iSpindel measures the beer in the fermenter. Once
    the beer is in kegs or bottles the device is out of it -- rinsed, lying on
    a bench, or in the next batch's fermenter before anyone has reassigned it
    -- and the ingest endpoint files whatever it sends under ``devices.batch_id``
    (``api/endpoints/device_ingest.py``). Left assigned, it keeps adding
    readings of tap water or air to the packaged batch.

    Same bookkeeping as an unassignment from the devices page
    (``api/endpoints/devices.py``): ``devices.batch_id`` is cleared and the open
    ``device_assignments`` row gets its ``unassigned_at``. ``reason`` is
    appended to the row's note, so the history says why it ended. A device
    with no open row (assigned before the history table existed) is still
    unassigned. Nothing is committed here; the caller's transaction is.

    Returns the names of the devices that were unassigned.
    """
    devices = _devices_on_batch(db, batch_id)
    if not devices:
        return []
    now = utcnow()
    open_rows = (
        db.query(models.DeviceAssignment)
        .filter(
            models.DeviceAssignment.batch_id == batch_id,
            models.DeviceAssignment.device_id.in_([d.id for d in devices]),
            models.DeviceAssignment.unassigned_at.is_(None),
        )
        .all()
    )
    for row in open_rows:
        row.unassigned_at = now
        row.note = f"{row.note}; {reason}" if row.note else reason
    for device in devices:
        device.batch_id = None
    return [device.name for device in devices]


# --------------------------------------------------------------------------
# Packaging: the one place that writes a packaging record (#399)
# --------------------------------------------------------------------------


# The two milestone tasks the packaging record owns, and the titles they get
# when the endpoint has to create them. The titles match calendar.vue's labels
# for the same milestone types so one batch does not read two ways.
MILESTONE_TITLES = {
    "keg_day": "Package / Keg",
    "ready": "Ready to Drink",
}

# The packaging fields the request can write, in the order they appear on the
# model. ``notes`` is not here: it belongs to the workflow history row, not to
# the batch.
PACKAGING_FIELDS = (
    "packaging_date",
    "package_type",
    "packaged_volume_l",
    "measured_og",
    "measured_fg",
    "measured_abv",
    "carbonation_method",
    "target_co2_volumes",
    "priming_sugar_type",
    "priming_sugar_g",
    "priming_temp_c",
    "priming_pressure_psi",
    "carb_pressure_psi",
    "carb_temp_c",
    "ready_to_drink_date",
)


def suggested_ready_to_drink_date(
    packaging_date: Optional[date], carbonation_method: Optional[str]
) -> Optional[date]:
    """Packaging date plus the method's offset, or ``None``.

    Design note 4.2: forced carbonation is at pressure in about a week,
    priming needs one to three weeks warm. This is only ever a **suggestion** --
    nothing here writes ``ready_to_drink_date``. A date nobody chose, presented
    as fact, is the bug the calendar had for most imported batches.
    """
    if packaging_date is None or carbonation_method is None:
        return None
    days = READY_TO_DRINK_DAYS.get(carbonation_method)
    if days is None:
        return None
    return packaging_date + timedelta(days=days)


def _gravity_readings(db: Session, db_batch, *criteria):
    """The batch's readings that say what its gravity is, newest first.

    A device lying dry, a figure no drink has or a date still to come says
    nothing about this beer (``readings_that_count``).
    """
    readings = db.query(
        models.FermentationReadings.timestamp,
        models.FermentationReadings.gravity,
        models.FermentationReadings.device_id,
        models.FermentationReadings.source,
        models.FermentationReadings.raw,
    ).filter(
        models.FermentationReadings.batch_id == db_batch.id,
        models.FermentationReadings.excluded.is_(False),
        models.FermentationReadings.gravity.isnot(None),
        models.FermentationReadings.timestamp <= counted_until(),
        *criteria,
    ).order_by(models.FermentationReadings.timestamp.desc())
    return (row for row in readings if usable_gravity(row) is not None)


def _stopped_with_sorbate(db_batch) -> bool:
    """Stabilised, and not known to be without sorbate: such a cider may be sweet."""
    finishing = db_batch.finishing or {}
    return bool(finishing.get("stabilised")) and finishing.get("sorbate") is not False


def no_gravity_warning(db: Session, db_batch, request) -> Optional[str]:
    """That nothing says whether the beer has finished, or None."""
    finishing = db_batch.finishing or {}
    stopped = _stopped_with_sorbate(db_batch)
    if stopped and finishing.get("warning"):
        return None  # That one asks for a gravity that holds still too.
    if request.measured_fg is not None or db_batch.measured_fg is not None:
        return None
    if finishing.get("gravity_before") is not None:
        return None
    if next(_gravity_readings(db, db_batch), None) is not None:
        return None
    if stopped:
        return packaging_checks.SORBATE_NEEDS_A_STILL_GRAVITY
    return packaging_checks.NO_GRAVITY_WARNING


def _gravities_until(db: Session, db_batch, at: datetime) -> list:
    """The gravities that say where the beer stood at ``at``.

    No further back than the check looks, and the one before that: it may be
    all there is to compare with. A cider that was stopped or sweetened needs
    the ones from before that too.
    """
    finishing = db_batch.finishing or {}
    all_of_them = finishing.get("stabilised") or finishing.get("back_sweetened")
    rows = []
    for row in _gravity_readings(db, db_batch, models.FermentationReadings.timestamp <= at):
        if (
            rows
            and not all_of_them
            and row.timestamp < rows[0].timestamp - packaging_checks.READINGS_NEEDED
        ):
            rows.append(row)
            break
        rows.append(row)
    return [
        packaging_checks.GravityReading(
            _aware(row.timestamp),
            row.gravity,
            row.device_id,
            removed_device(row),
            typed_in=row.source == SOURCE_MANUAL,
        )
        for row in rows
    ]


def _sweetened_until(db_batch, at: datetime):
    """The cider's back-sweetening, unless it was done after ``at`` (in the keg)."""
    sweetening = must.back_sweetening_for_batch(db_batch)
    if sweetening is not None and sweetening.done_at is not None and sweetening.done_at > at:
        return None
    return sweetening


def fermentation_state(
    db: Session, db_batch, request
) -> Optional[packaging_checks.FermentationState]:
    """Where the beer stands, for the fermentation page, a packaging request or check.

    The one source of that sentence and of every warning about it. None for a
    cider with something in it that can ferment again: that has a warning of
    its own (``finishing.warning``).
    """
    if (db_batch.finishing or {}).get("warning"):
        return None
    at = _packaged_until(db_batch, request.packaging_date)
    stopped = _stopped_with_sorbate(db_batch)
    expected, confirmed = _expected_end(db, db_batch, request.measured_og)
    readings = _gravities_until(db, db_batch, at)
    on_it = {device.id for device in _devices_on_batch(db, db_batch.id)}
    measured_fg = request.measured_fg
    if readings and getattr(request, "fg_is_last_reading", False):
        # The box holds a reading that is in the list already, not a second one.
        measured_fg = None
    return packaging_checks.fermentation_state(
        readings,
        must.DRY_FG if stopped and expected is None else expected,
        at,
        measured_fg,
        stopped=stopped,
        sweetening=_sweetened_until(db_batch, at),
        taken_off={r.device for r in readings} - on_it if on_it else (),
        confirmed=confirmed,
    )


def _expected_end(
    db: Session, db_batch, measured_og: Optional[float] = None
) -> Tuple[Optional[float], bool]:
    """The FG to measure this beer against, and whether it is the brewer's own word."""
    expected = as_brewed.expected_fg(db_batch, measured_og)
    said = final_gravity.said(db, db_batch)
    if said is None or (expected is not None and said <= expected):
        return expected, False
    return said, True


def fermentation_warning(db: Session, db_batch, request) -> Optional[str]:
    """That the gravity does not look finished, for a packaging request or check."""
    state = fermentation_state(db, db_batch, request)
    return None if state is None else state.warning


#: What the packaging checks read of a request, for a batch nobody packages yet.
_NOTHING_TYPED = SimpleNamespace(packaging_date=None, measured_og=None, measured_fg=None)


def fermentation_state_now(db: Session, db_batch) -> dict:
    """:func:`fermentation_state_out` of the batch as it is.

    Of a batch that is packaged: as it was then, with the FG on its record.
    """
    return fermentation_state_out(
        db, db_batch, _NOTHING_TYPED if db_batch.packaging_date is None else db_batch
    )


def fermentation_state_out(db: Session, db_batch, request) -> dict:
    """:func:`fermentation_state` as ``schemas.FermentationState`` takes it."""
    state = fermentation_state(db, db_batch, request)
    right = final_gravity.said(db, db_batch)
    if state is None:
        return {"right_fg": right}
    return {
        "key": state.key,
        "says": state.says,
        "warning": state.warning is not None,
        "advice": state.advice,
        "gravity": state.gravity,
        "expected_fg": state.expected_fg,
        "right_fg": right,
        "can_be_right": (
            final_gravity.can_be_said(db_batch)
            and (
                state.key in (packaging_checks.STOPPED_HIGH, packaging_checks.END_NOT_KNOWN)
                # In the bottles: there is no second reading to wait for.
                or (
                    state.key == packaging_checks.ABOVE_EXPECTED_FG
                    and db_batch.packaging_date is not None
                )
            )
        ),
        "co2_to_come": None if state.co2_to_come is None else round(state.co2_to_come, 2),
        "measure_again_at": state.measure_again_at,
    }


def sugar_left_warning(db: Session, db_batch) -> Optional[str]:
    """That a bottled drink holds sugar of its own and a yeast that can take it.

    One that stood clearly above the expected FG, and was not stopped with
    sorbate (a cider) or called right by its brewer (a beer), is not to be kept
    warm.
    """
    if must.yeast_is_stopped(db_batch):
        return None
    at = _packaged_until(db_batch, db_batch.packaging_date)
    readings = _gravities_until(db, db_batch, at)
    if db_batch.measured_fg is not None:
        readings.append(packaging_checks.GravityReading(at, db_batch.measured_fg))
    gravity = packaging_checks.gravity_without_sweetener(readings, _sweetened_until(db_batch, at))
    expected, _ = _expected_end(db, db_batch)
    if not packaging_checks.is_above_expected(gravity, expected):
        return None
    start = estimated_start(
        db, db_batch, "bottles", at, db_batch.priming_temp_c, db_batch.priming_pressure_psi
    )
    return packaging_checks.sugar_left_in_bottles_warning(
        gravity,
        expected,
        packaging_checks.most_co2_volumes(
            db_batch, start, co2_volumes_from_gravity_drop(gravity - expected)
        ),
    )


def carbonation_warning(db: Session, db_batch, request) -> Optional[str]:
    """Too much CO2 for the bottles, or a slip in the sugar.

    Without the beer's temperature or pressure it counts with what the
    conditioning page will: how warm the fermentation was (#297), and under what
    pressure. Not for a cider whose priming has a warning of its own.
    """
    if request.carbonation_method == "priming" and must.priming_warning(db_batch):
        return None
    state = fermentation_state(db, db_batch, request)
    start = None
    if packaging_checks.lacks_how_it_fermented(request) or (state and state.co2_to_come):
        at = _packaged_until(db_batch, request.packaging_date)
        start = estimated_start(
            db, db_batch, "bottles", at, request.priming_temp_c, request.priming_pressure_psi
        )
    return packaging_checks.carbonation_warning(request, start, state)


def fermentation_pressure_psi(db: Session, db_batch, request) -> Optional[float]:
    """The fermenter's pressure at the warm end of fermentation, or None."""
    at = _packaged_until(db_batch, request.packaging_date)
    start = estimated_start(db, db_batch, "bottles", at, None)
    return None if start.pressure_source == "none" else round(start.pressure_psi, 2)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _packaged_until(db_batch, packaging_date: Optional[date]) -> datetime:
    """The last moment a reading can still be of the beer in the fermenter.

    Now, or the end of the packaging date anywhere on earth; for a batch that
    moved into conditioning about then, the move itself.
    """
    now = utc_now()
    if packaging_date is None:
        return now
    end = datetime.combine(packaging_date, time(12), tzinfo=timezone.utc) + timedelta(days=1)
    moves = [
        _aware(row.changed_at)
        for row in db_batch.workflow_history
        if row.to_status == BatchStatus.CONDITIONING.value
        and abs((_aware(row.changed_at).date() - packaging_date).days) <= 1
    ]
    return min([now, end, *moves])


def packaging_warnings(db: Session, db_batch, request) -> List[str]:
    """What is worth saying about this record, none of it a reason to refuse.

    Soft by design (4.3): the brewer is standing next to a fermenter with wet
    hands. A record with a gap beats a blocked transition.
    """
    warnings = []

    unfinished = fermentation_warning(db, db_batch, request)
    if unfinished:
        warnings.append(unfinished)

    # A back-sweetened cider's ABV is from the gravity before the sweetener
    # went in (``modules/batch_abv.py``), so it does not wait for an FG.
    if db_batch.measured_fg is None and (
        db_batch.measured_abv is None
        or must.back_sweetening_for_batch(db_batch) is None
    ):
        warnings.append(
            "No measured FG recorded, so the final ABV cannot be computed."
        )

    brew_date = db_batch.brew_date
    if brew_date is not None and request.packaging_date < brew_date.date():
        warnings.append(
            "The packaging date ({packaged}) is before the brew date "
            "({brewed}).".format(
                packaged=request.packaging_date.isoformat(),
                brewed=brew_date.date().isoformat(),
            )
        )

    if request.carbonation_method == "priming" and request.priming_sugar_g is None:
        warnings.append(
            "No priming sugar amount recorded, so the carbonation this batch "
            "reached cannot be worked out."
        )
    if request.carbonation_method == "forced" and request.carb_pressure_psi is None:
        warnings.append(
            "No keg pressure recorded, so the carbonation this batch reached "
            "cannot be worked out."
        )

    # A cider sweetened with something the yeast can eat, and not stabilised
    # (or stabilised without sorbate).
    refermentation = must.refermentation_warning(db_batch)
    if refermentation:
        warnings.append(refermentation)
    # Priming a cider: over-carbonation in that case, and none at all for one
    # that was stabilised.
    if request.carbonation_method == "priming":
        priming = must.priming_warning(db_batch)
        if priming:
            warnings.append(priming)
    carbonation = carbonation_warning(db, db_batch, request)
    if carbonation:
        warnings.append(carbonation)

    return warnings


# Two figures for the same volume agree when they are this close, in litres:
# a total typed to one decimal against a sum of fills typed to two.
KEG_TOTAL_TOLERANCE_L = 0.05


def _litres(value: float) -> str:
    return "{:g} L".format(round(value, 2))


def resolve_kegs(db_batch, request) -> Tuple[Optional[List[dict]], Optional[float]]:
    """The keg rows this packaging request leaves, and the total it stores.

    Returns ``(rows, total)``. ``rows`` is the new list of kegs (each a dict
    of ``label``, ``size_l`` and ``volume_l``), or ``None`` to leave the
    batch's rows as they are; ``total`` is what ``packaged_volume_l`` becomes.
    Nothing is written here, so a refusal leaves the batch untouched.

    The rules, by what the beer went into:

    - **bottles**: there are no kegs. A list with kegs in it is refused; the
      rows the batch has are removed (the record was changed to bottles).
    - **keg**: the packaged volume *is* the kegs' sum. A different total sent
      alongside is refused rather than silently replaced.
    - **both**: the kegs are part of it, so the total stays as typed and must
      be at least their sum.

    ``request.kegs`` left out means the rows the batch has stand, and the
    same rules are held against them: an older client that knows nothing of
    kegs cannot leave a total behind that its kegs contradict.
    """
    total = request.packaged_volume_l
    # A request that knows nothing of kegs is one that leaves them out.
    sent = getattr(request, "kegs", None)
    if request.package_type == "bottles":
        if sent:
            raise PackagingKegsRefused(
                "A bottled batch has no kegs: send package_type 'keg' or "
                "'both', or leave the kegs out."
            )
        return [], total

    if sent is None:
        rows = None
        kegs = [
            {"label": k.label, "size_l": k.size_l, "volume_l": k.volume_l}
            for k in db_batch.kegs
        ]
        whose = "the kegs this batch lists"
    else:
        rows = kegs = [
            {
                "label": (k.label or "").strip() or None,
                "size_l": k.size_l,
                "volume_l": k.volume_l,
            }
            for k in sent
        ]
        whose = "the kegs listed"
    if not kegs:
        return rows, total

    in_kegs = round(sum(k["volume_l"] for k in kegs), 3)
    if request.package_type == "keg":
        if total is not None and abs(total - in_kegs) > KEG_TOTAL_TOLERANCE_L:
            raise PackagingKegsRefused(
                "The packaged volume ({total}) is not what {whose} hold "
                "({kegs}). Leave packaged_volume_l out and it is their sum; "
                "send an empty kegs list to record one total instead.".format(
                    total=_litres(total), whose=whose, kegs=_litres(in_kegs)
                )
            )
        return rows, in_kegs
    if total is not None and total < in_kegs - KEG_TOTAL_TOLERANCE_L:
        raise PackagingKegsRefused(
            "The packaged volume ({total}) is less than {whose} hold "
            "({kegs}); with bottles as well it is at least that.".format(
                total=_litres(total), whose=whose, kegs=_litres(in_kegs)
            )
        )
    return rows, total


def upsert_milestone(
    db: Session, batch_id: int, milestone_type: str, scheduled: Optional[date]
) -> None:
    """Point a milestone task at a packaging date, creating it if needed.

    ``batches.packaging_date`` and ``batches.ready_to_drink_date`` are
    authoritative; the ``batch_tasks`` milestones exist so the schedule editor
    and the calendar keep working unchanged. Syncing them here -- in the one
    place that writes those dates -- is what stops the two becoming two
    sources of truth (design note 4.2, part 3).

    A ``None`` date clears an existing task's ``scheduled_date`` rather than
    deleting the row: the brewer may have written notes or ticked it off, and
    throwing that away is not this endpoint's call. No task is created for a
    date that does not exist.
    """
    task = (
        db.query(models.BatchTask)
        .filter(
            models.BatchTask.batch_id == batch_id,
            models.BatchTask.is_milestone.is_(True),
            models.BatchTask.milestone_type == milestone_type,
        )
        .order_by(models.BatchTask.id.asc())
        .first()
    )

    if task is not None:
        task.scheduled_date = scheduled
        return

    if scheduled is None:
        return

    db.add(
        models.BatchTask(
            batch_id=batch_id,
            title=MILESTONE_TITLES[milestone_type],
            is_milestone=True,
            milestone_type=milestone_type,
            scheduled_date=scheduled,
        )
    )


def conditioning_start_was_automatic(db: Session, db_batch: "models.Batches") -> bool:
    """Whether the batch's conditioning start date is only one HoppyBrew filled
    in, so packaging may replace it: the packaging date of the record it is
    about to change (#243), or the day of the plain status move
    (``change_status``).

    Nothing records who wrote ``conditioning_start_date``, so the second goes
    by the one thing that does say when the batch moved: the history rows into
    conditioning. The status move writes the brewer's local day
    (``brewer_day``), which is within a day of the row's UTC timestamp, so a
    date within one day of any such row is taken as the automatic one. An
    empty date counts as automatic too. Any other date was typed in the
    conditioning sheet and is kept.
    """
    start = db_batch.conditioning_start_date
    if start is None or start == db_batch.packaging_date:
        return True
    moves = (
        db.query(models.BatchWorkflowHistory.changed_at)
        .filter(
            models.BatchWorkflowHistory.batch_id == db_batch.id,
            models.BatchWorkflowHistory.to_status == BatchStatus.CONDITIONING.value,
        )
        .all()
    )
    for (changed_at,) in moves:
        if changed_at is not None and abs((start - changed_at.date()).days) <= 1:
            return True
    return False


def _keg_facts(kegs) -> List[dict]:
    """A list of kegs as what the brewer entered, wherever it came from."""
    def read(keg, name):
        return keg.get(name) if isinstance(keg, dict) else getattr(keg, name, None)

    return [
        {
            "label": (read(keg, "label") or "").strip() or None,
            "size_l": read(keg, "size_l"),
            "volume_l": read(keg, "volume_l"),
        }
        for keg in kegs or []
    ]


def _merged_packaging(db_batch: "models.Batches", request):
    """The record this request leaves, given what is stored by now (#235).

    The sheet sends its whole form and, in ``base``, what the page had loaded.
    A figure the brewer left alone is taken from the batch as it is now. One
    that both devices changed refuses the record: a packaging is written whole
    or not at all.
    """
    base = dict(request.base)
    stored = {field: getattr(db_batch, field) for field in PACKAGING_FIELDS}
    if is_worked_out(db_batch):
        # Nobody's figure: it is worked out again from the gravities this
        # record ends up with, wherever they were corrected (#225).
        stored["measured_abv"] = None
    sent = {
        field: getattr(request, field)
        for field in PACKAGING_FIELDS
        if field in request.model_fields_set
    }
    if request.kegs is not None:
        stored["kegs"] = _keg_facts(db_batch.kegs)
        sent["kegs"] = _keg_facts(request.kegs)
        if "kegs" in base:
            base["kegs"] = _keg_facts(base["kegs"])
    changes, conflicts = merge_fields(stored, sent, base)
    if conflicts:
        raise ChangedElsewhere(
            "This batch was changed on another device after you opened it "
            "({fields}). Nothing was saved: look at the newer figures and save "
            "again.".format(
                fields=", ".join(field.replace("_", " ") for field in conflicts)
            )
        )
    merged = {**{field: stored[field] for field in PACKAGING_FIELDS}, **changes}
    merged["kegs"] = request.kegs if "kegs" in changes else None
    if merged["kegs"] and merged["package_type"] == "keg":
        # The stored total belongs to the kegs that are being replaced; the
        # new one is their sum (``resolve_kegs``).
        merged["packaged_volume_l"] = changes.get("packaged_volume_l")
    return request.model_copy(update=merged)


def record_packaging(
    db: Session, db_batch: "models.Batches", request
) -> Tuple["models.Batches", List[str]]:
    """Write the packaging record, and make the move it stands for.

    Kegging or bottling is the step from fermentation into conditioning
    (2.3.0): the beer conditions and carbonates in the keg or the bottle. So
    this accepts two statuses --

    - **fermenting**: the record and the move, in one transaction. The fields
      are written, ``fermenting -> conditioning`` is validated and applied, a
      ``batch_workflow_history`` row and its timeline note are recorded, and
      conditioning starts on the packaging date.
    - **conditioning**: the record only. The batch was moved on with the plain
      status button (or packaged before 2.3.0), and the brewer now says how.
      The status is not changed and no history row is written. The
      conditioning start date becomes the packaging date when it was only the
      date the status move or the record before filled in
      (``conditioning_start_was_automatic``);
      a date the brewer typed is kept.

    The kegs (``request.kegs``, ``0101``) are written with it: see
    ``resolve_kegs`` for how the list and the packaged volume must agree.

    Either way the ``keg_day`` and ``ready`` milestone tasks are pointed at the
    new dates, and every device still assigned to the batch is unassigned
    (``unassign_devices``): the beer has left the fermenter they measure.

    Order matters: the source status is checked **before anything is written**,
    so a request from any other status is a ``PackagingNotAllowed`` that
    leaves no field changed and no history row behind.

    ``request`` is a ``schemas.BatchPackageRequest``. When it says what the
    sheet had loaded (``base``), figures recorded elsewhere since then are kept
    (``_merged_packaging``). Returns the refreshed
    batch and the soft warnings about the record.
    """
    batch_id = db_batch.id
    base = getattr(request, "base", None)
    if base is not None:
        _lock_and_reread(db, db_batch)

    # Validate first, mutate second. The write below assigns all 14 fields
    # from the request, so every field the caller did not send becomes NULL.
    # A complete batch sent here with only the two required fields would lose
    # the OG, ABV and carbonation method the 0065 backfill gave it, so only
    # the two statuses in which a batch is being packaged are accepted.
    # Reopening a finished batch is a status change (``PUT
    # /batches/{id}/status`` back to conditioning), after which its record
    # can be written again here.
    current_status = BatchStatus(db_batch.status)
    if current_status not in (BatchStatus.FERMENTING, BatchStatus.CONDITIONING):
        raise PackagingNotAllowed(
            f"This batch is in another phase now: {current_status.value}. What was "
            "packaged can only be saved while it is fermenting or conditioning. "
            "Nothing was saved. Load the page again."
        )
    moves = current_status is BatchStatus.FERMENTING
    if moves:
        # Still run the state machine, so this endpoint cannot drift away
        # from the one definition of a legal transition.
        ensure_transition_allowed(current_status, BatchStatus.CONDITIONING)
        replace_start = True
    else:
        replace_start = conditioning_start_was_automatic(db, db_batch)

    if base is not None:
        request = _merged_packaging(db_batch, request)

    # Before anything is written: a list of kegs that contradicts the rest
    # of the record is refused whole.
    keg_rows, packaged_total = resolve_kegs(db_batch, request)

    was_the_kegs = (
        db_batch.package_type in ("keg", "both")
        and is_kegged(db_batch)
        and db_batch.conditioning_temp_c is not None
        and db_batch.conditioning_temp_c == db_batch.carb_temp_c
    )
    for field in PACKAGING_FIELDS:
        setattr(db_batch, field, getattr(request, field))
    db_batch.packaged_volume_l = packaged_total
    if keg_rows is not None:
        # Replaced, not merged: the list sent is the list. ``delete-orphan``
        # removes the rows left out.
        db_batch.kegs = [
            models.BatchKeg(position=position, **row)
            for position, row in enumerate(keg_rows, 1)
        ]

    # One temperature for a kegged beer (2.3.0): the conditioning temperature
    # is the keg temperature, which the carbonation guide reads and writes.
    # The packaging record keeps its own ``carb_temp_c`` (the achieved CO2
    # and the record read it); when the request sends one, the conditioning
    # temperature follows it, and when it does not, it is taken from there.
    if is_kegged(db_batch):
        if request.carb_temp_c is not None:
            db_batch.conditioning_temp_c = request.carb_temp_c
        elif db_batch.conditioning_temp_c is not None:
            db_batch.carb_temp_c = db_batch.conditioning_temp_c
    elif was_the_kegs:
        # The record says bottles now: the keg's temperature is not theirs.
        db_batch.conditioning_temp_c = None

    if replace_start:
        db_batch.conditioning_start_date = request.packaging_date

    # ABV from OG and FG, so a batch packaged through the form is always
    # consistent with its own gravities. An explicit measured_abv wins: a
    # refractometer or a lab figure legitimately differs from the formula.
    # A back-sweetened cider's FG is the sweetened one, so its ABV is the
    # final ABV instead: what fermented before the sweetener, thinned by it.
    # OG at or below FG is not a reason to refuse the packaging record -- the
    # gravities are what the brewer measured -- so the ABV is simply left unset and the
    # warning below says why.
    if request.measured_abv is None:
        db_batch.measured_abv = worked_out_abv(db_batch)

    warnings = packaging_warnings(db, db_batch, request)
    if (
        db_batch.measured_abv is None
        and request.measured_og is not None
        and request.measured_fg is not None
    ):
        warnings.append(
            "The measured OG is not above the measured FG, so no ABV could be "
            "computed from them."
        )

    db_batch.updated_at = utc_now()

    if moves:
        db_batch.status = BatchStatus.CONDITIONING.value
        entry = models.BatchWorkflowHistory(
            batch_id=batch_id,
            from_status=current_status.value,
            to_status=BatchStatus.CONDITIONING.value,
            changed_at=utc_now(),
            notes=request.notes,
        )
        db.add(entry)
        # The timeline note ``change_status`` writes for every move, keyed by
        # the history row; ``flush`` for that row's id.
        db.flush()
        batch_annotations.add_status_note(db, batch_id, entry, utcnow())

    upsert_milestone(db, batch_id, "keg_day", db_batch.packaging_date)
    upsert_milestone(db, batch_id, "ready", db_batch.ready_to_drink_date)

    # The beer has left the fermenter, and with it whatever hydrometer was
    # floating in it: see ``unassign_devices``. In this transaction, so a
    # refused packaging record leaves the devices where they were.
    unassign_devices(db, batch_id, f"batch {batch_id} packaged")

    db.commit()
    db.refresh(db_batch)

    return db_batch, warnings
