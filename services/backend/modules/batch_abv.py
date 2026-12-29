"""The final ABV of a batch: worked out here, or the brewer's own (#225).

``measured_abv`` holds both. One HoppyBrew worked out follows the gravities when
they are corrected; one that was typed (a lab's, a refractometer's) or came from
another program is kept. No column says which it is, but the number does: the
formula leaves decimals nobody types (1.050 to 1.010 is 5.250000000000004), so
it is stored unrounded. Anything that does not look like the formula's own is
taken to be the brewer's and left alone.
"""

from __future__ import annotations

from contextlib import ExitStack, contextmanager
from typing import Any, Iterator, Optional

from sqlalchemy.orm import Session

from modules import beverage_types, must
from modules.brew_losses import batch_fermentables
from modules.brewing_calculations import calculate_abv
from modules.recipe_estimates import NOTHING_AFTER_THE_BOIL, AfterTheBoil, sugar_after_the_boil

#: More decimals than anybody types.
_TYPED_DECIMALS = 6


def after_the_boil(batch: Any) -> AfterTheBoil:
    """What went into the batch after the boil, in the litres in the fermenter (#453).

    The OG is read before it goes in, so its sugar comes on top of the OG
    wherever an ABV is worked out.
    """
    if not beverage_types.is_wort_based(getattr(batch, "beverage_type", None)):
        return NOTHING_AFTER_THE_BOIL
    litres = (
        getattr(batch, "fermenter_volume_l", None)
        or getattr(batch, "batch_size", None)
        or getattr(getattr(batch, "recipe", None), "batch_size", None)
    )
    return sugar_after_the_boil(batch_fermentables(batch), litres)


def _from_og_and_fg(batch: Any, added: float = 0.0) -> Optional[float]:
    if batch.measured_og is None or batch.measured_fg is None:
        return None
    try:
        return calculate_abv(batch.measured_og + added, batch.measured_fg)
    except ValueError:  # the OG is not above the FG
        return None


def worked_out_abv(batch: Any) -> Optional[float]:
    """The final ABV from the batch's own gravities; None when they lack one.

    A back-sweetened cider's is ``must.final_abv_for_batch``: the sweetener
    raised the gravity after the alcohol was made, so "OG minus FG" would
    understate it. What went in after the boil is counted with the OG.
    """
    sweetened = must.final_abv_for_batch(batch)
    return _from_og_and_fg(batch, after_the_boil(batch).gravity) if sweetened is None else sweetened


def is_worked_out(batch: Any) -> bool:
    """Whether the stored ABV of a packaged batch is one HoppyBrew worked out.

    No ABV counts when there was nothing to work it out from. An imported batch
    keeps what it came with, whatever that number looks like.
    """
    if getattr(batch, "packaging_date", None) is None:
        return False
    abv = batch.measured_abv
    if abv is None:
        return worked_out_abv(batch) is None
    imported = (batch.brewfather_data or {}).get("measured")
    if isinstance(imported, dict) and imported.get("measuredAbv") == abv:
        return False
    return round(abv, _TYPED_DECIMALS) != abv or abv in (
        worked_out_abv(batch), _from_og_and_fg(batch),
    )


@contextmanager
def following_gravities(batch: Any) -> Iterator[None]:
    """Around a change to a batch: a worked-out ABV follows the change.

    A change that has nothing to do with the ABV leaves it as it is.
    """
    follows = is_worked_out(batch)
    before = worked_out_abv(batch) if follows else None
    yield
    if follows:
        after = worked_out_abv(batch)
        if after != before:
            batch.measured_abv = after


@contextmanager
def following_rows(db: Session, *batches: Any) -> Iterator[None]:
    """``following_gravities`` around a change to the batches' step records,
    ingredient rows or readings, which are read again before the ABV is. No commit; a None
    among ``batches`` is skipped.
    """
    with ExitStack() as stack:
        for batch in {id(b): b for b in batches if b is not None}.values():
            stack.enter_context(following_gravities(batch))
            stack.callback(db.expire, batch, ["steps", "inventory_fermentables"])
        stack.callback(db.flush)
        yield


__all__ = ["after_the_boil", "following_gravities", "following_rows", "is_worked_out", "worked_out_abv"]
