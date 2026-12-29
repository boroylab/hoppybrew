"""A purchase that was entered wrong: put it right, or take it out (#274).

Only purchases. A use of a batch is changed on the batch
(``inventory_service.change_taken``), and a wrong balance by a stock count or
an adjustment, which say what was found on the shelf.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from Database.Models.stock_ledger import StockItem, StockTransaction, WantedItem
from Database.Models.Suppliers.supplier import ScrapingSupplier
from modules.purchase_currency import use_rate_of_its_day
from modules.stock_ledger_service import (
    StockLedgerError,
    _cost_in_eur,
    _in_item_unit,
    _money,
    _per_item_unit,
    _storable_cost,
    back_on_the_list,
)


class TransactionNotFound(StockLedgerError):
    def __init__(self):
        super().__init__("This purchase is not there any more.")


class NotAPurchase(StockLedgerError):
    def __init__(self):
        super().__init__(
            "Only a purchase can be corrected or removed here. "
            "Adjust the stock to what is on the shelf instead."
        )


def _purchase(db: Session, transaction_id: int) -> StockTransaction:
    """The purchase, held until the commit: its order line first, then the
    stock item, as receiving and pricing the line lock them."""
    of = db.query(StockTransaction.order_id, StockTransaction.stock_item_id).filter(
        StockTransaction.id == transaction_id
    ).first()
    if of is None:
        raise TransactionNotFound()
    for table, row_id in ((WantedItem, of.order_id), (StockItem, of.stock_item_id)):
        if row_id is not None:
            db.query(table.id).filter(table.id == row_id).with_for_update().first()
    row = (
        db.query(StockTransaction)
        .filter(StockTransaction.id == transaction_id)
        .with_for_update()
        .first()
    )
    if row is None:
        raise TransactionNotFound()
    if row.transaction_type != "purchase":
        raise NotAPurchase()
    return row


def _currency(code) -> str:
    return (code or "EUR").strip().upper() or "EUR"


def _paid_per_unit(row: StockTransaction):
    """What one unit cost in the row's own currency, as it was typed."""
    return row.unit_cost if row.original_unit_cost is None else row.original_unit_cost


def _correct_cost(row: StockTransaction, item: StockItem, data: dict, unit: str, quantity: float) -> None:
    """The four cost columns after a correction; ``quantity`` is in the item's unit."""
    currency = _currency(data.get("currency") or row.currency)
    paid = _paid_per_unit(row)
    if "unit_cost" in data:
        paid = _per_item_unit(item, data["unit_cost"], unit)
    same_price = (
        currency == _currency(row.currency)
        and (paid is None) == (_paid_per_unit(row) is None)
        and (paid is None or abs(_money(paid) - _money(_paid_per_unit(row))) < 1e-8)
    )
    if same_price and quantity == row.quantity:
        # An imported total need not be its rounded unit cost times the amount.
        return
    if same_price:
        # The same price for another amount. A foreign one keeps the euros it
        # was worked out at: that day's rate may not be known any more.
        for each, total in (("unit_cost", "total_cost"), ("original_unit_cost", "original_total_cost")):
            cost = getattr(row, each)
            if cost is not None:
                setattr(row, total, _storable_cost(float(cost) * quantity))
        return
    columns = {"unit_cost": None, "total_cost": None}
    if paid is not None:
        columns = _cost_in_eur(
            paid, _storable_cost(float(paid) * quantity), currency, row.transaction_date
        )
    row.currency = currency
    row.unit_cost, row.total_cost = columns["unit_cost"], columns["total_cost"]
    row.original_unit_cost = columns.get("original_unit_cost")
    row.original_total_cost = columns.get("original_total_cost")


def correct_purchase(db: Session, transaction_id: int, correction) -> StockTransaction:
    """Change what was sent of a purchase; ``correction`` is a ``PurchaseCorrection``.

    A purchase that came from an order takes the received amount of the order's
    line along. The order's money is the invoice's and stays.

    A price in another currency is worth what it was on the day it was bought,
    so another day is another rate; the euros stay when that day's is not known.
    """
    row = _purchase(db, transaction_id)
    item = row.stock_item
    data = correction.model_dump(exclude_unset=True)
    unit = data.pop("unit", None) or item.default_unit
    bought_on = row.transaction_date.date()
    if data.get("transaction_date"):
        row.transaction_date = data["transaction_date"]
    typed = data.get("quantity")
    quantity = row.quantity if typed is None else _in_item_unit(item, typed, unit)
    _correct_cost(row, item, data, unit, quantity)
    if row.transaction_date.date() != bought_on and row.original_unit_cost is not None:
        use_rate_of_its_day(row, patient=False)
    if typed is not None and quantity != row.quantity:
        if quantity > row.quantity:
            back_on_the_list(item)
        row.quantity, row.unit = quantity, item.default_unit
        order = db.get(WantedItem, row.order_id) if row.order_id else None
        if order is not None and order.status == "received":
            order.received_quantity, order.received_unit = typed, unit
    if data.get("supplier_id") and data["supplier_id"] != row.supplier_id:
        shop = db.get(ScrapingSupplier, data["supplier_id"])
        data["supplier_name"] = shop.name if shop else data.get("supplier_name")
    for name in ("supplier_id", "supplier_name", "lot_number", "expiry_date", "manufacture_date",
                 "order_reference", "notes"):
        if name in data:
            setattr(row, name, data[name])
    db.commit()
    db.refresh(row)
    return row


def remove_purchase(db: Session, transaction_id: int) -> None:
    """Take a purchase out of the ledger, and its stock with it.

    The line of an order it came from stays received.
    """
    db.delete(_purchase(db, transaction_id))
    db.commit()
