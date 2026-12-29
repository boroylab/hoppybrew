"""An order stays readable when what it names is deleted (#344).

A line added from a shop's product has no name of its own: it reads the
product's, and the shop's name comes from the shop. Deleting either took the
name out of every old order. So the names go onto the lines first, in the same
transaction as the delete. A stock item's is in ``delete_stock_item``.
"""

from __future__ import annotations

from sqlalchemy import func
from sqlalchemy.orm import Query, Session, joinedload

from Database.Models.stock_ledger import StockTransaction, WantedItem
from Database.Models.Suppliers.supplier import ScrapingSupplier, SupplierProduct
from modules.stock_ledger_service import has_own_name, item_category_for_product


def _lines_of_products(db: Session, supplier_id: int) -> Query:
    products = db.query(SupplierProduct.id).filter(SupplierProduct.supplier_id == supplier_id)
    return db.query(WantedItem).filter(WantedItem.product_id.in_(products))


def _uses(lines: Query) -> dict:
    """In how many orders the lines are, and how many are still to be bought.

    An order is one shop's lines with one number; a line without a number is
    an order of its own, as on Spending.
    """
    orders, shopping_items = set(), 0
    for line_id, status, supplier_id, reference in lines.with_entities(
        WantedItem.id, WantedItem.status, WantedItem.ordered_from_supplier_id,
        WantedItem.order_reference,
    ):
        if (status or "wanted") == "wanted":
            shopping_items += 1
        else:
            orders.add((supplier_id, reference) if reference else ("line", line_id))
    return {"orders": len(orders), "shopping_items": shopping_items}


def uses_of_product(db: Session, product_id: int) -> dict:
    return _uses(db.query(WantedItem).filter(WantedItem.product_id == product_id))


def uses_of_supplier(db: Session, supplier_id: int) -> dict:
    products = db.query(SupplierProduct.id).filter(SupplierProduct.supplier_id == supplier_id)
    return _uses(db.query(WantedItem).filter(
        (WantedItem.ordered_from_supplier_id == supplier_id) | WantedItem.product_id.in_(products)
    ))


def _keep_product_names(lines: Query) -> None:
    for line in lines.options(joinedload(WantedItem.product)):
        if not has_own_name(line):
            line.custom_name = line.product.name[:255]
        if not line.category:
            line.category = item_category_for_product(line.product.category)
        # Not left to the database: SQLite does not clear it, and gives the
        # number to a later product.
        line.product_id = None


def before_product_delete(db: Session, product: SupplierProduct) -> None:
    """Put the product's name on the lines that read it."""
    _keep_product_names(db.query(WantedItem).filter(WantedItem.product_id == product.id))
    db.flush()


def before_supplier_delete(db: Session, supplier: ScrapingSupplier) -> None:
    """Put the names of the shop and of its products on the lines."""
    _keep_product_names(_lines_of_products(db, supplier.id))
    for line in db.query(WantedItem).filter(WantedItem.ordered_from_supplier_id == supplier.id):
        line.gone_supplier_name = supplier.name
        line.gone_supplier_country = supplier.country_code
        line.ordered_from_supplier_id = None
    # Receive and Purchase write the name; a row from elsewhere may have none.
    db.query(StockTransaction).filter(
        StockTransaction.supplier_id == supplier.id,
        func.coalesce(StockTransaction.supplier_name, "") == "",
    ).update({StockTransaction.supplier_name: supplier.name}, synchronize_session=False)
    db.flush()
