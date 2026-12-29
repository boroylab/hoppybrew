"""Which product was bought for which ingredient of a recipe.

A shop sells "Pale ale malt 1 kg" where the recipe says "Pale Malt", so the
stock of a delivery is not found by the ingredient's name. The shopping list
knows for which recipe a product was put on it, and the table of equivalents
which ingredient it is.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from Database.Models.stock_ledger import WantedItem
from Database.Models.Suppliers import SupplierProduct
from modules.addition_units import recipe_unit_of
from modules.colour import stored_malt_colour_in
from modules.make_it_mine import equivalents
from modules.make_it_mine.equivalents import FERMENTABLE, HOP, MISC, YEAST


def match_line(kind: str, row) -> Optional[equivalents.Match]:
    """The group of one ingredient of a recipe."""
    if kind == FERMENTABLE:
        return equivalents.classify(
            kind, row.name, maker=row.supplier, ebc=stored_malt_colour_in(row.color, "ebc")
        )
    if kind == YEAST:
        return equivalents.classify(kind, row.name, maker=row.laboratory, code=row.product_id)
    return _in_its_unit(equivalents.classify(kind, row.name), recipe_unit_of(row) if kind == MISC else None)


def _in_its_unit(match: Optional[equivalents.Match], unit: Optional[str]) -> Optional[equivalents.Match]:
    """"Calcium chloride, 9 ml" is the solution: nobody measures a dry salt in millilitres."""
    if match and match.key == "calcium-chloride" and (unit or "").lower() == "ml":
        return equivalents.Match("calcium-chloride-solution", sure=False)
    return match


def line_key(kind: str, row) -> Optional[str]:
    """What an ingredient is, to compare it: its group, or its own name.

    ``stock_key`` is the same for an item on the shelf. Planning suggests stock
    by the two (``inventory_service.StockBook.suggest``) and Make it mine finds
    it by them, so they agree on what may be the same (#250).
    """
    return _key(match_line(kind, row), row.name)


def stock_key(item) -> Optional[str]:
    return _key(_in_its_unit(equivalents.classify(item.category, item.name), item.default_unit), item.name)


def _key(match: Optional[equivalents.Match], name: Optional[str]) -> Optional[str]:
    if match:
        return match.key
    own = equivalents.norm(name)
    return f"~{own}" if own else None


def products_for(db: Session, recipe) -> Optional[Dict[str, dict]]:
    """The products on the shopping list for ``recipe``, by kind and ingredient.

    In the form of ``batches.ingredient_sourcing``, which is where a new batch
    keeps them; None when there are none. An ingredient bought in two pack
    sizes gets the one put on the list last, as only one fits there.

    A product that was deleted since left its name on the list. What was
    received of it is still on the shelf, so that is linked instead.
    """
    # Imported here: ``batch_service`` imports this module.
    from modules.batch_service import STOCK_CHOICES

    rows = (
        db.query(SupplierProduct.id, SupplierProduct.name, SupplierProduct.manufacturer, WantedItem.category)
        .join(WantedItem, WantedItem.product_id == SupplierProduct.id)
        .filter(WantedItem.recipe_id == recipe.id, WantedItem.status != "cancelled")
        .order_by(WantedItem.id)
        .all()
    )
    bought: Dict[Tuple[str, str], int] = {}
    for product_id, name, maker, kind in rows:
        for found in equivalents.classify_product(kind, name, maker=maker):
            bought[(kind, found.key)] = product_id
    received: Dict[Tuple[str, str], int] = {}
    for item_id, name, kind in (
        db.query(WantedItem.stock_item_id, WantedItem.custom_name, WantedItem.category)
        .filter(
            WantedItem.recipe_id == recipe.id, WantedItem.status == "received",
            WantedItem.product_id.is_(None), WantedItem.stock_item_id.isnot(None),
        )
        .order_by(WantedItem.id)
    ):
        for found in equivalents.classify_product(kind, name, maker=None):
            received[(kind, found.key)] = item_id
    sourcing: Dict[str, dict] = {}
    lines: List[Tuple[str, list]] = [
        (FERMENTABLE, recipe.fermentables), (HOP, recipe.hops), (YEAST, recipe.yeasts), (MISC, recipe.miscs),
    ]
    for kind, ingredients in lines:
        for row in ingredients:
            found = match_line(kind, row)
            product = bought.get((kind, found.key)) if found else None
            # What the brewer linked to the shelf stays linked to the shelf.
            if product and row.stock_item_id is None:
                sourcing.setdefault(kind, {})[row.name] = product
            elif found and row.stock_item_id is None and (kind, found.key) in received:
                on_shelf = sourcing.setdefault(STOCK_CHOICES, {}).setdefault(kind, {})
                on_shelf[row.name] = received[(kind, found.key)]
    return sourcing or None
