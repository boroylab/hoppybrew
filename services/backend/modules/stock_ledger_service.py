"""Stock ledger service layer (#305).

The transaction-based inventory behind ``/inventory``: stock items, the
transactions that make up their balances (purchases, usage, adjustments, a
whole stock count), the shopping list and its order workflow, and the
dashboard and cost reports. Extracted from ``api/endpoints/stock_ledger.py``,
which now only parses requests, calls in here and maps the errors below to
HTTP (the "thin routers + service layer" pattern; see
``docs/architecture/service-layer.md``).

Functions take an explicit ``Session`` and import nothing from FastAPI. A
refusal is one of the small exception classes below; its ``detail`` is the
text the endpoint has always answered with.

Every function commits its own write, as the endpoints did, except the stock
count: ``stage_stock_count`` adds and flushes, and the router commits inside the
same ``raise_for_db_write`` it always used, so the count stays all or nothing.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone, tzinfo
from decimal import Decimal
from typing import List, Optional, Tuple

import sqlalchemy as sa
from pydantic import ValidationError
from sqlalchemy import desc, func, or_
from sqlalchemy.orm import Query, Session, aliased, joinedload, object_session

from Database.Models.batches import Batches
from Database.Models.stock_ledger import StockItem, StockTransaction, WantedItem
from Database.Models.Suppliers.supplier import ScrapingSupplier, SupplierProduct
from Database.Schemas.stock_ledger import (
    WANTED_ITEM_EMPTY_MESSAGE,
    WANTED_ITEM_NAMING_FIELDS,
    WantedItemBase,
    WantedItemResponse,
    wanted_item_names_something,
)
from Database.Schemas.strict_input import numeric_column_bound
from Database.timestamps import utc_now
from modules.batch_service import brewer_day
from modules.catalogue.service import neat
from modules.catalogue.stock import items_named_as
from modules.partial_receipt import received_part, settle_rest
from modules.purchase_currency import cost_columns
from modules.received_price import purchase_that_follows, purchases_of, set_purchase_price, stock_cost
from modules.stock_units import stock_unit_for_product
from modules.vat_setting import forget_rate, price_with_vat, set_price_with_vat, stamp_install_rate
from Services.currency_service import get_currency_service
from modules.wanted_item_cost import convert_units, estimate_wanted_cost, price_in_eur


class StockLedgerError(Exception):
    """A request the stock ledger refuses; ``detail`` is the message."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class StockItemNotFound(StockLedgerError):
    def __init__(self):
        super().__init__("Inventory item not found")


class StockItemUsedByBatch(StockLedgerError):
    """Deleting an item whose use a batch still records: 409."""

    def __init__(self, item: StockItem, batches: List[str]):
        shown = ", ".join(batches[:3]) + (", …" if len(batches) > 3 else "")
        super().__init__(
            f"{item.name} was used in {shown}. Deleting it would also delete that use "
            "and its cost from the batch. If it is all gone, adjust its stock to 0 and "
            "take it off the list instead."
        )


class StockItemStillInStock(StockLedgerError):
    """Taking an item off the list while the ledger holds some of it: 409."""

    def __init__(self, item: StockItem, on_hand: float):
        super().__init__(
            f"{item.name} still has {_count_number(on_hand)} {item.default_unit} in stock. "
            "Adjust its stock to 0 first, then take it off the list."
        )


class ProductNotFound(StockLedgerError):
    def __init__(self):
        super().__init__("Product not found")


class PackNotSold(StockLedgerError):
    def __init__(self):
        super().__init__("The shop does not sell this product in that size")


class StockItemExistsForProduct(StockLedgerError):
    def __init__(self):
        super().__init__("Inventory item already exists for this product")


class BatchNotFound(StockLedgerError):
    def __init__(self):
        super().__init__("Batch not found")


class WantedItemNotFound(StockLedgerError):
    def __init__(self):
        super().__init__("Wanted item not found")


class CostTooLarge(StockLedgerError):
    """Quantity times unit cost overflows its NUMERIC(10, 2) column (#417)."""

    def __init__(self):
        super().__init__(
            "Quantity times unit cost is too large to store. "
            "Check both numbers."
        )


class UnitNotCountable(StockLedgerError):
    """An amount in a unit its stock item cannot be counted in (#177)."""

    def __init__(self, item: StockItem, unit: Optional[str]):
        super().__init__(
            f"{item.name} is counted in {item.default_unit}, and an amount in "
            f"{unit} cannot be converted to that. Enter the amount in "
            f"{item.default_unit}."
        )


class UnitChangeUnclear(StockLedgerError):
    """A new unit for an item with stock in one that has no conversion (#274)."""

    def __init__(self, item: StockItem, unit: str):
        super().__init__(
            f"{item.name} has stock in {item.default_unit}, and {item.default_unit} "
            f"cannot be converted to {unit}. Say how many {unit} one "
            f"{item.default_unit} is."
        )


class NoAdjustmentNeeded(StockLedgerError):
    def __init__(self):
        super().__init__("No adjustment needed - quantity matches")


class CountDateInFuture(StockLedgerError):
    def __init__(self):
        super().__init__("The count date cannot be in the future.")


class CountedItemsNotFound(StockLedgerError):
    """A stock count names stock items that do not exist."""


class CountedItemsInactive(StockLedgerError):
    """A stock count names stock items that are no longer active."""


class StockChangedWhileCounting(StockLedgerError):
    """The ledger moved between counting an item and saving the count: 409."""

    def __init__(self, moved: List[str]):
        super().__init__(
            f"Your stock changed after you counted: {', '.join(moved)}. "
            "Nothing was saved. Load the list again and count these once more."
        )


class StockChangedWhileAdjusting(StockLedgerError):
    """The ledger moved between opening "Adjust" and saving it: 409."""

    def __init__(self, item: StockItem, was: float, now: float):
        super().__init__(
            f"The stock changed after you opened this: {item.name} "
            f"({_count_number(was)} → {_count_number(now)} {item.default_unit}). "
            "Nothing was saved. Look at the shelf again, then save what is there."
        )


class WantedItemNamesNothing(StockLedgerError):
    """An update would leave a wanted item with no name, product or stock item."""

    def __init__(self):
        super().__init__(WANTED_ITEM_EMPTY_MESSAGE)


class WantedItemStateConflict(StockLedgerError):
    """An order step that the shopping-list item's status does not allow (#561).

    A 409: the request is well formed, but the item has already moved past
    the step -- most often a second receive of an item that is received.
    """


class WantedItemNotStorable(StockLedgerError):
    """A shopping-list row its own response could not carry (#591).

    ``POST /wanted/from-product`` used to commit the row and only then fail
    to answer it, so the client saw a 500 and a retry added it twice. The row
    is now checked against the response first and not written if it fails.
    """

    def __init__(self, error: ValidationError):
        problems = "; ".join(
            f"{'.'.join(str(part) for part in e['loc']) or 'item'}: {e['msg']}"
            for e in error.errors()
        )
        super().__init__(f"The shopping-list item cannot be stored: {problems}")


class WantedItemNeedsStock(StockLedgerError):
    """Receive without stock on a row of goods (#701.2): 422."""

    def __init__(self):
        super().__init__(
            "Only a shipping, fee, discount or refund line is received without "
            "stock. Goods are received with Receive, which records them on the "
            "stock ledger."
        )


class StockItemUndetermined(StockLedgerError):
    """Receiving an order found no stock item and was not allowed to make one."""

    def __init__(self):
        super().__init__(
            "Could not determine or create stock item. Provide stock_item_id or enable create_stock_item."
        )


# =============================================================================
# Helper Functions
# =============================================================================

# ``stock_transactions.total_cost`` and ``wanted_items.estimated_cost`` are both
# NUMERIC(10, 2).
_COST_LIMIT = numeric_column_bound(10, 2).le


# A supplier product's category is free text ("malt", "Hops", "adjunct", ...);
# a stock item's or a shopping-list row's is one of ``ItemCategory``. Anything
# not recognised is "other" rather than a value the response refuses (#591).
_PRODUCT_CATEGORY_TO_ITEM = {
    **dict.fromkeys(
        ("fermentable", "fermentables", "malt", "malts", "grain", "grains",
         "adjunct", "adjuncts", "sugar", "sugars", "extract", "extracts"),
        "fermentable",
    ),
    **dict.fromkeys(("hop", "hops"), "hop"),
    **dict.fromkeys(("yeast", "yeasts"), "yeast"),
    **dict.fromkeys(("misc", "miscs"), "misc"),
    "equipment": "equipment",
    **dict.fromkeys(("consumable", "consumables"), "consumable"),
}


def item_category_for_product(category: Optional[str]) -> str:
    """The ``ItemCategory`` for a supplier product's category text."""
    key = (category or "").strip().lower()
    return _PRODUCT_CATEGORY_TO_ITEM.get(key, "other")


# A stock item's categories: a shopping-list row may also be an order's
# shipping, fee, discount, refund or packaging line (#688), which a stock
# item made from it cannot be.
_STOCK_CATEGORIES = frozenset(
    {"fermentable", "hop", "yeast", "misc", "equipment", "consumable", "other"}
)


def _stock_category(category: Optional[str]) -> Optional[str]:
    """``category`` when a stock item can have it, "other" when it cannot."""
    if category is None:
        return None
    return category if category in _STOCK_CATEGORIES else "other"


def _storable_cost(cost: float) -> float:
    """``cost`` unchanged, or a 422 when its column cannot hold it (#417).

    The schemas bound every cost a client sends, but these two columns are also
    filled with a product (quantity x unit cost) that no schema ever sees:
    a quantity and a unit cost that each fit can still multiply into a number
    PostgreSQL refuses with ``numeric field overflow``, which was a 500.
    """
    if not abs(cost) <= _COST_LIMIT:  # written this way round so NaN fails too
        raise CostTooLarge()
    return cost


def _in_item_unit(item: StockItem, quantity: float, unit: Optional[str]) -> float:
    """``quantity`` of ``unit`` in the unit ``item`` is counted in (#177).

    A balance is the plain sum of the item's transactions, so every one of
    them is written in ``item.default_unit``: 500 g of an item counted in kg
    is 0.5. Raises ``UnitNotCountable`` when there is no conversion (ml to g,
    a pack to g), before anything is written.
    """
    converted = convert_units(quantity, unit, item.default_unit)
    if converted is None:
        raise UnitNotCountable(item, unit)
    return converted


