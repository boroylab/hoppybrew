"""A received order line's price put right, and what its stock cost then.

An order line keeps its price for Orders and Spending, and Receive writes the
same amount as the cost of the stock. A price typed wrong (the one without VAT,
say) is wrong in both, so correcting the line takes its purchase along: while
the purchase still costs what the line did, or the line had no price.

A purchase that costs something else was given its own cost, on receiving or
in the item's history, and keeps it. So does one in another currency, and the
purchases of a line that has more than one: how the money is shared among them
is not known.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Dict, Iterable, List, Optional

from sqlalchemy.orm import Session

from Database.Models.stock_ledger import StockTransaction

_CENT = Decimal("0.01")
#: ``stock_transactions.unit_cost`` is NUMERIC(14, 8).
_UNIT_COST_PLACES = Decimal("0.00000001")


def _cents(value) -> Decimal:
    return abs(Decimal(str(value))).quantize(_CENT)


def purchases_of(db: Session, wanted_ids: Iterable[int]) -> Dict[int, List[StockTransaction]]:
    """``{order line id: its purchases on the stock ledger}``."""
    found: Dict[int, List[StockTransaction]] = {}
    ids = list(wanted_ids)
    if ids:
        for row in db.query(StockTransaction).filter(
            StockTransaction.order_id.in_(ids),
            StockTransaction.transaction_type == "purchase",
        ):
            found.setdefault(row.order_id, []).append(row)
    return found


def stock_cost(purchases: List[StockTransaction]) -> Optional[Decimal]:
    """What the line's stock cost in EUR; ``None`` with nothing priced."""
    costs = [row.total_cost for row in purchases if row.total_cost is not None]
    return sum(costs, Decimal("0")) if costs else None


def purchase_that_follows(
    purchases: List[StockTransaction], price: Optional[Decimal]
) -> Optional[StockTransaction]:
    """The purchase that costs what the line does (``price``, with VAT), if one does."""
    if len(purchases) != 1:
        return None
    purchase = purchases[0]
    foreign = (purchase.currency or "EUR").upper() != "EUR" or purchase.original_unit_cost is not None
    if foreign or not purchase.quantity:
        return None
    # A cent is no price of its own: 3.5 of 7 kg at 10.03 are 5.01 by the unit cost,
    # and 5.02 as half of the line.
    if price is not None and abs(_cents(price) - _cents(purchase.total_cost or 0)) > _CENT:
        return None
    return purchase


def set_purchase_price(purchase: StockTransaction, price: Decimal) -> None:
    """Make ``purchase`` cost ``price`` in all; no commit."""
    total = abs(Decimal(str(price)))
    purchase.total_cost = total
    purchase.unit_cost = (total / Decimal(str(purchase.quantity))).quantize(_UNIT_COST_PLACES)
