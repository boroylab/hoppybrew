"""What a stock item is counted in when it is made from a shop's product (#274)."""

from __future__ import annotations

import re

from modules.wanted_item_cost import normalize_unit

_SIZE_IN_NAME = re.compile(r"\d\s*(kg|gr|g|ml|cl|dl|l)\b", re.I)
_MEASURED_IN = {
    "mg": "g", "g": "g", "gr": "g", "kg": "g", "oz": "g", "lb": "g",
    "ml": "ml", "cl": "ml", "dl": "ml", "l": "ml",
}
# Without a size anywhere: a recipe weighs hops, salts and spices, and the
# rest (caps, bottles, tubing) is counted.
_WITHOUT_A_SIZE = {"hop": "g", "misc": "g"}


def stock_unit_for_product(product, category: str) -> str:
    """"pcs", "ml", "g", "kg" or "pkg" for ``product`` as stock of ``category``.

    From the shop's pack size, else from the size in its name. A piece of
    equipment is a piece whatever size it has: a kettle of 30 l is one kettle.
    """
    if category == "equipment":
        return "pcs"
    if category == "yeast":
        return "pkg"
    pack_unit = normalize_unit(getattr(product, "package_unit", None))
    unit = _MEASURED_IN.get(pack_unit)
    if unit is None and pack_unit == "pcs":
        unit = "pcs"
    if unit is None:
        sizes = _SIZE_IN_NAME.findall(getattr(product, "name", None) or "")
        unit = _MEASURED_IN[sizes[-1].lower()] if sizes else None
    if category == "fermentable":
        return "ml" if unit == "ml" else "kg"
    if category == "hop":
        return "ml" if unit == "ml" else "g"
    return unit or _WITHOUT_A_SIZE.get(category, "pcs")