def _cost_per(unit_cost, size: float) -> Decimal:
    """``unit_cost`` when the unit it was for is ``size`` of another."""
    cost = (Decimal(str(unit_cost)) / Decimal(str(size))).quantize(_UNIT_COST_PLACES)
    if abs(cost) >= _UNIT_COST_LIMIT:
        raise CostTooLarge()
    return cost


def _per_item_unit(item: StockItem, unit_cost, unit: Optional[str]):
    """``unit_cost`` per ``unit`` as the cost per unit ``item`` is counted in.

    0.01 per g is 10 per kg. The amount and its cost are converted together,
    or the average cost would be of another unit than the balance it values.
    """
    if unit_cost is None:
        return None
    size = _in_item_unit(item, 1.0, unit)
    if size == 1.0:
        return unit_cost
    return _cost_per(unit_cost, size)


def _cost_in_eur(unit_cost, total_cost, currency: str, bought_at: datetime) -> dict:
    """The cost columns of a transaction (``cost_columns``), or a 422 (#269).

    A currency worth more than the euro can turn an amount that fits its
    column into one that does not.
    """
    columns = cost_columns(unit_cost, total_cost, currency, bought_at.date())
    if columns["total_cost"] is not None:
        _storable_cost(columns["total_cost"])
    if columns["unit_cost"] is not None and abs(columns["unit_cost"]) >= _UNIT_COST_LIMIT:
        raise CostTooLarge()
    return columns


def _money(value) -> Decimal:
    """A stored cost as a ``Decimal``; NULL counts as nothing (#316).

    The cost columns are NUMERIC, so SQLAlchemy hands them back as ``Decimal``
    already. The rollups below used to convert each one to ``float`` before
    adding it up, which is where 0.1 + 0.2 became 0.30000000000000004 in a
    report. They add up the decimals now and turn only the finished total into
    a JSON number.
    """
    if value is None:
        return Decimal(0)
    return value if isinstance(value, Decimal) else Decimal(str(value))


def _share(part: Decimal, whole: Decimal) -> float:
    """``part`` as a percentage of ``whole``; 0 when there is nothing to share."""
    return float(part / whole * 100) if whole > 0 else 0


# ``stock_transactions.unit_cost`` is NUMERIC(14, 8) since 0089_column_types
# (#607). At the four places it had, a sack's cost per gram (38.90 over
# 25 000 g, 0.001556) averaged out at 0.0016 and the sack was valued at 40.00.
_UNIT_COST_PLACES = Decimal("0.00000001")
# NUMERIC(14, 8) keeps six digits before the point.
_UNIT_COST_LIMIT = Decimal("1000000")


def _weighted_cost(cost_sum, quantity) -> Optional[Decimal]:
    """The quantity-weighted average unit cost, or ``None`` with nothing priced.

    ``sum(unit_cost x quantity) / sum(quantity)`` over what has a price; a
    purchase at 0 (a gift, a free sample) does, one without a cost has not.
    This was a plain ``AVG(unit_cost)``, so 25 kg at 1.00 and a 1 kg top-up
    at 5.00 averaged 3.00 and the dashboard valued the 26 kg at 78.00 instead
    of 30.00 (#561). The division is done here rather than in SQL so SQLite
    (the tests) and PostgreSQL give the same answer, and is rounded to the
    eight places the column stores.
    """
    if cost_sum is None or not quantity:
        return None
    average = _money(cost_sum) / _money(quantity)
    return average.quantize(_UNIT_COST_PLACES)


_EMPTY_BALANCE = {
    'current_stock': 0.0,
    'average_cost': None,
    'last_purchase_date': None,
    'last_usage_date': None,
    'nearest_expiry': None,
}


@dataclass
class _Lot:
    """One arrival in the ledger, and how much of it is still there."""

    quantity: float
    left: float
    expiry: Optional[date]
    lot_number: Optional[str]
    unit_cost: Optional[Decimal]
    bought: bool  # else found: a correction upwards


def _lots_left(db: Session, stock_item_ids) -> dict:
    """``{stock_item_id: [_Lot, ...]}``, the oldest first, emptied ones included.

    A use that names a lot (``lot_number``) took from that one; every other
    took from the oldest that had something left, whatever was used first
    (#277). Both the expiry and the worth of what is left go by it (#438).
    """
    ids = StockTransaction.stock_item_id.in_(stock_item_ids)
    lots = {}
    for sid, quantity, expiry, lot_number, unit_cost, kind in db.query(
        StockTransaction.stock_item_id,
        StockTransaction.quantity,
        StockTransaction.expiry_date,
        StockTransaction.lot_number,
        StockTransaction.unit_cost,
        StockTransaction.transaction_type,
    ).filter(ids, StockTransaction.quantity > 0).order_by(
        StockTransaction.transaction_date, StockTransaction.id
    ):
        lots.setdefault(sid, []).append(
            _Lot(quantity, quantity, expiry, lot_number, unit_cost, kind == 'purchase')
        )

    loose = {}
    for sid, lot_number, quantity in db.query(
        StockTransaction.stock_item_id,
        StockTransaction.lot_number,
        -func.sum(StockTransaction.quantity),
    ).filter(ids, StockTransaction.quantity < 0).group_by(
        StockTransaction.stock_item_id, StockTransaction.lot_number
    ):
        if lot_number:
            named = [lot for lot in lots.get(sid, ()) if lot.lot_number == lot_number]
            quantity = _take_from(named, quantity)
        loose[sid] = loose.get(sid, 0.0) + quantity
    for sid, quantity in loose.items():
        _take_from(lots.get(sid, ()), quantity)
    return lots


def _nearest_expiry(lots) -> Optional[date]:
    """The first expiry among what is still there.

    So an emptied bag does not count, an expired one on the shelf does, and
    an item with nothing left has no date (#277).
    """
    return min((lot.expiry for lot in lots if lot.expiry and lot.left > _NOTHING_LEFT), default=None)


def _average_cost(lots) -> Optional[Decimal]:
    """What a unit of what is still there cost, or ``None`` when that is not known (#438).

    Purchases that are used up do not count: four sacks at 0.90 a kilogram are
    gone, the one at 2.40 is there, so a kilogram is worth 2.40 and not 1.20.

    What a count found is first taken to be of the newest purchases, of which
    less was used than recorded; only what is above everything bought was
    never paid for here. That, and a purchase without a price, takes the average of
    the rest. With nothing left it is the price of the last purchase, for the
    form that buys the next one.
    """
    found = sum(lot.left for lot in lots if not lot.bought)
    known, on_hand = [], found
    for lot in reversed(lots):
        if not lot.bought:
            continue
        again = min(lot.quantity - lot.left, found)
        found -= again
        left = lot.left + again
        on_hand += left
        if left > _NOTHING_LEFT and lot.unit_cost is not None:
            known.append((_money(left), lot.unit_cost))
    if on_hand <= _NOTHING_LEFT:
        paid = [lot.unit_cost for lot in lots if lot.bought and lot.unit_cost is not None]
        return _money(paid[-1]).quantize(_UNIT_COST_PLACES) if paid else None
    return _weighted_cost(
        sum((left * _money(cost) for left, cost in known), Decimal(0)),
        sum((left for left, _ in known), Decimal(0)),
    )


# Less than this is what adding and taking 0.1s leaves, not stock.
_NOTHING_LEFT = 1e-6


def _take_from(lots, quantity: float) -> float:
    """Take ``quantity`` from ``lots`` in order; return what they were short of."""
    for lot in lots:
        used = min(lot.left, quantity)
        lot.left -= used
        quantity -= used
    return quantity


def get_stock_balances(db: Session, stock_item_ids) -> dict:
    """Compute balances for many items in one grouped query, and two more
    for the expiry and the cost of what is left (``_lots_left``).

    The per-item get_stock_balance() run in a loop was the N+1 behind the slow
    inventory list + dashboard. This returns {stock_item_id: balance_dict} for
    all requested ids; items with no transactions are simply absent (callers
    fall back to _EMPTY_BALANCE).
    """
    ids = list(stock_item_ids)
    if not ids:
        return {}
    rows = db.query(
        StockTransaction.stock_item_id.label('sid'),
        func.sum(StockTransaction.quantity).label('total_quantity'),
        func.max(StockTransaction.transaction_date).filter(
            StockTransaction.transaction_type == 'purchase'
        ).label('last_purchase'),
        func.max(StockTransaction.transaction_date).filter(
            StockTransaction.transaction_type == 'use'
        ).label('last_usage'),
    ).filter(
        StockTransaction.stock_item_id.in_(ids)
    ).group_by(StockTransaction.stock_item_id).all()
    lots = _lots_left(db, ids)

    return {
        r.sid: {
            'current_stock': float(r.total_quantity or 0),
            'average_cost': _average_cost(lots.get(r.sid, ())),
            'last_purchase_date': r.last_purchase,
            'last_usage_date': r.last_usage,
            'nearest_expiry': _nearest_expiry(lots.get(r.sid, ())),
        }
        for r in rows
    }


def get_stock_balance(db: Session, stock_item_id: int) -> dict:
    """The current balance of one inventory item (``get_stock_balances``)."""
    return get_stock_balances(db, [stock_item_id]).get(
        stock_item_id, dict(_EMPTY_BALANCE)
    )


def enrich_stock_item(
    db: Session, item: StockItem, balance: dict = None, today: Optional[date] = None
) -> dict:
    """Add computed fields to stock item.

    Pass a pre-computed ``balance`` (from get_stock_balances) to avoid a
    per-item query; otherwise it falls back to a single-item lookup.

    ``today`` is the brewer's day (``brewer_day``, #628), which ``is_expired``
    goes by: the server's is UTC, which in the evening west of Greenwich is
    already tomorrow, and just after midnight east of it still yesterday.
    """
    if balance is None:
        balance = get_stock_balance(db, item.id)

    data = {
        **item.__dict__,
        'current_stock': balance['current_stock'],
        'current_stock_unit': item.default_unit,
        'average_cost': balance['average_cost'],
        'nearest_expiry': balance['nearest_expiry'],
        'is_expired': (
            balance['nearest_expiry'] is not None and
            balance['nearest_expiry'] < brewer_day(today)
        ),
        'last_purchase_date': balance['last_purchase_date'],
        'last_usage_date': balance['last_usage_date'],
        'is_low_stock': (
            item.reorder_point is not None and
            balance['current_stock'] <= item.reorder_point
        ),
    }

    # Add product name if linked
    if item.product_id and item.product:
        data['product_name'] = item.product.name

    # Add supplier name if linked
    if item.preferred_supplier_id and item.preferred_supplier:
        data['supplier_name'] = item.preferred_supplier.name

    return data


