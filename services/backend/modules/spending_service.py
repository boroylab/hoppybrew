"""What the hobby has cost: past orders from invoices, and the totals (#688).

Two things live here, both about money spent on orders:

``import_order``
    Records one past order, read off a supplier's invoice, as received
    shopping-list rows (``wanted_items``) -- one per invoice line, plus one for
    a refund -- **without** any stock transaction: what was bought in 2021 has
    long been brewed. It is idempotent on supplier + order reference.

``spending_summary``
    The totals the Spending page shows: all time, per year, per supplier, per
    country and per group of line categories, with and without VAT, in EUR.
    It reads every ordered, shipped or received row, so an order placed from
    the shopping list counts the same as an imported one. Each year has its
    own suppliers, countries and groups, and the trends (#202) are worked out
    in ``modules/spending_trends.py``.

How a row's money is read (the columns are explained on the model):

* without VAT: ``order_cost`` (EUR), as it always was;
* with VAT: ``order_cost_gross`` when stored, else
  ``order_cost * (1 + vat_rate)``, with a NULL rate being the old 20 %.

No rounding happens per row. A total is rounded once, at the end, so an old
order's total with VAT is the same number the Orders page always showed
(its ex-VAT sum times 1.2).

Session passed in, no FastAPI; refusals are ``StockLedgerError`` subclasses
mapped to statuses in ``api/endpoints/stock_ledger.py``.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import defaultdict
from datetime import date, datetime, time, timezone, tzinfo
from decimal import ROUND_HALF_UP, Decimal
from typing import Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlsplit

from sqlalchemy.orm import Session, joinedload

from Database.Models.stock_ledger import WantedItem
from Database.Models.Suppliers.supplier import ScrapingSupplier
from modules import spending_trends
from modules.partial_receipt import received_part
from modules.received_price import purchases_of, stock_cost
from modules.stock_ledger_service import (
    StockLedgerError,
    enrich_wanted_items,
    item_category_for_product,
)

# The rate a row with no ``vat_rate`` has: every row before 0091, and every
# row ordered from the shopping list before 2.1.1 (since then a row leaving
# the list gets the install's rate, ``modules/vat_setting.py``).
LEGACY_VAT_RATE = Decimal("0.20")

CENT = Decimal("0.01")

# What the largest amount each column holds is: NUMERIC(10, 2) for the EUR
# ones, NUMERIC(14, 2) for the amount in the invoice's currency.
_EUR_LIMIT = Decimal("99999999.99")
_ORIGINAL_LIMIT = Decimal("999999999999.99")

# A line that takes money off the order, whichever sign the invoice gave it.
_NEGATIVE_CATEGORIES = frozenset({"discount", "refund"})

# The statuses that are money spent: an order placed is paid for. A wanted
# row is not ordered yet; a cancelled one was not paid (or came back).
SPENT_STATUSES = ("ordered", "shipped", "received")

# Line category -> the group the Spending page totals it under.
CATEGORY_GROUPS = {
    "fermentable": "ingredients",
    "hop": "ingredients",
    "yeast": "ingredients",
    "misc": "ingredients",
    "equipment": "equipment",
    "packaging": "packaging",
    "shipping": "shipping_fees",
    "fee": "shipping_fees",
    "discount": "discounts",
    "refund": "discounts",
}
GROUP_LABELS = {
    "ingredients": "Ingredients",
    "equipment": "Equipment",
    "packaging": "Packaging",
    "shipping_fees": "Shipping and fees",
    "discounts": "Discounts and refunds",
    "other": "Other",
}


# =============================================================================
# Refusals
# =============================================================================

class OrderImportError(StockLedgerError):
    """An order the import refuses (422): nothing is written."""


class OrderTotalMismatch(OrderImportError):
    """The lines do not add up to the invoice total (422)."""


class OrderSupplierNotFound(StockLedgerError):
    """``supplier_id`` names no supplier (404)."""

    def __init__(self, supplier_id: int):
        super().__init__(f"Supplier {supplier_id} not found")


class OrderReplaceRefused(StockLedgerError):
    """``replace=true`` on an order whose rows put stock on the ledger (409)."""


# =============================================================================
# Money helpers
# =============================================================================

def _cents(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _dec(value) -> Optional[Decimal]:
    if value is None:
        return None
    return value if isinstance(value, Decimal) else Decimal(str(value))


def row_vat_rate(item: WantedItem) -> Decimal:
    """The row's VAT rate; NULL is the 20 % every row had before 0091."""
    rate = _dec(item.vat_rate)
    return LEGACY_VAT_RATE if rate is None else rate


