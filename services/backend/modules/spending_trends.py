"""How spending develops: litres to share it over, and the price of the same
thing over the years (#202). ``modules/spending_service.py`` adds the money up;
what is here is only read by its summary.
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, tzinfo
from decimal import Decimal
from typing import Dict, Iterable, List, Optional, Tuple

from sqlalchemy.orm import Session

from Database.Models.batches import Batches
from modules.dashboard_summary import BREWED_STATUSES, brew_day, brewed_litres
from modules.wanted_item_cost import base_unit, convert_units, counts_packs, normalize_unit

#: Lines of an order that are money but not a thing.
NOT_A_THING = frozenset({"shipping", "fee", "discount", "refund"})

#: Weighed or measured things bought by this much or more are compared per kg
#: or litre, smaller ones per 100 g or 100 ml. In grams or millilitres.
_BY_THE_KILO = 1000


# =============================================================================
# Litres
# =============================================================================

def litres_brewed(
    db: Session, first_order: Optional[date], today: date, zone: Optional[tzinfo] = None
) -> dict:
    """The litres of every brewed batch per year, as the dashboard counts them.

    A batch in planning is not brewed. One from before the first order counts
    apart, in ``before_first_order``: what it cost was never recorded, so it
    would make every litre look cheaper than it was.
    """
    years: Dict[int, List[float]] = defaultdict(list)
    before: List[float] = []
    batches = db.query(
        Batches.brew_date,
        Batches.batch_size,
        Batches.packaged_volume_l,
        Batches.fermenter_volume_l,
    ).filter(Batches.status.in_(BREWED_STATUSES))
    for batch in batches:
        day = brew_day(batch.brew_date, zone)
        litres = brewed_litres(batch)
        if day is None or day > today or not litres:
            continue
        if first_order is not None and day < first_order:
            before.append(litres)
        else:
            years[day.year].append(litres)

    def figures(litres: List[float]) -> dict:
        return {"litres": round(sum(litres), 1), "batches": len(litres)}

    return {
        "by_year": [{"year": year, **figures(years[year])} for year in sorted(years)],
        "before_first_order": figures(before),
    }


# =============================================================================
# The same thing, bought again
# =============================================================================

@dataclass
class Line:
    """One line of an order that is a thing somebody bought."""

    name: str
    category: str
    quantity: float
    unit: Optional[str]
    ex_vat: Decimal
    gross: Decimal
    day: datetime
    order_key: tuple
    order_reference: Optional[str] = None
    supplier_id: Optional[int] = None
    supplier: Optional[str] = None
    product_id: Optional[int] = None


@dataclass
class _Order:
    line: Line
    amount: float = 0.0
    ex_vat: Decimal = field(default_factory=Decimal)
    gross: Decimal = field(default_factory=Decimal)


def _name_key(name: str) -> str:
    """The words and numbers of a name; "1,2 m" stays another size than "12 m"."""
    plain = unicodedata.normalize("NFKD", name.casefold())
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return " ".join(re.findall(r"[^\W_]+", plain))


def _shop(line: Line):
    """The shop of the line; a deleted one is known by its name (#344)."""
    return line.supplier_id if line.supplier_id is not None else line.supplier


def _measured(line: Line) -> Tuple[str, float]:
    """What the line is counted in, and how many of those: ("g", 5000.0)."""
    unit = base_unit(line.unit)
    if unit is not None:
        return unit, convert_units(line.quantity, line.unit, unit)
    if counts_packs(line.unit):
        return "pcs", line.quantity
    return normalize_unit(line.unit), line.quantity


def _per(unit: str, orders: Iterable[_Order]) -> Tuple[float, dict]:
    """How much one price is for, in ``unit`` and as it is written."""
    if unit not in ("g", "ml"):
        return 1, {"quantity": 1, "unit": unit}
    if max(order.amount for order in orders) >= _BY_THE_KILO:
        return 1000, {"quantity": 1, "unit": "kg" if unit == "g" else "l"}
    return 100, {"quantity": 100, "unit": unit}


def bought_again(lines: Iterable[Line]) -> List[dict]:
    """What was on two orders or more, with what it cost each time.

    The same thing is the same product, or the same name in the same shop.
    A name that is linked to one product takes its unlinked lines along. A
    pack and a kilo are never compared, and an order that has the thing twice
    is one price.
    """
    lines = [
        line for line in lines
        if line.category not in NOT_A_THING
        and line.quantity > 0 and line.gross > 0 and line.ex_vat > 0
        and _name_key(line.name)
    ]
    products: Dict[tuple, set] = defaultdict(set)
    for line in lines:
        if line.product_id is not None:
            products[_shop(line), _name_key(line.name)].add(line.product_id)

    things: Dict[tuple, Dict[tuple, _Order]] = defaultdict(dict)
    for line in sorted(lines, key=lambda each: each.day):
        named = (_shop(line), _name_key(line.name))
        product_id = line.product_id
        if product_id is None and len(products[named]) == 1:
            (product_id,) = products[named]
        unit, amount = _measured(line)
        thing = ("product", product_id) if product_id is not None else ("name", *named)
        order = things[(*thing, unit)].setdefault(line.order_key, _Order(line))
        order.amount += amount
        order.ex_vat += line.ex_vat
        order.gross += line.gross

    found = []
    for key, by_order in things.items():
        if len(by_order) < 2:
            continue
        orders = list(by_order.values())
        size, per = _per(key[-1], orders)
        latest = orders[-1].line
        found.append({
            "key": ":".join(str(part) for part in key),
            "name": latest.name,
            "category": latest.category,
            "product_id": key[1] if key[0] == "product" else None,
            "supplier": latest.supplier,
            "per": per,
            "orders": [
                {
                    "ordered_at": order.line.day.isoformat(),
                    "order_reference": order.line.order_reference,
                    "supplier_id": order.line.supplier_id,
                    "gross": _price(order.gross, order.amount, size),
                    "ex_vat": _price(order.ex_vat, order.amount, size),
                }
                for order in orders
            ],
        })
    found.sort(key=lambda thing: thing["orders"][-1]["ordered_at"], reverse=True)
    found.sort(key=lambda thing: -len(thing["orders"]))
    return found


def _price(cost: Decimal, amount: float, size: float) -> float:
    return round(float(cost) / amount * size, 4)