# =============================================================================
# Stock Items CRUD
# =============================================================================

def list_stock_items(
    db: Session,
    category: Optional[str] = None,
    product_id: Optional[int] = None,
    search: Optional[str] = None,
    low_stock_only: bool = False,
    active_only: bool = True,
    any_shop: bool = False,
    limit: int = 100,
    offset: int = 0,
    today: Optional[date] = None,
) -> List[dict]:
    """List all stock items with current balances.

    ``today`` is the brewer's day, for what has expired (``enrich_stock_item``).
    ``any_shop``: the product also under another shop's name for it (#416),
    and what was typed in by hand and is called that.
    """
    query = db.query(StockItem)

    if active_only:
        query = query.filter(StockItem.is_active.is_(True))

    if category:
        query = query.filter(StockItem.category == category)

    if product_id is not None:
        wanted = StockItem.product_id == product_id
        if any_shop:
            listing = aliased(SupplierProduct)
            product = sa.select(SupplierProduct.catalogue_product_id).where(
                SupplierProduct.id == product_id).scalar_subquery()
            wanted = or_(
                wanted,
                StockItem.product_id.in_(sa.select(listing.id).where(listing.catalogue_product_id == product)),
                StockItem.id.in_(items_named_as(db, product_id)))
        query = query.filter(wanted)

    if search:
        # ``autoescape``: a ``%`` or ``_`` the user typed is that character,
        # not a wildcard, so "100%" no longer matches every name that has
        # "100" in it and "_" no longer matches everything (#561).
        query = query.filter(
            or_(
                StockItem.name.icontains(search, autoescape=True),
                StockItem.subcategory.icontains(search, autoescape=True),
            )
        )

    if low_stock_only:
        # The same rule as ``is_low_stock`` in enrich_stock_item, but in the
        # query, so it is applied BEFORE offset/limit. Filtering the page after
        # the database had cut it returned short pages and could never reach a
        # low-stock item that sat beyond the first ``limit`` rows (#312).
        balance = (
            sa.select(func.coalesce(func.sum(StockTransaction.quantity), 0))
            .where(StockTransaction.stock_item_id == StockItem.id)
            .correlate(StockItem)
            .scalar_subquery()
        )
        query = query.filter(
            StockItem.reorder_point.isnot(None),
            balance <= StockItem.reorder_point,
        )

    # ``id`` breaks ties between items of the same category and name, so two
    # pages can never both hold, or both miss, the same row.
    items = query.options(
        joinedload(StockItem.product),
        joinedload(StockItem.preferred_supplier),
    ).order_by(StockItem.category, StockItem.name, StockItem.id).offset(
        offset).limit(limit).all()

    # One grouped query for all balances instead of one per item (N+1).
    balances = get_stock_balances(db, [item.id for item in items])

    return [
        enrich_stock_item(
            db, item, balance=balances.get(item.id, _EMPTY_BALANCE), today=today
        )
        for item in items
    ]


def create_stock_item(db: Session, item) -> StockItem:
    """Create a new inventory item; ``item`` is a ``StockItemCreate``."""
    db_item = StockItem(**item.model_dump())
    db.add(db_item)
    db.commit()
    db.refresh(db_item)
    return db_item


def get_stock_item(
    db: Session,
    item_id: int,
    include_transactions: bool = False,
    today: Optional[date] = None,
) -> dict:
    """Get a single inventory item with balance (``today``: the brewer's day)."""
    item = db.query(StockItem).filter(StockItem.id == item_id).first()
    if not item:
        raise StockItemNotFound()

    result = enrich_stock_item(db, item, today=today)

    if include_transactions:
        transactions = db.query(StockTransaction).filter(
            StockTransaction.stock_item_id == item_id
        ).order_by(
            desc(StockTransaction.transaction_date), desc(StockTransaction.id)
        ).limit(20).all()
        result['recent_transactions'] = transactions

    return result


def _change_unit(
    db: Session, item: StockItem, unit: str, factor: Optional[float], update_data: dict
) -> None:
    """Count ``item`` in ``unit``, with its history and its reorder numbers; no commit.

    A balance is the sum of the item's transactions, all in ``default_unit``,
    so a new unit alone made 5000 g into 5000 kg (#274). Grams to kilograms is
    converted; for grams to pieces ``factor`` says how many of the new unit
    one of the old is, and without it nothing is changed
    (``UnitChangeUnclear``). What was paid in all stays as it is.

    An unchanged unit ignores ``factor``, so the same request sent twice
    converts once.
    """
    old = item.default_unit
    if unit == old:
        return
    size = convert_units(1.0, old, unit)
    if size is None:
        size = factor
    rows = db.query(StockTransaction).filter(StockTransaction.stock_item_id == item.id).all()
    reorder = [
        name for name in ("reorder_point", "reorder_quantity")
        if name not in update_data and getattr(item, name) is not None
    ]
    if size is None:
        if rows or reorder:
            raise UnitChangeUnclear(item, unit)
        return
    for name in reorder:
        setattr(item, name, _count_rounded(getattr(item, name) * size))
    for row in rows:
        row.quantity = _count_rounded(row.quantity * size)
        row.unit = unit
        for column in ("unit_cost", "original_unit_cost"):
            cost = getattr(row, column)
            if cost is not None:
                setattr(row, column, _cost_per(cost, size))


def _count_rounded(value: float) -> float:
    """``value`` without the last digits a float conversion leaves (0.30000000000000004)."""
    return round(value, 9)


def back_on_the_list(item: Optional[StockItem]) -> None:
    """Put ``item`` back on the list because stock of it came in; no commit.

    An item taken off the list (``is_active`` false) is in no list, count or
    stock value, so what comes in would be there and not be seen.
    """
    if item is not None and item.is_active is False:
        item.is_active = True


def _held_stock_item(db: Session, item_id: int) -> StockItem:
    """The stock item, and nobody else's until this commits.

    What is written follows from what is on hand, so two at once run one after
    the other. A caller that names a batch too locks the batch first, as
    ``inventory_service.consume_ingredients`` does.
    """
    item = db.query(StockItem).filter(StockItem.id == item_id).with_for_update().first()
    if not item:
        raise StockItemNotFound()
    return item


def _held_wanted_item(db: Session, item_id: int) -> WantedItem:
    """The order line, and nobody else's until this commits.

    So a step is judged by the status the line has, not by the one it had
    before somebody else received or deleted it.
    """
    item = db.query(WantedItem).filter(WantedItem.id == item_id).with_for_update().first()
    if not item:
        raise WantedItemNotFound()
    return item


def _hold_product(db: Session, product_id: int) -> None:
    """One at a time per product, so two lines of it make one stock item."""
    db.query(SupplierProduct.id).filter(SupplierProduct.id == product_id).with_for_update().first()


def update_stock_item(db: Session, item_id: int, item_update) -> StockItem:
    """Update an inventory item; ``item_update`` is a ``StockItemUpdate``.

    Another ``default_unit`` converts what the ledger holds (``_change_unit``).
    ``is_active`` false takes a used-up item off the list and keeps its
    history; ``StockItemStillInStock`` while there is some of it.
    """
    item = _held_stock_item(db, item_id)

    update_data = item_update.model_dump(exclude_unset=True)
    if update_data.get("is_active") is False and item.is_active is not False:
        on_hand = get_stock_balance(db, item.id)["current_stock"]
        if on_hand > _NOTHING_LEFT:
            raise StockItemStillInStock(item, on_hand)
    factor = update_data.pop("unit_factor", None)
    if "default_unit" in update_data:
        _change_unit(db, item, update_data["default_unit"], factor, update_data)
    for key, value in update_data.items():
        setattr(item, key, value)

    db.commit()
    db.refresh(item)
    return item


def delete_stock_item(db: Session, item_id: int) -> None:
    """Delete an inventory item and its transactions.

    Not one that a batch used: the use is on these transactions, so the
    batch would lose the ingredient and its cost without a word.
    """
    item = _held_stock_item(db, item_id)
    batches = (
        db.query(Batches.batch_name)
        .join(StockTransaction, StockTransaction.batch_id == Batches.id)
        .filter(
            StockTransaction.stock_item_id == item_id,
            StockTransaction.transaction_type == "use",
        )
        .group_by(Batches.id, Batches.batch_name)
        .order_by(Batches.id)
        .all()
    )
    if batches:
        raise StockItemUsedByBatch(item, [name for (name,) in batches])

    # An order or the shopping list may have the name from here only (#344).
    for line in db.query(WantedItem).filter(WantedItem.stock_item_id == item_id):
        if line.product is None:
            if not has_own_name(line):
                line.custom_name = item.name
            line.category = line.category or item.category
        line.stock_item_id = None
    db.flush()
    db.delete(item)
    db.commit()


def create_stock_item_from_product(db: Session, product_id: int) -> StockItem:
    """Create an inventory item from a product catalog entry.

    One that was taken off the list comes back on it, with its history.
    """
    product = db.query(SupplierProduct).filter(
        SupplierProduct.id == product_id).first()
    if not product:
        raise ProductNotFound()

    # Check if inventory item already exists for this product
    _hold_product(db, product_id)
    existing = db.query(StockItem).filter(
        StockItem.product_id == product_id).first()
    if existing and existing.is_active is False:
        back_on_the_list(existing)
        db.commit()
        db.refresh(existing)
        return existing
    if existing:
        raise StockItemExistsForProduct()

    # Determine category from product
    category = item_category_for_product(product.category)

    db_item = StockItem(
        product_id=product_id,
        library_fermentable_id=product.library_fermentable_id,
        library_hop_id=product.library_hop_id,
        library_yeast_id=product.library_yeast_id,
        name=product.name,
        category=category,
        default_unit=stock_unit_for_product(product, category),
        preferred_supplier_id=product.supplier_id,
    )

    db.add(db_item)
    db.commit()
    db.refresh(db_item)
    return db_item


# =============================================================================
# Inventory Transactions
# =============================================================================