def row_amounts(item: WantedItem) -> Optional[Tuple[Decimal, Decimal]]:
    """``(without VAT, with VAT)`` in EUR, unrounded; ``None`` with no cost.

    A discount or a refund is money back whichever sign it was typed with.
    """
    ex_vat = _dec(item.order_cost)
    gross = _dec(item.order_cost_gross)
    rate = row_vat_rate(item)
    if ex_vat is None and gross is None:
        return None
    if gross is None:
        gross = ex_vat * (1 + rate)
    if ex_vat is None:
        ex_vat = gross / (1 + rate)
    return _signed(item.category, ex_vat), _signed(item.category, gross)


# =============================================================================
# Suppliers
# =============================================================================

def _fold(text: Optional[str]) -> str:
    """Lower case, no accents, letters and digits only: "Example Homebrew Shop"
    is "examplehomebrewshop", "Chmeľ & Slad" is "chmelslad", "shop.example"
    is "shopexample"."""
    if not text:
        return ""
    plain = unicodedata.normalize("NFKD", text)
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return re.sub(r"[^0-9a-z]", "", plain.lower())


def _domain(text: Optional[str]) -> str:
    """The host of a URL or a bare domain, without ``www.``; '' if none."""
    if not text:
        return ""
    text = text.strip().lower()
    if "." not in text or " " in text:
        return ""
    host = urlsplit(text if "//" in text else f"//{text}").hostname or ""
    return host[4:] if host.startswith("www.") else host


def _domain_name(host: str) -> str:
    """The part of a domain before its top-level suffix, folded: "shopexample"
    for shop.example.com."""
    return _fold(host.rsplit(".", 1)[0]) if "." in host else ""


def find_supplier(
    db: Session, name: Optional[str], website: Optional[str]
) -> Optional[ScrapingSupplier]:
    """An existing supplier the invoice's name or website means, or ``None``.

    In this order: the same website domain; the same name with case, spaces,
    punctuation and accents ignored; a name that is the existing supplier's
    domain without its suffix ("Brew Shop" for brewshop.example).
    """
    suppliers = db.query(ScrapingSupplier).order_by(ScrapingSupplier.id).all()
    wanted_domain = _domain(website) or _domain(name)
    if wanted_domain:
        for supplier in suppliers:
            if _domain(supplier.website_url) == wanted_domain:
                return supplier
    folded = _fold(name)
    if folded:
        for supplier in suppliers:
            if _fold(supplier.name) == folded:
                return supplier
        for supplier in suppliers:
            if _domain_name(_domain(supplier.website_url)) == folded:
                return supplier
    return None


def _resolve_supplier(db: Session, order) -> Tuple[ScrapingSupplier, bool]:
    """The order's supplier and whether it was made here (not committed)."""
    if order.supplier_id is not None:
        supplier = db.get(ScrapingSupplier, order.supplier_id)
        if supplier is None:
            raise OrderSupplierNotFound(order.supplier_id)
        return supplier, False

    supplier = find_supplier(db, order.supplier, order.supplier_website)
    if supplier is not None:
        return supplier, False

    if not order.country:
        raise OrderImportError(
            f"No supplier matches '{order.supplier}'. Give its supplier_id, or "
            "its country (and website) to add it as a new supplier."
        )
    supplier = ScrapingSupplier(
        name=order.supplier.strip(),
        website_url=(order.supplier_website or "").strip(),
        country_code=order.country,
        currency=order.currency,
        # Nothing to scrape: no scraper is set up for it.
        is_active=False,
        notes="Added by the order import (#688).",
    )
    db.add(supplier)
    db.flush()
    return supplier, True


