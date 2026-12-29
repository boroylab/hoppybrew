"""What the brewer typed into the inventory by hand and is a product of the
catalogue (#416): an item named "Citra" is Citra, though it was never linked
to a shop's listing.

No FastAPI here; the session is passed in.
"""

from __future__ import annotations

from typing import List

from sqlalchemy.orm import Session

from Database.Models.stock_ledger import StockItem
from Database.Models.Suppliers.supplier import CatalogueProduct, SupplierProduct
from modules.catalogue.identity import ingredient
from modules.catalogue.service import neat
from modules.product_taxonomy import category_family
from modules.product_words import read_product, words_of

# Sugar and salts are in either of the two.
_BESIDE_EACH_OTHER = {"fermentable": "misc", "misc": "fermentable"}


def items_named_as(db: Session, listing_id: int) -> List[int]:
    """The ids of the items without a shop's listing whose name says they are
    the product this listing is of."""
    listing = db.get(SupplierProduct, listing_id)
    if listing is None:
        return []
    subcategory = listing.taxonomy_subcategory
    product = db.get(CatalogueProduct, listing.catalogue_product_id) if listing.catalogue_product_id else None
    of_it = db.query(SupplierProduct.name).filter(
        SupplierProduct.catalogue_product_id == product.id).all() if product else [(listing.name,)]
    names = {words_of(neat(name, subcategory)) for (name,) in of_it}
    if product:
        names.add(words_of(product.title))
    family = category_family(listing.category)
    found = []
    for item in db.query(StockItem.id, StockItem.name, StockItem.category).filter(StockItem.product_id.is_(None)):
        its_family = category_family(item.category)
        if its_family != family and _BESIDE_EACH_OTHER.get(family) != its_family:
            continue
        if words_of(neat(item.name, subcategory)) in names:
            found.append(item.id)
        elif product and product.key:
            known = ingredient(item.name, subcategory, None, read_product(item.name, subcategory))
            if known and known.key == product.key:
                found.append(item.id)
    return found