def list_transactions(
    db: Session,
    stock_item_id: Optional[int] = None,
    transaction_type: Optional[str] = None,
    batch_id: Optional[int] = None,
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
    limit: int = 100,
    offset: int = 0,
) -> List[dict]:
    """List inventory transactions; ``from_date`` and ``to_date`` are both included."""
    query = db.query(StockTransaction)

    if stock_item_id:
        query = query.filter(StockTransaction.stock_item_id == stock_item_id)

    if transaction_type:
        query = query.filter(
            StockTransaction.transaction_type == transaction_type)

    if batch_id:
        query = query.filter(StockTransaction.batch_id == batch_id)

    if from_date:
        query = query.filter(StockTransaction.transaction_date >= from_date)

    if to_date:
        # The whole of that day, as the cost report has it.
        query = query.filter(
            StockTransaction.transaction_date <= datetime.combine(to_date, datetime.max.time())
        )

    # ``id`` settles the order of what was recorded at the same moment, so a page
    # neither repeats a row of the one before it nor misses one (#441).
    transactions = query.options(
        joinedload(StockTransaction.stock_item),
        joinedload(StockTransaction.batch),
    ).order_by(
        desc(StockTransaction.transaction_date), desc(StockTransaction.id)
    ).offset(offset).limit(limit).all()

    # Enrich with item names
    result = []
    for trans in transactions:
        data = trans.__dict__.copy()
        if trans.stock_item:
            data['stock_item_name'] = trans.stock_item.name
        if trans.batch:
            # Batches defines `batch_name`, not `name` — `trans.batch.name`
            # raised AttributeError and 500'd the whole list as soon as any
            # batch-linked ('use') transaction existed. See #320.
            data["batch_name"] = trans.batch.batch_name
        result.append(data)

    return result


def create_transaction(db: Session, transaction) -> StockTransaction:
    """Create a generic inventory transaction; ``transaction`` is a ``StockTransactionCreate``."""
    # Verify stock item exists
    item = _held_stock_item(db, transaction.stock_item_id)

    # Calculate total cost if unit cost provided. ``is None``, not falsiness:
    # an explicit total of 0 is a total, and a unit cost of 0 gives one (#561).
    data = transaction.model_dump()
    if data.get('unit_cost') is not None and data.get('total_cost') is None:
        data['total_cost'] = _storable_cost(
            abs(data['quantity']) * float(data['unit_cost'])
        )

    if not data.get('transaction_date'):
        data['transaction_date'] = utc_now()
    data.update(_cost_in_eur(
        _per_item_unit(item, data.get('unit_cost'), data['unit']),
        data.get('total_cost'),
        data['currency'],
        data['transaction_date'],
    ))
    data['quantity'] = _in_item_unit(item, data['quantity'], data['unit'])
    data['unit'] = item.default_unit

    db_trans = StockTransaction(**data)
    db.add(db_trans)
    if db_trans.quantity > 0:
        back_on_the_list(item)
    db.commit()
    db.refresh(db_trans)
    return db_trans


def record_purchase(db: Session, purchase) -> StockTransaction:
    """Record a purchase (inventory in); ``purchase`` is a ``PurchaseTransaction``."""
    item = _held_stock_item(db, purchase.stock_item_id)

    # Get supplier name if ID provided
    supplier_name = purchase.supplier_name
    if purchase.supplier_id and not supplier_name:
        supplier = db.query(ScrapingSupplier).filter(
            ScrapingSupplier.id == purchase.supplier_id).first()
        if supplier:
            supplier_name = supplier.name

    total_cost = _storable_cost(purchase.quantity * float(purchase.unit_cost))
    bought_at = purchase.transaction_date or utc_now()

    db_trans = StockTransaction(
        stock_item_id=purchase.stock_item_id,
        transaction_type="purchase",
        quantity=_in_item_unit(item, purchase.quantity, purchase.unit),
        unit=item.default_unit,
        **_cost_in_eur(
            _per_item_unit(item, purchase.unit_cost, purchase.unit),
            total_cost, purchase.currency, bought_at,
        ),
        currency=purchase.currency.strip().upper() or "EUR",
        supplier_id=purchase.supplier_id,
        supplier_name=supplier_name,
        lot_number=purchase.lot_number,
        expiry_date=purchase.expiry_date,
        manufacture_date=purchase.manufacture_date,
        order_id=purchase.order_id,
        order_reference=purchase.order_reference,
        transaction_date=bought_at,
        notes=purchase.notes,
    )

    db.add(db_trans)
    back_on_the_list(item)
    db.commit()
    db.refresh(db_trans)
    return db_trans


def record_usage(db: Session, usage) -> StockTransaction:
    """Record usage, in a batch or not (inventory out); ``usage`` is a ``UsageTransaction``."""
    # Verify the batch exists, when the use names one (#538: it is optional).
    if usage.batch_id is not None:
        batch = db.query(Batches.id).filter(
            Batches.id == usage.batch_id
        ).with_for_update().first()
        if not batch:
            raise BatchNotFound()
    item = _held_stock_item(db, usage.stock_item_id)

    db_trans = StockTransaction(
        stock_item_id=usage.stock_item_id,
        transaction_type="use",
        # Negative for usage
        quantity=-_in_item_unit(item, usage.quantity, usage.unit),
        unit=item.default_unit,
        batch_id=usage.batch_id,
        lot_number=usage.lot_number,
        transaction_date=utc_now(),
        notes=usage.notes,
    )

    db.add(db_trans)
    db.commit()
    db.refresh(db_trans)
    return db_trans


def record_adjustment(db: Session, adjustment) -> StockTransaction:
    """Record an inventory adjustment (count correction); ``adjustment`` is an ``AdjustmentTransaction``."""
    item = _held_stock_item(db, adjustment.stock_item_id)

    # Get current balance
    balance = get_stock_balance(db, adjustment.stock_item_id)
    current = balance['current_stock']

    # Calculate delta, rounded as the stock count rounds it: the balance is a
    # float sum, so "no change" can come out as 1e-16 and was written as a
    # transaction (#561). What is written is not cut there: 50 g counted in
    # ounces, to six decimals, are 49.999997 g and not enough for 50.
    counted = _in_item_unit(item, adjustment.new_quantity, adjustment.unit)
    delta = _count_rounded(counted - current)

    if round(delta, _COUNT_DECIMALS) == 0:
        raise NoAdjustmentNeeded()
    expected = adjustment.expected_quantity
    if expected is not None and round(expected - current, _COUNT_DECIMALS) != 0:
        raise StockChangedWhileAdjusting(item, expected, current)

    transaction_type = "adjust_up" if delta > 0 else "adjust_down"

    db_trans = StockTransaction(
        stock_item_id=adjustment.stock_item_id,
        transaction_type=transaction_type,
        quantity=delta,
        unit=item.default_unit,
        location=adjustment.location,
        transaction_date=utc_now(),
        notes=(
            f"Adjustment: {adjustment.reason}. Previous: {current}, "
            f"New: {counted}. {adjustment.notes or ''}"
        ),
    )

    db.add(db_trans)
    if delta > 0:
        back_on_the_list(item)
    db.commit()
    db.refresh(db_trans)
    return db_trans


# =============================================================================
# Stock count (stock-take)
# =============================================================================

# Quantities are floats summed by the database, so "2.2 - 1.2" is not exactly 1.
# A difference is taken to this many decimals: far finer than anything weighed
# at a shelf (a milligram of a kilogram item), far coarser than float noise.
_COUNT_DECIMALS = 6


def _count_number(value: float) -> str:
    """A quantity as a person writes it: 12.0 -> "12", 1.2000000002 -> "1.2"."""
    text = f"{round(value, _COUNT_DECIMALS):.{_COUNT_DECIMALS}f}"
    text = text.rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def stock_count_moment(
    requested: Optional[date], zone: Optional[tzinfo] = None
) -> Tuple[date, datetime]:
    """The day a count is dated and the timestamp its adjustments get.

    ``count_date`` is the day the shelves were counted and dates the
    adjustments; the difference is always against the present balance, so a
    count dated in the past still leaves today's balance equal to the count.
    ``zone`` is the brewer's: in the American evening the server is in tomorrow,
    and a count of today is not one of the past (#443).
    Raises ``CountDateInFuture`` before anything is read or written.
    """
    now = utc_now()
    here = now.astimezone(zone) if zone else now
    today = here.date() if zone else date.today()
    count_date = requested or today
    # One day of slack: a browser east of the server is already in tomorrow
    # for the first hours after its midnight.
    if count_date > today + timedelta(days=1):
        raise CountDateInFuture()
    counted_at = (
        now
        if count_date >= today
        else datetime.combine(count_date, here.timetz()).astimezone(timezone.utc)
    )
    return count_date, counted_at