# =============================================================================
# Import
# =============================================================================

def _moment(value) -> Optional[datetime]:
    """A date from the invoice as a timestamp: noon UTC, so the day is the
    same day in any European time zone."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, date):
        return datetime.combine(value, time(12, 0), tzinfo=timezone.utc)
    return value


# Characters an order reference cannot have: the invoice files are attached
# at ``/inventory/orders/{ref}/attachments``, and a '/' in the reference made
# that a 404 (#699). Each becomes '-', so "2021/0042" is stored "2021-0042".
_UNSAFE_REFERENCE = re.compile(r"[/\\?#%]")


def _order_reference(order) -> Tuple[str, Optional[str]]:
    """The reference the rows are stored under, and the one printed on the
    invoice when it had to be changed (else ``None``)."""
    printed = (order.order_ref or "").strip() or order.invoice_refs[0].strip()
    stored = _UNSAFE_REFERENCE.sub("-", printed)
    return stored, (printed if stored != printed else None)


def _signed(category: Optional[str], amount: Decimal) -> Decimal:
    return -abs(amount) if category in _NEGATIVE_CATEGORIES else amount


def _planned_lines(order) -> List[dict]:
    """Each line's money, worked out and checked before anything is written.

    ``gross`` is in the order's currency with VAT; ``eur`` the same in EUR,
    the rounding left over from the conversion going to the largest line so
    the lines add up to ``total_eur`` exactly; ``ex_vat`` is ``eur`` without
    the line's VAT.
    """
    planned = []
    for line in order.lines:
        rate = line.vat_rate if line.vat_rate is not None else order.vat_rate
        amount = _dec(line.line_total)
        gross = amount if order.prices_include_vat else _cents(amount * (1 + rate))
        planned.append({"line": line, "rate": rate, "gross": _signed(line.category, gross)})

    lines_gross = sum((p["gross"] for p in planned), Decimal(0))
    total_gross = _dec(order.total_gross)
    tolerance = (
        _dec(order.total_tolerance)
        if order.total_tolerance is not None
        else CENT * max(2, len(planned))
    )
    difference = lines_gross - total_gross
    if abs(difference) > tolerance:
        raise OrderTotalMismatch(
            f"The lines add up to {lines_gross} {order.currency} with VAT, the "
            f"invoice total is {total_gross} ({difference:+} {order.currency}, "
            f"more than the {tolerance} allowed). Nothing was stored. Check the "
            "lines, or add the missing amount as a fee, shipping or discount line."
        )

    total_eur = _dec(order.total_eur)
    if order.currency == "EUR":
        if total_eur is not None and total_eur != total_gross:
            raise OrderImportError(
                f"An order in EUR has one total: total_eur {total_eur} is not "
                f"total_gross {total_gross}."
            )
        total_eur = total_gross
    if total_gross == 0:
        raise OrderImportError("The invoice total is 0: nothing to record.")
    rate_to_eur = total_eur / total_gross

    for p in planned:
        p["eur"] = _cents(p["gross"] * rate_to_eur)
    leftover = total_eur - sum((p["eur"] for p in planned), Decimal(0))
    if leftover:
        largest = max(planned, key=lambda p: abs(p["eur"]))
        largest["eur"] += leftover

    if order.status == "refunded":
        refund = _dec(order.refund_amount)
        if abs(refund) > abs(total_gross):
            raise OrderImportError(
                f"The refund ({abs(refund)}) is more than the order ({total_gross})."
            )
        planned.append({
            "line": None,
            "rate": _refund_rate(order, planned),
            "gross": -abs(refund),
            "eur": -_cents(abs(refund) * rate_to_eur),
        })

    for p in planned:
        p["ex_vat"] = _cents(p["eur"] / (1 + p["rate"]))
        if abs(p["eur"]) > _EUR_LIMIT or abs(p["gross"]) > _ORIGINAL_LIMIT:
            raise OrderImportError("An amount is too large to store.")
    return planned


def _refund_rate(order, planned: List[dict]) -> Decimal:
    """The refund's VAT rate: as given, else the order's, else the lines'
    average (what their VAT comes to over what they cost without it)."""
    if order.refund_vat_rate is not None:
        return order.refund_vat_rate
    if order.vat_rate is not None:
        return order.vat_rate
    gross = sum((p["gross"] for p in planned), Decimal(0))
    ex_vat = sum((p["gross"] / (1 + p["rate"]) for p in planned), Decimal(0))
    if not ex_vat:
        return Decimal(0)
    return (gross / ex_vat - 1).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _notes(order, line, printed: Optional[str] = None) -> Optional[str]:
    parts = []
    if line is not None and line.name_en and line.name_en.strip() != line.name.strip():
        parts.append(f"EN: {line.name_en.strip()}")
    if printed:
        parts.append(f"Order reference on the invoice: {printed}")
    if order.invoice_refs:
        parts.append("Invoice: " + ", ".join(r.strip() for r in order.invoice_refs))
    if order.notes and order.notes.strip():
        parts.append(order.notes.strip())
    return "\n".join(parts) or None


def _answer(rows: Iterable[WantedItem]) -> List[dict]:
    from Database.Schemas.stock_ledger import WantedItemResponse

    return [
        WantedItemResponse.model_validate(data).model_dump(mode="json")
        for data in enrich_wanted_items(rows)
    ]


def _order_totals(rows: Iterable[WantedItem]) -> dict:
    ex_vat = gross = Decimal(0)
    original = Decimal(0)
    currency = "EUR"
    all_say = True
    for row in rows:
        amounts = row_amounts(row)
        if amounts:
            ex_vat += amounts[0]
            gross += amounts[1]
        if row.original_cost_gross is not None:
            original += _signed(row.category, _dec(row.original_cost_gross))
            currency = row.currency
        elif amounts and amounts[1]:
            all_say = False
    totals = {"gross_eur": float(_cents(gross)), "ex_vat_eur": float(_cents(ex_vat))}
    # Not a total when a price was corrected in EUR since (#409).
    if currency != "EUR" and all_say:
        totals["currency"] = currency
        totals["gross_original"] = float(_cents(original))
    return totals


def _existing_rows(db: Session, supplier_id: int, reference: str) -> List[WantedItem]:
    return (
        db.query(WantedItem)
        .filter(
            WantedItem.ordered_from_supplier_id == supplier_id,
            WantedItem.order_reference == reference,
        )
        .order_by(WantedItem.id)
        .all()
    )


def import_order(db: Session, order, replace: bool = False) -> dict:
    """Record one past order as received rows, without stock (#688).

    ``order`` is an ``OrderImport``. Everything is checked before anything is
    written, and the write is one commit.

    The same supplier + order reference again answers with the rows already
    stored (``created`` false) and changes nothing -- unless ``replace``,
    which deletes them and stores the order as sent. ``replace`` is refused
    (``OrderReplaceRefused``) when one of those rows was received into stock
    through the shopping list: its purchase is on the ledger.

    A refusal rolls back whatever was staged (a supplier just made).
    """
    try:
        return _import_order(db, order, replace)
    except StockLedgerError:
        db.rollback()
        raise


def _import_order(db: Session, order, replace: bool) -> dict:
    supplier, supplier_created = _resolve_supplier(db, order)
    reference, printed = _order_reference(order)
    warnings: List[str] = []
    if printed:
        warnings.append(
            f"The reference {printed} is stored as {reference}: a '/' (or "
            "'\\', '?', '#', '%') cannot be in the address its invoice files "
            "are attached at."
        )

    existing = [] if supplier_created else _existing_rows(db, supplier.id, reference)
    if existing and not replace:
        return {
            "created": False,
            "replaced": False,
            "order_reference": reference,
            "supplier_id": supplier.id,
            "supplier_name": supplier.name,
            "supplier_created": False,
            "totals": _order_totals(existing),
            "warnings": warnings + [
                "This order is already recorded; nothing was changed. "
                "Send replace=true to store it again as sent."
            ],
            "items": _answer(existing),
        }

    planned = _planned_lines(order)

    if existing:
        stocked = [row.id for row in existing if row.received_transactions]
        if stocked:
            raise OrderReplaceRefused(
                f"Order {reference} was received into stock through the shopping "
                f"list (rows {', '.join(map(str, stocked))}); replacing it would "
                "leave those purchases on the stock ledger without their order. "
                "Nothing was changed."
            )
        for row in existing:
            db.delete(row)
        db.flush()

    others = (
        db.query(WantedItem.id)
        .filter(
            WantedItem.order_reference == reference,
            (WantedItem.ordered_from_supplier_id != supplier.id)
            | WantedItem.ordered_from_supplier_id.is_(None),
        )
        .first()
    )
    if others:
        warnings.append(
            f"Another supplier's order also has the reference {reference}. The "
            "Orders page lists them as two orders (#701), but attachments are "
            "filed by reference, so both show the same files."
        )

    ordered_at = _moment(order.ordered_at)
    received_at = _moment(order.delivered_at) or ordered_at
    received = order.status in ("received", "refunded")
    status = "received" if received else "cancelled"

    rows = []
    for p in planned:
        line = p["line"]
        if line is None:
            name, category, quantity, unit = "Refund", "refund", 1.0, None
            price_notes = None
        else:
            name, category = line.name.strip(), line.category
            quantity, unit = line.quantity, line.unit
            price_notes = (
                f"Unit price {line.unit_price} {order.currency}"
                if line.unit_price is not None
                else None
            )
        row = WantedItem(
            custom_name=name[:255],
            category=category,
            quantity=quantity,
            unit=unit,
            priority="normal",
            reason="Imported from an invoice",
            price_notes=price_notes,
            status=status,
            ordered_at=ordered_at,
            ordered_from_supplier_id=supplier.id,
            order_reference=reference,
            order_cost=p["ex_vat"],
            order_cost_gross=p["eur"],
            vat_rate=p["rate"],
            currency=order.currency,
            original_cost_gross=None if order.currency == "EUR" else p["gross"],
            received_at=received_at if received else None,
            received_quantity=quantity if received else None,
            received_unit=unit if received else None,
            notes=_notes(order, line, printed),
        )
        db.add(row)
        rows.append(row)

    db.commit()
    for row in rows:
        db.refresh(row)
    if not received:
        warnings.append("Stored as cancelled: it does not count as spending.")
    return {
        "created": True,
        "replaced": bool(existing),
        "order_reference": reference,
        "supplier_id": supplier.id,
        "supplier_name": supplier.name,
        "supplier_created": supplier_created,
        "totals": _order_totals(rows),
        "warnings": warnings,
        "items": _answer(rows),
    }


# =============================================================================
# Summary
# =============================================================================

def _row_category(item: WantedItem) -> Optional[str]:
    if item.category:
        return item.category
    if item.product is not None:
        return item_category_for_product(item.product.category)
    if item.stock_item is not None:
        return item.stock_item.category
    return None


def _row_day(item: WantedItem, zone: Optional[tzinfo] = None) -> Optional[datetime]:
    """When it was ordered, on the brewer's calendar.

    A day without a time is stored as midnight UTC and is that day everywhere,
    as the Orders page shows it (#443).
    """
    day = item.ordered_at or item.received_at or item.created_at
    if day is None:
        return None
    day = day if day.tzinfo else day.replace(tzinfo=timezone.utc)
    if zone is None or day.astimezone(timezone.utc).time() == time.min:
        return day
    return day.astimezone(zone)


def _shop_key(item: WantedItem):
    """Which shop the row was ordered from; a deleted one by its name (#344)."""
    if item.ordered_from_supplier_id is None and item.gone_supplier_name:
        return f"gone:{item.gone_supplier_name}"
    return item.ordered_from_supplier_id


class _Bucket:
    __slots__ = ("gross", "ex_vat", "orders", "lines")

    def __init__(self):
        self.gross = Decimal(0)
        self.ex_vat = Decimal(0)
        self.orders = set()
        self.lines = 0

    def add(self, ex_vat: Decimal, gross: Decimal, order_key) -> None:
        self.gross += gross
        self.ex_vat += ex_vat
        self.orders.add(order_key)
        self.lines += 1

    def figures(self) -> dict:
        gross, ex_vat = _cents(self.gross), _cents(self.ex_vat)
        return {
            "gross": float(gross),
            "ex_vat": float(ex_vat),
            "vat": float(gross - ex_vat),
            "orders": len(self.orders),
            "lines": self.lines,
        }


class _Totals:
    """Everything, or one year: the sum, and the same money split three ways."""

    def __init__(self):
        self.all = _Bucket()
        self.suppliers: Dict[object, _Bucket] = defaultdict(_Bucket)
        self.countries: Dict[str, _Bucket] = defaultdict(_Bucket)
        self.groups: Dict[str, _Bucket] = defaultdict(_Bucket)

    def add(self, shop, country: Optional[str], group: str, *money) -> None:
        self.all.add(*money)
        self.suppliers[shop].add(*money)
        self.countries[country or "Unknown"].add(*money)
        self.groups[group].add(*money)

    def split(self, supplier_info: Dict[object, dict]) -> dict:
        return {
            "by_supplier": _by_gross(
                self.suppliers,
                lambda key: {"key": str(key) if key else "none", **supplier_info[key]},
            ),
            "by_country": _by_gross(self.countries, lambda key: {"key": key, "label": key}),
            "by_group": _by_gross(
                self.groups, lambda key: {"key": key, "label": GROUP_LABELS[key]}
            ),
        }


def _by_gross(buckets: dict, describe) -> List[dict]:
    out = [{**describe(key), **bucket.figures()} for key, bucket in buckets.items()]
    return sorted(out, key=lambda entry: -entry["gross"])


def _amount_paid_for(item: WantedItem, gross: Decimal, purchases) -> Optional[float]:
    """How much of the row, in its ``unit``, its cost is for (#345).

    The rest of a part delivery was not charged, and the cost went down, or it
    was, and the cost stayed: the row does not say which. The price the stock
    was given does. 200 of 500 g that cost the stock 12.00 make 30.00 the price
    of all, and 12.00 the price of what came. ``None`` when nothing tells.
    """
    ordered = float(item.quantity or 0)
    if item.status != "received" or not item.received_quantity or not item.received_unit or gross <= 0:
        return ordered
    part = received_part(item, item.received_quantity, item.received_unit)
    if part is None:
        return ordered
    arrived = stock_cost(purchases)
    if not arrived or arrived < 0:
        return None
    off = math.log(float(gross / arrived))
    return ordered * part if abs(off) <= abs(off + math.log(part)) else ordered


def _bought_line(
    item: WantedItem, category: str, amounts, day, purchases
) -> Optional[spending_trends.Line]:
    """The row as one line of the price trends; ``None`` without a name, a day
    or an amount the price is for."""
    name = (
        item.custom_name
        or (item.product.name if item.product else None)
        or (item.stock_item.name if item.stock_item else None)
    )
    quantity = _amount_paid_for(item, amounts[1], purchases)
    if not name or day is None or quantity is None:
        return None
    supplier = item.ordered_from_supplier
    return spending_trends.Line(
        name=name,
        category=category,
        quantity=quantity,
        unit=item.unit,
        ex_vat=amounts[0],
        gross=amounts[1],
        day=day,
        # Lines of one order that has no number were ordered at one time.
        order_key=(_shop_key(item), item.order_reference or day),
        order_reference=item.order_reference,
        supplier_id=item.ordered_from_supplier_id,
        supplier=supplier.name if supplier else item.gone_supplier_name,
        product_id=item.product_id,
    )


def spending_summary(
    db: Session, today: Optional[date] = None, zone: Optional[tzinfo] = None
) -> dict:
    """What was spent on orders, in EUR, with and without VAT (#688).

    Every ordered, shipped or received row with a cost counts, whether it
    came from the shopping list or from an imported invoice. ``pending`` is
    the part not received yet. A row with no cost at all is counted in
    ``uncosted_lines`` so the page can say the totals miss something.

    ``today`` and ``zone`` are the brewer's: a year is one of their calendar
    (#383), as it is for the litres brewed.
    """
    rows = (
        db.query(WantedItem)
        .options(
            joinedload(WantedItem.ordered_from_supplier),
            joinedload(WantedItem.product),
            joinedload(WantedItem.stock_item),
        )
        .filter(WantedItem.status.in_(SPENT_STATUSES))
        .order_by(WantedItem.id)
        .all()
    )

    purchases = purchases_of(db, [
        item.id for item in rows if item.status == "received" and item.received_quantity != item.quantity
    ])

    total, pending = _Totals(), _Bucket()
    years: Dict[str, _Totals] = defaultdict(_Totals)
    supplier_info: Dict[object, dict] = {}
    categories: Dict[str, _Bucket] = defaultdict(_Bucket)
    uncosted = 0
    days: List[datetime] = []
    bought: List[spending_trends.Line] = []

    for item in rows:
        amounts = row_amounts(item)
        if amounts is None:
            uncosted += 1
            continue
        supplier = item.ordered_from_supplier
        shop = _shop_key(item) if supplier or item.gone_supplier_name else None
        country = supplier.country_code if supplier else item.gone_supplier_country
        order_key = (
            (_shop_key(item), item.order_reference)
            if item.order_reference
            else ("row", item.id)
        )
        money = (*amounts, order_key)
        day = _row_day(item, zone)
        if day is not None:
            days.append(day)
        category = _row_category(item) or "other"
        group = CATEGORY_GROUPS.get(category, "other")

        total.add(shop, country, group, *money)
        years[str(day.year) if day else "Unknown"].add(shop, country, group, *money)
        if item.status != "received":
            pending.add(*money)
        categories[category].add(*money)
        if shop not in supplier_info:
            supplier_info[shop] = {
                "supplier_id": supplier.id if supplier else None,
                "label": supplier.name if supplier else item.gone_supplier_name or "No supplier",
                "country": country,
            }
        line = _bought_line(item, category, amounts, day, purchases.get(item.id, []))
        if line is not None:
            bought.append(line)

    first = min(days) if days else None
    return {
        "currency": "EUR",
        "all_time": total.all.figures(),
        "pending": pending.figures(),
        "uncosted_lines": uncosted,
        "first_ordered_at": first.isoformat() if first else None,
        "last_ordered_at": max(days).isoformat() if days else None,
        "by_year": [
            {"key": key, "label": key, **year.all.figures(), **year.split(supplier_info)}
            for key, year in sorted(years.items())
        ],
        **total.split(supplier_info),
        "by_category": _by_gross(categories, lambda key: {"key": key, "label": key}),
        "brewed": spending_trends.litres_brewed(
            db,
            first.date() if first else None,
            today or datetime.now(timezone.utc).date(),
            zone,
        ),
        "bought_again": spending_trends.bought_again(bought),
    }
