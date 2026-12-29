"""What a misc's amount is in (#227).

There is no column for it. ``amount_is_weight`` says grams, the display text
("6.5 ml", "2 items") says the rest, and a recipe that is not weighed and has
no text is millilitres, as the recipe page shows it. A batch's row can also
have lost its text: until #227 a scaled or typed amount dropped it. Such a row
has no unit here, and is not given a guessed one.
"""

from __future__ import annotations

import re
from typing import Any, NamedTuple, Optional

_SHOWN = re.compile(r"^\s*(\d+(?:[.,](\d+))?)\s*([^\W\d_].*?)\s*$")
_ITEM = {"item", "items"}


class _Shown(NamedTuple):
    number: float
    #: Half of the last digit printed: "0.3 g" can be 0.333.
    rounding: float
    unit: str


def _shown(text: Optional[str]) -> Optional[_Shown]:
    match = _SHOWN.match(text or "")
    if match is None:
        return None
    return _Shown(
        float(match.group(1).replace(",", ".")),
        10.0 ** -len(match.group(2) or "") / 2,
        match.group(3),
    )


def _names(shown: _Shown, amount: float) -> bool:
    """Whether the text is about the very number in ``amount``."""
    return abs(shown.number - amount) <= max(0.01, 0.01 * amount)


def unit_of(row: Any) -> Optional[str]:
    """The unit of a misc's ``amount``, or ``None`` when nothing says.

    "1 tsp" beside 4.93 is that teaspoon in millilitres: the amount is what
    ``amount_is_weight`` says, not teaspoons.
    """
    shown, amount = _shown(row.display_amount), row.amount
    if shown and amount is not None and _names(shown, amount):
        return shown.unit
    if row.amount_is_weight:
        return "g"
    if shown is None or amount is None:
        return None
    if row.amount_is_weight is False:
        return "ml"
    return shown.unit if abs(shown.number - amount) <= shown.rounding else None


def recipe_unit_of(row: Any) -> Optional[str]:
    """``unit_of`` a recipe's misc, where "not weighed" alone is millilitres."""
    return unit_of(row) or ("ml" if row.amount_is_weight is False else None)


def unit_word(amount: float, unit: str) -> str:
    """``unit`` as it is written behind ``amount``: 1 "item", 2 "items"."""
    if unit.lower() in _ITEM:
        return "item" if round(amount, 3) == 1 else "items"
    return unit


def amount_text(amount: float, unit: str) -> str:
    """ "6.5 ml", "1 item", "2 items"."""
    return f"{round(amount, 3) or amount:.12g} {unit_word(amount, unit)}"


def scaled_text(number: float, unit: str) -> str:
    """The text of a number that was itself read from a text and scaled.

    A teaspoon at a seventh of the litres is written "0.1333 tsp", and back at
    the full size that is 0.9998. Within that rounding, the shorter number is
    the one that was meant.
    """
    short = round(number, 2)
    number = short if abs(number - short) <= 0.0005 * number else float(f"{number:.4g}")
    return f"{number:.12g} {unit_word(number, unit)}"


def text_on_batch(row: Any) -> str:
    """The display text a batch's copy of a recipe's misc gets.

    The recipe's own, or the unit the recipe page reads from the flag: on the
    batch's row the flag alone could also be a unit that was lost.
    """
    if row.display_amount:
        return row.display_amount
    if row.amount is None or row.amount_is_weight is not False:
        return ""
    return amount_text(row.amount, "ml")


def text_at(row: Any, amount: Optional[float]) -> Optional[str]:
    """The display text once ``row.amount`` becomes ``amount``: call it first.

    ``None`` when there was none, or it cannot be brought along.
    """
    shown = _shown(row.display_amount)
    if shown is None or amount is None or row.amount is None:
        return None
    if unit_of(row) == shown.unit:
        return amount_text(amount, shown.unit)
    if not row.amount:
        return None
    return scaled_text(shown.number * amount / row.amount, shown.unit)