def stage_stock_count(
    db: Session, count, count_date: date, counted_at: datetime, user
) -> List[dict]:
    """Add one adjustment per counted item that differs from the ledger; flush.

    For every counted item the counted quantity is compared with what the
    ledger holds **now** -- not with a figure the client sends -- and one
    ``adjust_up`` or ``adjust_down`` transaction is written for the difference.
    An item whose count matches the ledger gets no transaction. Items that are
    not in the request are not touched.

    ``count`` is a ``StockCountRequest``; ``count_date`` and ``counted_at``
    come from ``stock_count_moment``; ``user`` is the signed-in account (or
    ``None``) the transactions are credited to. Raises ``CountedItemsNotFound``,
    ``CountedItemsInactive`` or ``StockChangedWhileCounting`` before adding
    anything: 5 kg counted, 4 kg brewed, and then saving the 5 put the 4 back.

    No commit: the caller owns the transaction, and rolls the whole count back
    on any failure, so a count is saved all or nothing.
    """
    note = (count.note or "").strip()
    ids = [line.stock_item_id for line in count.items]

    # Locked in id order for the length of the transaction, so two saves of
    # the same count (a double tap, a retry) run one after the other and
    # the second finds nothing left to adjust.
    items = {
        item.id: item
        for item in db.query(StockItem)
        .filter(StockItem.id.in_(ids))
        .order_by(StockItem.id)
        .with_for_update()
        .all()
    }

    missing = [str(item_id) for item_id in ids if item_id not in items]
    if missing:
        raise CountedItemsNotFound(
            f"Stock item not found: id {', '.join(missing)}. "
            "Nothing was saved."
        )
    inactive = [
        items[item_id].name for item_id in ids if not items[item_id].is_active
    ]
    if inactive:
        raise CountedItemsInactive(
            "Inactive stock items cannot be counted: "
            f"{', '.join(inactive)}. Nothing was saved."
        )

    balances = get_stock_balances(db, ids)
    moved = []
    for line in count.items:
        item = items[line.stock_item_id]
        held = balances.get(item.id, _EMPTY_BALANCE)['current_stock']
        # A count that is what the ledger holds changes nothing, whenever it was made.
        if (
            line.expected_quantity is not None
            and round(line.expected_quantity - held, _COUNT_DECIMALS) != 0
            and round(line.counted_quantity - held, _COUNT_DECIMALS) != 0
        ):
            moved.append(
                f"{item.name} ({_count_number(line.expected_quantity)} → "
                f"{_count_number(held)} {item.default_unit})"
            )
    if moved:
        raise StockChangedWhileCounting(moved)
    lines = []
    for line in count.items:
        item = items[line.stock_item_id]
        previous = balances.get(item.id, _EMPTY_BALANCE)['current_stock']
        # Written to more places than it is judged by, as an adjustment is: what
        # rounding left was a second difference, when the same count came again.
        difference = _count_rounded(line.counted_quantity - previous)
        transaction = None
        if round(difference, _COUNT_DECIMALS) != 0:
            unit = item.default_unit
            notes = (
                f"Stock count {count_date.isoformat()}: counted "
                f"{_count_number(line.counted_quantity)} {unit}, ledger said "
                f"{_count_number(previous)} {unit}"
            )
            transaction = StockTransaction(
                stock_item_id=item.id,
                transaction_type="adjust_up" if difference > 0 else "adjust_down",
                quantity=difference,
                unit=unit,
                transaction_date=counted_at,
                notes=f"{notes}. {note}" if note else notes,
                created_by=getattr(user, "username", None) or "stock_count",
            )
            db.add(transaction)
        lines.append(
            (item, previous, line.counted_quantity, difference, transaction)
        )

    db.flush()  # every transaction has its id before anything is committed
    return [
        {
            "stock_item_id": item.id,
            "name": item.name,
            "unit": item.default_unit,
            "previous_quantity": round(previous, _COUNT_DECIMALS),
            "counted_quantity": counted,
            "difference": round(difference, _COUNT_DECIMALS) + 0.0,  # -0.0 -> 0.0
            "transaction_type": (
                transaction.transaction_type if transaction else None
            ),
            "transaction_id": transaction.id if transaction else None,
        }
        for item, previous, counted, difference, transaction in lines
    ]


def stock_count_summary(count_date: date, results: List[dict]) -> dict:
    """The ``StockCountResponse`` body for a saved count."""
    adjusted = sum(1 for result in results if result["transaction_id"] is not None)
    return {
        "count_date": count_date,
        "counted": len(results),
        "adjusted": adjusted,
        "unchanged": len(results) - adjusted,
        "items": results,
    }


# =============================================================================
# Shopping List (Wanted Items)
# =============================================================================

def wanted_items_query(
    db: Session,
    status: Optional[str] = None,
    category: Optional[str] = None,
    priority: Optional[str] = None,
) -> Query:
    """The shopping list, filtered and in priority order, ready to paginate."""
    query = db.query(WantedItem)

    if status:
        query = query.filter(WantedItem.status == status)
    else:
        # Default: exclude received/cancelled
        query = query.filter(WantedItem.status.in_(
            ['wanted', 'ordered', 'shipped']))

    if category:
        query = query.filter(WantedItem.category == category)

    if priority:
        query = query.filter(WantedItem.priority == priority)

    return query.order_by(
        # Priority order: urgent, high, normal, low
        sa.case(
            (WantedItem.priority == 'urgent', 1),
            (WantedItem.priority == 'high', 2),
            (WantedItem.priority == 'normal', 3),
            (WantedItem.priority == 'low', 4),
            else_=5
        ),
        WantedItem.created_at
    )


def has_own_name(item: WantedItem) -> bool:
    return bool(item.custom_name and item.custom_name.strip())


def forget_gone_supplier(item: WantedItem) -> None:
    """The row was given a shop, or none: the deleted one's name goes (#344)."""
    item.gone_supplier_name = item.gone_supplier_country = None


def _rows_on_stock_ledger(items) -> set:
    """The ids of ``items`` that a stock transaction references (#701.3)."""
    ids = [item.id for item in items if item.id is not None]
    session = object_session(items[0]) if items else None
    if not ids or session is None:
        return set()
    return {
        order_id
        for (order_id,) in session.query(StockTransaction.order_id)
        .filter(StockTransaction.order_id.in_(ids))
        .distinct()
    }


def _as_float(value) -> Optional[float]:
    return float(value) if value is not None else None


def linked_product_summary(product: SupplierProduct) -> dict:
    """What a shopping-list row shows of its product (#722.1): its name and
    category, its price in its own currency and per pack, and its pictures."""
    return {
        "id": product.id,
        "name": product.name,
        "category": product.category,
        "supplier_id": product.supplier_id,
        "price": _as_float(product.price),
        "currency": product.currency or "EUR",
        "price_eur": price_in_eur(product),
        "package_size": product.package_size,
        "package_unit": product.package_unit,
        "package_size_value": _as_float(product.package_size_value),
        "price_per_unit": _as_float(product.price_per_unit),
        "image_url": product.image_url,
        "image_local_path": product.image_local_path,
    }


def enrich_wanted_items(items) -> List[dict]:
    """Each wanted item as a dict with the names of what it links to."""
    items = list(items)
    on_ledger = _rows_on_stock_ledger(items)
    db = object_session(items[0]) if items else None
    purchases = purchases_of(db, on_ledger) if on_ledger else {}
    # Enrich with names
    result = []
    for item in items:
        data = item.__dict__.copy()
        data['on_stock_ledger'] = item.id in on_ledger
        bought = purchases.get(item.id)
        if bought:
            data['stock_cost'] = _as_float(stock_cost(bought))
            data['stock_cost_follows'] = (
                purchase_that_follows(bought, price_with_vat(db, item)) is not None
            )
        if item.product:
            data['product_name'] = item.product.name
            # What the shopping list, the orders and the item page show of
            # the product (#722.1): they used to look it up in the first
            # 1000 products of the catalogue, which misses most of a full
            # scrape.
            data['linked_product'] = linked_product_summary(item.product)
            # A row with no category of its own reads as its product's
            # (#719.10), not "Other". The stored value is left as it is.
            if not data.get('category'):
                data['category'] = item_category_for_product(item.product.category)
        if item.stock_item:
            data['stock_item_name'] = item.stock_item.name
        if item.ordered_from_supplier:
            data['supplier_name'] = item.ordered_from_supplier.name
        elif item.gone_supplier_name:
            data['supplier_name'] = item.gone_supplier_name
        if item.recipe:
            data['recipe_name'] = item.recipe.name
        # Fall back to the linked product's current price when no estimate was
        # captured at creation (e.g. items imported/restored before pricing was
        # available), without mutating the stored value. The price is for one
        # pack, so the quantity is put in packs first (#581): 100 g of a 100 g
        # pack is one pack price, not a hundred of them. No estimate when the
        # units cannot be matched up.
        if data.get('estimated_cost') is None and item.product is not None:
            data['estimated_cost'] = estimate_wanted_cost(
                item.product, item.quantity, item.unit
            )
        result.append(data)

    return result


def get_wanted_item(db: Session, item_id: int) -> dict:
    """One shopping-list row by id, enriched as the list enriches it (#607).

    In any status: the list leaves received and cancelled rows out by
    default, and the item page behind a row has to show it after it was
    received.
    """
    item = db.query(WantedItem).filter(WantedItem.id == item_id).first()
    if not item:
        raise WantedItemNotFound()
    return enrich_wanted_items([item])[0]


def wanted_item_answer(item: WantedItem) -> dict:
    """A row just written, in the shape ``GET /wanted/{id}`` gives it (#613).

    The write routes answered with the bare row, so ``product_name``,
    ``supplier_name`` and the other linked names were null and the item page
    had to read the row again to show them.
    """
    return enrich_wanted_items([item])[0]


def add_to_shopping_list(db: Session, item) -> WantedItem:
    """Add item to shopping list; ``item`` is a ``WantedItemCreate``.

    A row linked to a product and given no category takes the product's
    (#719.10). The estimate is kept in EUR (#198): one given in
    ``estimated_currency`` is converted, and dropped when there is no rate.
    """
    values = item.model_dump(exclude={"estimated_currency"})
    if values.get("estimated_cost") is not None and item.estimated_currency:
        in_eur = get_currency_service().to_eur(
            values["estimated_cost"], item.estimated_currency
        )
        values["estimated_cost"] = None if in_eur is None else _storable_cost(float(in_eur))
    db_item = WantedItem(**values)
    if not db_item.category and db_item.product_id is not None:
        product = db.query(SupplierProduct).filter(
            SupplierProduct.id == db_item.product_id).first()
        if product is not None:
            db_item.category = item_category_for_product(product.category)
    db.add(db_item)
    db.commit()
    db.refresh(db_item)
    return db_item


def _own_pack(product: SupplierProduct) -> Optional[Tuple[float, str]]:
    """The size of the listing itself: (100, "g")."""
    pack = (product.offer_facts or {}).get("pack") or {}
    return next(((float(amount), unit) for unit, amount in pack.items()), None)


def _price_of_pack(product: SupplierProduct, pack: Tuple[float, str]) -> float:
    """What the shop asks for another size on the product's page: the lowest,
    of what is in stock when any is, as the page puts it first."""
    amount, unit = pack
    prices = [
        (not more.get("in_stock"), more["price"]) for more in (product.offer_facts or {}).get("more") or ()
        if abs((more.get("pack") or {}).get(unit, 0.0) - amount) < 0.001]
    if not prices:
        raise PackNotSold()
    return min(prices)[1]


def _written(amount: float, unit: str) -> str:
    large = amount >= 1000
    return f"{amount / 1000 if large else amount:g} {({'g': 'kg', 'ml': 'l'}[unit]) if large else unit}"


