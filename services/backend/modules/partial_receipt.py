"""Part of an order line arrives (#271).

500 g were ordered and 200 g came: the line became "received" and the other
300 g were open nowhere, while Spending counted the price of all 500 g. The
person now says what is with the rest:

``to_come``
    It is still to come. The line is split: the received line keeps what
    arrived with its part of the cost, and a new line of the same order has
    the rest. The two together are the line as it was, to the cent.
``not_paid``
    It does not come and is not charged: the cost goes down to the part.
``paid``
    It does not come, but it was paid for: the cost stays what it was.

A client that does not say gets what it always got: the line is received as it
stands.
"""

from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from Database.Models import WantedItem
from modules.wanted_item_cost import convert_units, counts_packs, pack_size_in

# What a line costs, and what of it can be split. ``order_cost`` is without
# VAT and ``order_cost_gross`` with; ``original_cost_gross`` is in the shop's
# currency.
_COSTS = ("estimated_cost", "order_cost", "order_cost_gross", "original_cost_gross")

# What a line with the rest has in common with the one it came out of.
_COPIED = (
    "product_id", "stock_item_id", "custom_name", "category", "unit",
    "priority", "reason", "recipe_id", "price_notes",
    "status", "ordered_at", "ordered_from_supplier_id", "order_reference",
    "gone_supplier_name", "gone_supplier_country",
    "vat_rate", "currency", "shipped_at", "tracking_number",
    "expected_delivery", "notes",
)

_CENT = Decimal("0.01")

# Less than this of a line is a rounding difference: 453.6 g are a pound.
_TOLERANCE = 0.001


def _amount_in(product, quantity: float, unit: Optional[str], to: Optional[str]) -> Optional[float]:
    """``quantity`` in another unit, through the product's pack where needed."""
    known = convert_units(quantity, unit, to)
    if known is not None or product is None:
        return known
    if counts_packs(unit):
        size = pack_size_in(product, to)
        return None if size is None else quantity * size
    if counts_packs(to):
        size = pack_size_in(product, unit)
        return None if not size else quantity / size
    return None


def received_part(item: WantedItem, quantity: float, unit: Optional[str]) -> Optional[float]:
    """The part of the line that arrived, between 0 and 1.

    ``None`` when nothing is missing, or when the two amounts cannot be
    compared (2 packs of an unknown size against 180 g).
    """
    ordered = _amount_in(item.product, float(item.quantity or 0), item.unit, unit)
    if not ordered or ordered <= 0:
        return None
    part = quantity / ordered
    return part if 0 <= part < 1 - _TOLERANCE else None


def _part_of(cost, part: float) -> Decimal:
    return (Decimal(str(cost)) * Decimal(str(part))).quantize(_CENT, ROUND_HALF_UP)


def settle_rest(item: WantedItem, part: float, rest: str) -> Optional[WantedItem]:
    """Do what was said about the rest; answers the new open line, if any.

    Called before the line is marked received, so the rest has the status the
    line had. The caller adds it to the session.
    """
    if rest == "paid":
        return None
    left = None
    if rest == "to_come":
        ordered = float(item.quantity)
        arrived = round(ordered * part, 6)
        left = WantedItem(
            quantity=round(ordered - arrived, 6),
            **{field: getattr(item, field) for field in _COPIED},
        )
        item.quantity = arrived
    for field in _COSTS:
        cost = getattr(item, field)
        if cost is None:
            continue
        kept = _part_of(cost, part)
        if left is not None:
            setattr(left, field, Decimal(str(cost)) - kept)
        setattr(item, field, kept)
    return left