def add_product_to_shopping_list(
    db: Session,
    product_id: int,
    quantity: float = 1,
    priority: str = "normal",
    reason: Optional[str] = None,
    pack: Optional[Tuple[float, str]] = None,
) -> WantedItem:
    """Add a product from catalog to shopping list.

    ``pack`` is another size on the same page of the shop, in g or ml (#416):
    "3 of 250 g" goes on the list as 750 g, because a pack of the product is
    its main size wherever the list counts packs.
    """
    product = db.query(SupplierProduct).filter(
        SupplierProduct.id == product_id).first()
    if not product:
        raise ProductNotFound()

    estimate, unit, name = estimate_wanted_cost(product, quantity, "pkg"), "pkg", None
    if pack is not None and _own_pack(product) != pack:
        amount, unit = pack
        price = _price_of_pack(product, pack)
        in_eur = get_currency_service().to_eur(price, product.currency)
        estimate = None if in_eur is None else round(float(in_eur) * quantity, 2)
        name = f"{neat(product.name, product.taxonomy_subcategory)[:230]} {_written(amount, unit)}"
        quantity *= amount
    db_item = WantedItem(
        product_id=product_id,
        custom_name=name,
        category=item_category_for_product(product.category),
        # ``quantity`` is a number of packs (Add to List asks how many) and
        # the price is a pack's, so the unit says packs (#589). It used to be
        # the pack's own unit, so one 100 g pack read "1 g".
        # ``modules/wanted_item_cost`` and the shopping list's line cost both
        # read "pkg" as a count of packs.
        quantity=quantity,
        unit=unit,
        priority=priority,
        reason=reason,
        # Preselect the supplier for this wanted item so the shopping list can show
        # where we intend to order it from (even before the item is marked "ordered").
        ordered_from_supplier_id=product.supplier_id,
        # ``is not None``: a product priced at 0 is estimated at 0 (#561).
        # In EUR, whatever the shop charges in (#198).
        estimated_cost=None if estimate is None else _storable_cost(estimate),
    )

    db.add(db_item)
    db.flush()
    db.refresh(db_item)
    # Check the row against the response before committing it (#591): a row
    # the response cannot carry used to be stored and still answered with a
    # 500, so the client's retry stored it a second time.
    # The response reads an unknown word as its default, so the words are held
    # to the write schema.
    try:
        WantedItemBase.model_validate(
            {field: getattr(db_item, field) for field in ("category", "priority")}
        )
        WantedItemResponse.model_validate(db_item)
    except ValidationError as exc:
        db.rollback()
        raise WantedItemNotStorable(exc) from exc
    db.commit()
    db.refresh(db_item)
    return db_item


# What a row's estimate is worked out from (#613.4).
_ESTIMATE_INPUTS = ("quantity", "unit", "product_id")


def _same_cost(a, b) -> bool:
    """Two costs that are the same to the cent; ``None`` only equals ``None``."""
    if a is None or b is None:
        return a is None and b is None
    cent = Decimal("0.01")
    return Decimal(str(a)).quantize(cent) == Decimal(str(b)).quantize(cent)


def expected_cost(db: Session, item: WantedItem) -> Optional[float]:
    """What a row of the list counts for, in EUR with VAT, as on the shopping
    list: what was paid, else its estimate, else the shop's price (#384)."""
    cost = price_with_vat(db, item)
    if cost is None:
        cost = _shown_estimate(item)
    elif item.category in ("discount", "refund"):
        cost = -abs(cost)
    return _as_float(cost)


def _shown_estimate(item: WantedItem):
    """The estimate the list shows for ``item``: its own, or the fallback."""
    if item.estimated_cost is not None or item.product is None:
        return item.estimated_cost
    return estimate_wanted_cost(item.product, item.quantity, item.unit)


def _recomputed_estimate(db: Session, item: WantedItem, update_data: dict):
    """The estimate ``update_data`` leaves ``item`` with, if it changes it.

    ``modules.wanted_item_cost``'s rule, worked out again when the update
    changes the quantity, the unit or the product (#613.4). Editing the
    quantity on the item page used to leave the stored estimate as it was:
    three packs still estimated at one pack's price.

    Returns ``(True, estimate)`` to store ``estimate`` -- ``None`` when the
    amount cannot be put in terms of the product's packs, which is what the
    list shows then too -- or ``(False, None)`` to leave it as the update
    has it, which is when:

    - nothing the estimate is worked out from changes;
    - the row has no product after the update: its estimate was typed in, and
      there is no price to work one out from;
    - the same request sets an estimate of its own. The item page sends the
      whole form, the estimate too, so one equal to the estimate the row was
      showing counts as not set.
    """
    changed = any(
        field in update_data and update_data[field] != getattr(item, field)
        for field in _ESTIMATE_INPUTS
    )
    if not changed:
        return False, None
    if "estimated_cost" in update_data and not _same_cost(
        update_data["estimated_cost"], _shown_estimate(item)
    ):
        return False, None
    product_id = update_data.get("product_id", item.product_id)
    if product_id is None:
        return False, None
    product = db.query(SupplierProduct).filter(SupplierProduct.id == product_id).first()
    if product is None:
        return False, None
    estimate = estimate_wanted_cost(
        product,
        update_data.get("quantity", item.quantity),
        update_data.get("unit", item.unit),
    )
    return True, None if estimate is None else _storable_cost(estimate)


def update_wanted_item(db: Session, item_id: int, item_update) -> WantedItem:
    """Update a shopping list item; ``item_update`` is a ``WantedItemUpdate``.

    A received line's price takes the cost of its stock along when that was
    the same (``received_price``).
    """
    item = _held_wanted_item(db, item_id)

    update_data = item_update.model_dump(exclude_unset=True)
    # An explicit null status or priority is no change, not a row without one.
    for field in ("status", "priority"):
        if update_data.get(field, "") is None:
            del update_data[field]

    # The status first (#624.1): a refused one leaves every field as it was.
    _ensure_status_correction(item, update_data.get("status"))
    undone = _steps_taken_back(item, update_data.get("status"))

    # The rule POST applies (#319), on the row as this update would leave it:
    # clearing the name, the product and the stock item together used to store
    # a row that refers to nothing. Checked only when the update touches one of
    # the three, so an older row that is already empty can still have its
    # quantity or status changed -- and can be repaired by naming it.
    if any(field in update_data for field in WANTED_ITEM_NAMING_FIELDS):
        after = {
            field: update_data.get(field, getattr(item, field))
            for field in WANTED_ITEM_NAMING_FIELDS
        }
        if not wanted_item_names_something(**after):
            raise WantedItemNamesNothing()

    recompute, estimate = _recomputed_estimate(db, item, update_data)
    if recompute:
        update_data["estimated_cost"] = estimate

    priced = "order_cost_gross" in update_data and (
        update_data["order_cost_gross"] is not None or "order_cost" not in update_data
    )
    # A new cost without VAT makes the invoice's amounts with VAT stale
    # (#688): the row's total with VAT is worked out from the new one.
    if not priced and "order_cost" in update_data and not _same_cost(
        update_data["order_cost"], item.order_cost
    ):
        update_data["order_cost_gross"] = None
        update_data["original_cost_gross"] = None

    # A price with VAT decides the one without (#226). The same price again is
    # no change, so an invoice's own amounts stay.
    if priced:
        gross = update_data.pop("order_cost_gross")
        update_data.pop("order_cost", None)

    was = price_with_vat(db, item)
    for key, value in update_data.items():
        setattr(item, key, value)
    if "ordered_from_supplier_id" in update_data:
        forget_gone_supplier(item)
    if priced and not _same_cost(gross, price_with_vat(db, item)):
        set_price_with_vat(db, item, gross)
    now = price_with_vat(db, item)
    if item.status == "received" and now is not None and not _same_cost(was, now):
        purchase = purchase_that_follows(purchases_of(db, [item.id]).get(item.id, []), was)
        if purchase is not None:
            set_purchase_price(purchase, now)
    for stamp in undone:
        setattr(item, stamp, None)
    if "status" in update_data and item.status == "wanted":
        forget_rate(db, item)

    db.commit()
    db.refresh(item)
    return item


# What ``PUT /wanted/{id}`` may do with the status (#624.1). It used to set
# any status, so a received row could be put back to shipped and received a
# second time (twice the stock), or deleted. Forward is the order steps'
# job: they stamp the step's date, and Receive writes the purchase. The PUT
# corrects: back a step among the active statuses (the order page's Revert),
# cancel a row that is not received, and put a cancelled row back on the list.
# Nothing leaves "received". Sending the status a row already has is no
# change, so a client that sends its whole form is not refused.
_ACTIVE_STEPS = ("wanted", "ordered", "shipped")

STATUS_CORRECTIONS = {
    "wanted": frozenset({"cancelled"}),
    "ordered": frozenset({"wanted", "cancelled"}),
    "shipped": frozenset({"wanted", "ordered", "cancelled"}),
    "cancelled": frozenset({"wanted"}),
    "received": frozenset(),
}

# The route that takes a row forward to each status.
_STEP_ROUTE = {
    "ordered": "Mark as Ordered (POST /inventory/wanted/{id}/order)",
    "shipped": "Mark as Shipped (POST /inventory/wanted/{id}/ship)",
    "received": "Receive (POST /inventory/wanted/{id}/receive)",
}

# The date each active step stamps, cleared when the step is taken back.
_STEP_STAMP = {"ordered": "ordered_at", "shipped": "shipped_at"}


def _ensure_status_correction(item: WantedItem, status: Optional[str]) -> None:
    """Raise ``WantedItemStateConflict`` unless the PUT may set ``status``."""
    current = item.status or "wanted"
    if status is None or status == current:
        return
    if status in STATUS_CORRECTIONS.get(current, frozenset()):
        return
    if current == "received":
        when = (
            f" on {item.received_at.date().isoformat()}" if item.received_at else ""
        )
        raise WantedItemStateConflict(
            f"This item was received{when} and its purchase is on the stock "
            f"ledger, so its status cannot be changed to {status}."
        )
    if current == "cancelled":
        raise WantedItemStateConflict(
            f"This item is cancelled. Put it back to wanted first; it cannot "
            f"be set to {status} directly."
        )
    raise WantedItemStateConflict(
        f"An item moves from {current} to {status} through "
        f"{_STEP_ROUTE[status]}, which records the step; the status alone "
        f"cannot be set forward."
    )


def _steps_taken_back(item: WantedItem, status: Optional[str]) -> List[str]:
    """The step dates a move back to ``status`` clears (#624.2).

    Reverting shipped to ordered left ``shipped_at`` set, so the item's
    history still said it had shipped. A cancelled row keeps its dates: it
    shows what had happened before it was cancelled.
    """
    current = item.status or "wanted"
    if status not in _ACTIVE_STEPS or status == current:
        return []
    target = _ACTIVE_STEPS.index(status)
    return [
        stamp
        for step, stamp in _STEP_STAMP.items()
        if _ACTIVE_STEPS.index(step) > target
    ]


# The order workflow (#561): wanted -> ordered -> shipped -> received, with
# ``cancelled`` set aside. Each step may be taken from the statuses before it
# -- an order can be marked shipped without having been marked ordered, and
# received straight from the list -- and "ordered" and "shipped" may be
# repeated to correct their details. Nothing goes backwards, and nothing
# leaves "received" or "cancelled" through these steps: a received item's
# purchase is already on the ledger. (``PUT /wanted/{id}`` corrects a status
# backwards, see ``STATUS_CORRECTIONS``.)
ORDER_STEP_FROM = {
    "ordered": frozenset({"wanted", "ordered"}),
    "shipped": frozenset({"wanted", "ordered", "shipped"}),
    "received": frozenset({"wanted", "ordered", "shipped"}),
}

_STEP_VERB = {
    "ordered": "marked as ordered",
    "shipped": "marked as shipped",
    "received": "received",
}


def _ensure_order_step(item: WantedItem, step: str) -> None:
    """Raise ``WantedItemStateConflict`` unless ``item`` may move to ``step``."""
    status = item.status or "wanted"
    if status in ORDER_STEP_FROM[step]:
        return
    verb = _STEP_VERB[step]
    if status == "received":
        when = (
            f" on {item.received_at.date().isoformat()}" if item.received_at else ""
        )
        reason = (
            f"This item was already received{when} and its purchase is on the "
            f"stock ledger, so it cannot be {verb} again."
        )
    elif status == "cancelled":
        reason = f"This item is cancelled, so it cannot be {verb}."
    else:
        reason = f"This item is already {status}, so it cannot be {verb} now."
    raise WantedItemStateConflict(reason)


def mark_as_ordered(db: Session, item_id: int, order_info) -> WantedItem:
    """Mark shopping list item as ordered; ``order_info`` is a ``MarkAsOrdered``."""
    item = _held_wanted_item(db, item_id)
    _ensure_order_step(item, "ordered")

    # The install's VAT rate goes with a row leaving the list (2.1.1).
    stamp_install_rate(db, item, item.status)
    item.status = "ordered"
    item.ordered_at = utc_now()
    item.ordered_from_supplier_id = order_info.supplier_id
    forget_gone_supplier(item)
    item.order_reference = order_info.order_reference
    if order_info.order_cost_gross is not None:
        set_price_with_vat(db, item, order_info.order_cost_gross)
    else:
        # Without VAT. The amounts with VAT of an earlier order are not this one's.
        item.order_cost = order_info.order_cost
        item.order_cost_gross = item.original_cost_gross = None
    if order_info.notes:
        item.notes = f"{item.notes or ''}\n[Ordered] {order_info.notes}".strip(
        )

    db.commit()
    db.refresh(item)
    return item


def mark_as_shipped(db: Session, item_id: int, ship_info) -> WantedItem:
    """Mark shopping list item as shipped; ``ship_info`` is a ``MarkAsShipped``."""
    item = _held_wanted_item(db, item_id)
    _ensure_order_step(item, "shipped")

    stamp_install_rate(db, item, item.status)
    item.status = "shipped"
    item.shipped_at = utc_now()
    item.tracking_number = ship_info.tracking_number
    item.expected_delivery = ship_info.expected_delivery
    if ship_info.notes:
        item.notes = f"{item.notes or ''}\n[Shipped] {ship_info.notes}".strip()

    db.commit()
    db.refresh(item)
    return item


def _same_words(a: Optional[str], b: Optional[str]) -> bool:
    return " ".join((a or "").split()).casefold() == " ".join((b or "").split()).casefold()


def _stock_item_named(db: Session, name: str, category: str, receive_info, *, no_product: bool) -> Optional[StockItem]:
    """The item that is kept under ``name`` already: what comes in adds to it.

    The price, the lot and the best-before date are the purchase's, so they are
    no reason for a second item. Another place to keep it is one, and so is a
    unit that cannot be converted. With ``no_product`` an item of a shop's
    product is passed over: a batch finds its stock by the product.
    """
    query = db.query(StockItem).filter(StockItem.category == category)
    if no_product:
        query = query.filter(StockItem.product_id.is_(None))
    place = receive_info.storage_location
    for item in query.order_by(StockItem.is_active.desc(), StockItem.id):
        if (
            _same_words(item.name, name)
            and convert_units(1.0, receive_info.unit, item.default_unit) is not None
            and not (place and item.storage_location and not _same_words(place, item.storage_location))
        ):
            return _held_stock_item(db, item.id)
    return None


def receive_order(db: Session, item_id: int, receive_info) -> dict:
    """
    Receive a shopping list item.
    Creates a stock item (if needed) and records a purchase transaction.

    ``receive_info`` is a ``ReceiveOrder``.

    Receiving is once only (#561). A second receive of a received item -- a
    double tap, a retry after a lost response -- used to write a second
    purchase and double the stock; it is now ``WantedItemStateConflict`` (409)
    and writes nothing. A refusal rather than a quiet success because the
    second request may carry a different quantity or price, and answering
    "received" to it would claim that was recorded when it was not. The row
    is locked first, so two receives racing each other run one after the
    other and the second sees "received".
    """
    wanted = _held_wanted_item(db, item_id)
    _ensure_order_step(wanted, "received")

    # Find or create stock item
    stock_item = None

    if wanted.stock_item_id:
        stock_item = _held_stock_item(db, wanted.stock_item_id)
    elif wanted.product_id and receive_info.create_stock_item:
        # Check if stock item exists for this product
        _hold_product(db, wanted.product_id)
        stock_item = db.query(StockItem).filter(
            StockItem.product_id == wanted.product_id).with_for_update().first()

        if not stock_item:
            # Create new stock item from product
            product = db.query(SupplierProduct).filter(
                SupplierProduct.id == wanted.product_id).first()
            if product:
                name = receive_info.stock_item_name or product.name
                category = _stock_category(wanted.category) or item_category_for_product(product.category)
                stock_item = _stock_item_named(db, name, category, receive_info, no_product=True)
            if stock_item:
                stock_item.product_id = wanted.product_id
            elif product:
                stock_item = StockItem(
                    product_id=wanted.product_id,
                    library_fermentable_id=product.library_fermentable_id,
                    library_hop_id=product.library_hop_id,
                    library_yeast_id=product.library_yeast_id,
                    name=name,
                    category=category,
                    default_unit=receive_info.unit,
                    storage_location=receive_info.storage_location,
                    preferred_supplier_id=wanted.ordered_from_supplier_id,
                )
                db.add(stock_item)
                db.flush()  # Get the ID
    elif receive_info.create_stock_item and wanted.custom_name:
        # The one with that name, else one made from it
        name = receive_info.stock_item_name or wanted.custom_name
        category = _stock_category(wanted.category) or "other"
        stock_item = _stock_item_named(db, name, category, receive_info, no_product=False)
        if not stock_item:
            stock_item = StockItem(
                name=name,
                category=category,
                default_unit=receive_info.unit,
                storage_location=receive_info.storage_location,
            )
            db.add(stock_item)
            db.flush()

    if not stock_item:
        raise StockItemUndetermined()

    # Get supplier name
    supplier_name = None
    if wanted.ordered_from_supplier_id:
        supplier = db.query(ScrapingSupplier).filter(
            ScrapingSupplier.id == wanted.ordered_from_supplier_id
        ).first()
        if supplier:
            supplier_name = supplier.name
    else:
        supplier_name = wanted.gone_supplier_name

    # Create purchase transaction
    total_cost = _storable_cost(
        receive_info.received_quantity * float(receive_info.unit_cost)
    )

    transaction = StockTransaction(
        stock_item_id=stock_item.id,
        transaction_type="purchase",
        quantity=_in_item_unit(
            stock_item, receive_info.received_quantity, receive_info.unit
        ),
        unit=stock_item.default_unit,
        unit_cost=_per_item_unit(
            stock_item, receive_info.unit_cost, receive_info.unit
        ),
        total_cost=total_cost,
        currency="EUR",
        supplier_id=wanted.ordered_from_supplier_id,
        supplier_name=supplier_name,
        lot_number=receive_info.lot_number,
        expiry_date=receive_info.expiry_date,
        manufacture_date=receive_info.manufacture_date,
        order_id=wanted.id,
        order_reference=wanted.order_reference,
        transaction_date=utc_now(),
        notes=receive_info.notes,
    )
    db.add(transaction)
    back_on_the_list(stock_item)

    # The part that did not arrive, while the line still has its status (#271).
    left = None
    if receive_info.rest:
        part = received_part(wanted, receive_info.received_quantity, receive_info.unit)
        if part is not None:
            left = settle_rest(wanted, part, receive_info.rest)
    if left is not None:
        left.stock_item_id = stock_item.id
        db.add(left)

    # Update wanted item
    stamp_install_rate(db, wanted, wanted.status)
    # Typed from the invoice on a line without a price: the stock had it, and
    # Spending said the line cost nothing.
    if receive_info.price_paid and total_cost and price_with_vat(db, wanted) is None:
        set_price_with_vat(db, wanted, total_cost)
    wanted.status = "received"
    wanted.received_at = utc_now()
    wanted.received_quantity = receive_info.received_quantity
    # The stock item the purchase went to (#613.2), so the received row can
    # link to it. A row that named one already keeps it; otherwise it is the
    # one found for the product or the one made here.
    wanted.stock_item_id = stock_item.id
    # The unit of that quantity, which need not be the row's own: two packs
    # are received as 200 g (#607). ``unit`` stays what was ordered.
    wanted.received_unit = receive_info.unit

    db.commit()
    db.refresh(wanted)
    if left is not None:
        db.refresh(left)

    return {
        "message": "Order received successfully",
        "stock_item_id": stock_item.id,
        "transaction_id": transaction.id,
        "wanted_item_id": wanted.id,
        # The row as received, as ``GET /wanted/{id}`` gives it (#613.1), so
        # the item page need not read it again.
        "item": WantedItemResponse.model_validate(
            wanted_item_answer(wanted)
        ).model_dump(mode="json"),
        # The new open line with what is still to come (#271), or null.
        "rest": None if left is None else WantedItemResponse.model_validate(
            wanted_item_answer(left)
        ).model_dump(mode="json"),
    }


# The order lines that are not goods (#701.2): nothing of them goes into
# stock, so they are received without a stock item. Packaging is left out:
# bottles and crates are stock.
NON_STOCK_CATEGORIES = frozenset({"shipping", "fee", "discount", "refund"})


def receive_without_stock(db: Session, item_id: int) -> WantedItem:
    """Mark a shipping, fee, discount or refund line received (#701.2).

    Receive (``receive_order``) records a purchase on the stock ledger and
    so needs a stock item; for these lines it made one, filed under "other".
    Here the row only becomes received, with its own quantity and unit, as
    an imported order's rows are. ``WantedItemNeedsStock`` (422) for goods,
    ``WantedItemStateConflict`` (409) for a row already received or
    cancelled.
    """
    item = _held_wanted_item(db, item_id)
    _ensure_order_step(item, "received")
    if item.category not in NON_STOCK_CATEGORIES:
        raise WantedItemNeedsStock()

    stamp_install_rate(db, item, item.status)
    item.status = "received"
    item.received_at = utc_now()
    item.received_quantity = item.quantity
    item.received_unit = item.unit
    db.commit()
    db.refresh(item)
    return item


def delete_wanted_item(db: Session, item_id: int) -> None:
    """Delete a shopping list item.

    Not one a stock transaction references (#613.6, #701.3):
    ``WantedItemStateConflict`` (409). Such a row is the record of a purchase
    on the stock ledger. Deleting it took it out of its order on the Orders
    page and out of the order's total, and left the purchase with its order
    link cleared: the stock stayed, only the record of where it came from
    went. Any other row can go, a received one included: an imported order's
    rows and a line received without stock have nothing on the ledger
    (until #701 every received row was refused).
    """
    item = _held_wanted_item(db, item_id)
    referenced = (
        db.query(StockTransaction.id)
        .filter(StockTransaction.order_id == item.id)
        .first()
    )
    if referenced is not None:
        when = (
            f" on {item.received_at.date().isoformat()}" if item.received_at else ""
        )
        raise WantedItemStateConflict(
            f"This item was received{when} and its purchase is on the stock "
            "ledger, so it is kept as the record of that order and cannot be "
            "deleted."
        )

    db.delete(item)
    db.commit()


# =============================================================================
# Inventory Dashboard & Analytics
# =============================================================================

def _stock_value(balance: dict) -> Decimal:
    """What is on hand at what it cost (``_average_cost``); nothing on hand is worth nothing."""
    on_hand = max(balance['current_stock'] or 0, 0)
    return Decimal(str(on_hand)) * Decimal(str(balance['average_cost'] or 0))


def inventory_dashboard(db: Session, today: Optional[date] = None) -> dict:
    """Get inventory dashboard with summary stats.

    What was used beyond the ledger's amount is worth nothing, not less than
    nothing: -2 kg of one malt must not lower the value of the others.

    "Expiring soon" is what has expired and what will within 30 days of the
    brewer's ``today`` (``brewer_day``, #628), the longest expired first.
    Both lists are complete: the page shows the first few and says how many more (#440).
    """
    today = brewer_day(today)
    # Total items and value
    items = db.query(StockItem).options(
        joinedload(StockItem.product),
        joinedload(StockItem.preferred_supplier),
    ).filter(StockItem.is_active.is_(True)).all()

    # All balances in one grouped query, reused by both the value loop and the
    # category breakdown below (previously ~2N per-item balance queries).
    balances = get_stock_balances(db, [item.id for item in items])

    total_items = len(items)
    total_value = Decimal(0)
    unpriced_count = 0
    low_stock_items = []
    expiring_soon_items = []

    thirty_days = today + timedelta(days=30)

    for item in items:
        enriched = enrich_stock_item(
            db, item, balance=balances.get(item.id, _EMPTY_BALANCE), today=today
        )
        if enriched.get('average_cost') is not None:
            total_value += _stock_value(enriched)
        elif enriched['current_stock'] > _NOTHING_LEFT:
            unpriced_count += 1

        if enriched.get('is_low_stock'):
            low_stock_items.append(enriched)

        nearest_expiry = enriched.get('nearest_expiry')
        if nearest_expiry and nearest_expiry <= thirty_days:
            expiring_soon_items.append(enriched)
    expiring_soon_items.sort(key=lambda entry: entry['nearest_expiry'])

    # Recent purchases
    recent_purchases = db.query(StockTransaction).options(
        joinedload(StockTransaction.stock_item),
        joinedload(StockTransaction.supplier),
    ).filter(
        StockTransaction.transaction_type == "purchase"
    ).order_by(desc(StockTransaction.transaction_date)).limit(10).all()
    recent_purchases_enriched = []
    for tx in recent_purchases:
        data = tx.__dict__.copy()
        if tx.stock_item:
            data['stock_item_name'] = tx.stock_item.name
        if tx.supplier and not data.get('supplier_name'):
            data['supplier_name'] = tx.supplier.name
        recent_purchases_enriched.append(data)

    # Category breakdown
    category_stats = {}
    for item in items:
        cat = item.category
        if cat not in category_stats:
            category_stats[cat] = {'count': 0, 'value': Decimal(0)}
        category_stats[cat]['count'] += 1
        balance = balances.get(item.id, _EMPTY_BALANCE)
        if balance['average_cost']:
            category_stats[cat]['value'] += _stock_value(balance)

    return {
        "total_items": total_items,
        "total_value": float(total_value),
        # Items that are there, and whose worth is not known: not in the total.
        "unpriced_count": unpriced_count,
        "low_stock_count": len(low_stock_items),
        "expiring_soon_count": len(expiring_soon_items),
        "low_stock_items": low_stock_items,
        "expiring_soon_items": expiring_soon_items,
        "recent_purchases": recent_purchases_enriched,
        "category_breakdown": category_stats,
    }


def cost_analysis(
    db: Session,
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
) -> dict:
    """Get cost analysis report.

    ``from_date`` and ``to_date`` are both whole days and both inclusive; the
    default period is the last 365 days up to and including today.

    The columns compared against them are timestamps, and a date compared
    with a timestamp is that day's midnight. ``<= to_date`` therefore stopped
    at 00:00 on the last day: a purchase recorded today was missing from the
    default report until tomorrow, and an explicit ``to_date`` lost its own
    day the same way. The upper bound is the last microsecond of ``to_date``,
    which is as fine as either column stores.
    """
    if not from_date:
        from_date = date.today() - timedelta(days=365)
    if not to_date:
        to_date = date.today()

    period_start = datetime.combine(from_date, datetime.min.time())
    period_end = datetime.combine(to_date, datetime.max.time())

    # Total purchases in period
    purchases = db.query(StockTransaction).filter(
        StockTransaction.transaction_type == "purchase",
        StockTransaction.transaction_date >= period_start,
        StockTransaction.transaction_date <= period_end,
    ).all()

    total_purchases = sum((_money(p.total_cost) for p in purchases), Decimal(0))

    # Count batches in period
    batch_count = db.query(Batches).filter(
        Batches.created_at >= period_start,
        Batches.created_at <= period_end,
    ).count()

    # Cost by category
    category_costs = {}
    for p in purchases:
        if p.stock_item:
            cat = p.stock_item.category
            if cat not in category_costs:
                category_costs[cat] = {'cost': Decimal(0), 'count': 0}
            category_costs[cat]['cost'] += _money(p.total_cost)
            category_costs[cat]['count'] += 1

    by_category = [
        {
            "category": cat,
            "total_cost": float(data['cost']),
            "percentage": _share(data['cost'], total_purchases),
            "item_count": data['count'],
        }
        for cat, data in category_costs.items()
    ]

    # Cost by supplier
    supplier_costs = {}
    for p in purchases:
        supplier = p.supplier_name or "Unknown"
        if supplier not in supplier_costs:
            supplier_costs[supplier] = {'cost': Decimal(0), 'count': 0}
        supplier_costs[supplier]['cost'] += _money(p.total_cost)
        supplier_costs[supplier]['count'] += 1

    by_supplier = [
        {
            "supplier_name": supplier,
            "total_cost": float(data['cost']),
            "percentage": _share(data['cost'], total_purchases),
            "order_count": data['count'],
        }
        for supplier, data in supplier_costs.items()
    ]

    # Monthly trend
    monthly_costs = {}
    for p in purchases:
        month = p.transaction_date.strftime("%Y-%m")
        if month not in monthly_costs:
            monthly_costs[month] = Decimal(0)
        monthly_costs[month] += _money(p.total_cost)

    monthly_trend = [
        {"period": month, "cost": float(cost)}
        for month, cost in sorted(monthly_costs.items())
    ]

    return {
        "period_start": from_date,
        "period_end": to_date,
        "total_purchases": float(total_purchases),
        "total_batches": batch_count,
        "average_cost_per_batch": (
            float(total_purchases / batch_count) if batch_count > 0 else None
        ),
        "by_category": sorted(by_category, key=lambda x: x['total_cost'], reverse=True),
        "by_supplier": sorted(by_supplier, key=lambda x: x['total_cost'], reverse=True),
        "monthly_trend": monthly_trend,
    }


def item_cost_history(db: Session, item_id: int) -> dict:
    """Get cost history for a specific item."""
    item = db.query(StockItem).filter(StockItem.id == item_id).first()
    if not item:
        raise StockItemNotFound()

    purchases = db.query(StockTransaction).filter(
        StockTransaction.stock_item_id == item_id,
        StockTransaction.transaction_type == "purchase",
    ).order_by(StockTransaction.transaction_date).all()

    history = []
    for p in purchases:
        history.append({
            "date": p.transaction_date,
            "quantity": p.quantity,
            "unit": p.unit,
            "unit_cost": float(p.unit_cost) if p.unit_cost is not None else None,
            "total_cost": float(p.total_cost) if p.total_cost is not None else None,
            "supplier": p.supplier_name,
        })

    # Calculate statistics over the priced purchases. A purchase at 0 is
    # priced -- it was dropped here as if it had no price (#561) -- and the
    # average is weighted by quantity. It is that of all purchases ever; the
    # stock balance's is of what is still there (#438).
    priced = [p for p in purchases if p.unit_cost is not None]
    if priced:
        costs = [_money(p.unit_cost) for p in priced]
        average = _weighted_cost(
            sum((_money(p.unit_cost) * _money(p.quantity) for p in priced), Decimal(0)),
            sum((_money(p.quantity) for p in priced), Decimal(0)),
        )
        avg_cost = float(average) if average is not None else None
        min_cost = float(min(costs))
        max_cost = float(max(costs))
    else:
        avg_cost = min_cost = max_cost = None

    return {
        "item_id": item_id,
        "item_name": item.name,
        "purchase_count": len(purchases),
        "average_cost": avg_cost,
        "min_cost": min_cost,
        "max_cost": max_cost,
        "history": history,
    }
