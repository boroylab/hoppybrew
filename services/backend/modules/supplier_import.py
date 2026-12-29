"""Shared upsert logic for supplier product imports.

Both ``/suppliers/{id}/import-csv`` and ``/suppliers/{id}/import-json`` parse
their own format into a list of normalized row dicts and then delegate here, so
the two paths can no longer drift. They previously did: only the CSV path
reconciled VAT-inclusive/exclusive price pairs, so importing the same data as
CSV vs JSON produced different stored prices (#306).

The newest file counts. Two prices of one product are taken for the same price
with and without VAT only when both are in this file; against the price stored
earlier, 9.00 after 10.00 is a lower price, not one without VAT (#270).

A normalized row is a plain dict with keys:
    name, url, sku, price (float|None), currency, category, image_url,
    manufacturer, extra_data (dict|None), in_stock (bool), stock_quantity,
    unread_price (text that is no price, reported with its row)
Format-specific parsing (CSV string prices, JSON typed values, currency
normalization) stays in each endpoint; everything below is shared.
"""

from decimal import Decimal

import Database.Models.Suppliers as supplier_models
from Database.timestamps import utc_now
from logger_config import get_logger
from modules.catalogue.service import regroup
from modules.product_taxonomy_service import apply_taxonomy
from modules.supplier_catalogue_service import reprice

logger = get_logger(__name__)

# The widths of ``supplier_products``: one text too long for its column took
# the whole file down with it on PostgreSQL.
_WIDTH = {
    column.name: column.type.length
    for column in supplier_models.SupplierProduct.__table__.columns
    if getattr(column.type, "length", None)
}
# NUMERIC(10, 2).
_HIGHEST_PRICE = 99999999.99


class RowRefused(Exception):
    """A row that is not imported, and why."""


# Two prices are treated as VAT incl/excl variants of the same price when their
# ratio falls within common VAT bands.
_VAT_MIN_RATIO = 0.05
_VAT_MAX_RATIO = 0.25


def looks_like_vat_pair(a: float, b: float) -> bool:
    if a <= 0 or b <= 0:
        return False
    hi = max(a, b)
    lo = min(a, b)
    ratio = (hi / lo) - 1.0
    return _VAT_MIN_RATIO <= ratio <= _VAT_MAX_RATIO


def _same_name(a, b) -> bool:
    return " ".join((a or "").split()).casefold() == " ".join((b or "").split()).casefold()


def _at_address(db, supplier_id, url, name, only_without_id=False):
    """The shop's product at ``url``. A shop can sell several sizes from one
    page; then the name says which."""
    SP = supplier_models.SupplierProduct
    query = db.query(SP).filter(SP.supplier_id == supplier_id, SP.product_url == url)
    if only_without_id:
        query = query.filter(SP.external_product_id.is_(None))
    found = query.order_by(SP.id).all()
    named = [product for product in found if _same_name(product.name, name)]
    if only_without_id or len(named) == 1:
        return named[0] if named else None
    if len(found) > 1:
        raise RowRefused(f"\"{name}\" is one of several products with this url. Give it its sku.")
    return found[0] if found else None


def _lookup_existing(db, supplier_id, lookup_key, name, url, cache):
    existing = cache.get(lookup_key)
    if existing:
        return existing
    kind, value = lookup_key
    if kind == "sku":
        SP = supplier_models.SupplierProduct
        existing = db.query(SP).filter(SP.supplier_id == supplier_id, SP.external_product_id == value).first()
        # Imported before without its sku: the same product, not a second one.
        if not existing:
            existing = _at_address(db, supplier_id, url, name, only_without_id=True)
    else:
        existing = _at_address(db, supplier_id, value, name)
    if existing:
        cache[lookup_key] = existing
    return existing


def _fitting(fields) -> dict:
    """``fields`` as wide as the columns: what is only shown is cut, what
    finds the product again has to fit."""
    fitting = dict(fields)
    for field in ("name", "manufacturer", "category"):
        fitting[field] = (fields.get(field) or "")[:_WIDTH[field]]
    if len(fields.get("image_url") or "") > _WIDTH["image_url"]:
        fitting["image_url"] = None
    for field, column in (("url", "product_url"), ("sku", "external_product_id")):
        if len(fields.get(field) or "") > _WIDTH[column]:
            raise RowRefused(f"The {field} of \"{fitting['name']}\" is longer than {_WIDTH[column]} characters")
    if fields.get("price") is not None and not 0 <= fields["price"] <= _HIGHEST_PRICE:
        fitting.update(price=None, unread_price=str(fields["price"]))
    return fitting


def upsert_product(db, supplier_id, fields, cache) -> str:
    """Create or update one SupplierProduct from a normalized ``fields`` dict.

    Returns ``"created"`` or ``"updated"``. The caller is expected to have
    already validated that name and url are present.
    """
    name = fields["name"]
    url = fields["url"]
    sku = fields.get("sku") or ""

    # Prefer the stable key: SKU/external id > URL.
    lookup_key = ("sku", sku) if sku else ("url", url)
    existing = _lookup_existing(db, supplier_id, lookup_key, name, url, cache)
    # What this file called the products it already had.
    names_here = cache.setdefault("names", {})
    if existing and not _same_name(names_here.get(id(existing), name), name):
        raise RowRefused(
            f"\"{name}\" has the same sku or url as \"{names_here[id(existing)]}\" above. "
            "Give each its own sku."
        )
    price = fields.get("price")

    product_data = {
        "supplier_id": supplier_id,
        "name": name,
        "category": fields.get("category") or None,
        "price": price,
        "currency": fields.get("currency") or "EUR",
        "product_url": url,
        "image_url": fields.get("image_url") or None,
        "manufacturer": fields.get("manufacturer") or None,
        "external_product_id": sku or None,
        # ``{}``, never ``None``: the column is JSON, so ``None`` was stored as
        # a JSON null that ``GET /supplier-products`` could not read (#591).
        "product_data": fields.get("extra_data") or {},
        "in_stock": fields.get("in_stock", True),
        "last_seen_at": utc_now(),
    }
    if fields.get("stock_quantity") is not None:
        product_data["stock_quantity"] = fields["stock_quantity"]

    if not existing:
        product_data["first_seen_at"] = utc_now()
        db_product = supplier_models.SupplierProduct(**product_data)
        apply_taxonomy(db_product)
        db.add(db_product)
        # Make the new row visible to later lookups this request (SessionLocal
        # uses autoflush=False).
        db.flush()
        cache[lookup_key] = db_product
        if sku:
            cache[("sku", sku)] = db_product
        if url:
            cache[("url", url)] = db_product
        names_here[id(db_product)] = name
        cache.setdefault("prices_before", {})[id(db_product)] = (db_product, None, None)
        if price is not None:
            cache.setdefault("priced", set()).add(id(db_product))
        return "created"

    # --- update existing ---
    names_here[id(existing)] = name
    cache.setdefault("prices_before", {}).setdefault(
        id(existing), (existing, existing.price, existing.currency))
    # It is in the shop's list, so the shop sells it (again).
    existing.disappeared_at = None
    if price is None:
        # The price it keeps is in the currency it was in.
        product_data.pop("currency")
    incoming_product_data = product_data.pop("product_data", None)

    # Reconcile a VAT-inclusive/exclusive price pair: keep the higher (incl) as
    # the canonical price, record both under product_data.pricing, and don't let
    # the generic setattr loop below overwrite it.
    priced_here = cache.setdefault("priced", set())
    if price is not None and existing.price is not None:
        existing_price = float(existing.price)
        if id(existing) not in priced_here:
            # The pair an earlier file had says nothing about this price.
            data = dict(existing.product_data or {}) if isinstance(existing.product_data, dict) else {}
            if data.pop("pricing", None) is not None:
                existing.product_data = data
        elif existing.currency == product_data.get("currency") and looks_like_vat_pair(existing_price, float(price)):
            hi = max(existing_price, float(price))
            lo = min(existing_price, float(price))
            existing.price = hi
            data = dict(existing.product_data) if isinstance(existing.product_data, dict) else {}
            data["pricing"] = {
                **(data.get("pricing") or {}),
                "vat_included": hi,
                "vat_excluded": lo,
                "vat_rate_guess": round((hi / lo) - 1.0, 4),
            }
            existing.product_data = data
            product_data["price"] = None
    if price is not None:
        priced_here.add(id(existing))

    for key, value in product_data.items():
        if value is not None:
            setattr(existing, key, value)
    reprice(existing)

    if isinstance(incoming_product_data, dict) and incoming_product_data:
        current = existing.product_data or {}
        if not isinstance(current, dict):
            current = {}
        merged = dict(current)
        for k, v in incoming_product_data.items():
            if (
                k == "pricing"
                and isinstance(v, dict)
                and isinstance(merged.get(k), dict)
            ):
                merged[k] = {**merged[k], **v}
            else:
                merged[k] = v
        existing.product_data = merged
    elif existing.product_data is None:
        # A row an earlier import left as JSON null is mended on re-import.
        existing.product_data = {}
    apply_taxonomy(existing)

    return "updated"


def _record_price_changes(db, prices_before) -> None:
    """A price-history row for each product this file gave another price, as a
    scrape and a price typed in write one."""
    for product, price, currency in prices_before.values():
        if product.price is None:
            continue
        now = Decimal(str(product.price)).quantize(Decimal("0.01"))
        if price is not None and (Decimal(str(price)), currency) == (now, product.currency):
            continue
        was, is_now = price, now
        if currency != product.currency:
            was, is_now = f"{price} {currency}", f"{now} {product.currency}"
        db.add(supplier_models.ProductPriceHistory(
            product_id=product.id, price=now, currency=product.currency, recorded_at=utc_now(), source="import",
            note="First price from an import" if price is None else f"Price changed from {was} to {is_now}",
        ))


def _begin(db) -> None:
    """SQLite opens no transaction for a savepoint: each row was saved for good
    before the last one was read."""
    connection = db.connection()
    if connection.dialect.name == "sqlite" and not connection.connection.dbapi_connection.in_transaction:
        connection.exec_driver_sql("BEGIN")


def import_products(db, supplier_id, rows, start=1):
    """Upsert an iterable of normalized rows.

    Each item is a ``fields`` dict, or ``None`` for a row that couldn't be
    parsed into an object. Returns ``(imported, updated, errors)``. Per-row
    failures are collected into ``errors``, with the product's name, rather than
    aborting the import: a spreadsheet counts the empty lines, the reader does not. Each
    row has its own savepoint, so one the database refuses takes no other along.
    """
    imported = 0
    updated = 0
    errors = []
    cache = {}
    _begin(db)
    for i, fields in enumerate(rows, start=start):
        try:
            if fields is None:
                errors.append(f"Row {i}: Not an object")
                continue
            if not fields.get("name"):
                errors.append(f"Row {i}: Missing product name")
                continue
            if not fields.get("url"):
                errors.append(f"Row {i}: \"{fields['name'][:_WIDTH['name']]}\" has no url")
                continue
            fields = _fitting(fields)
            with db.begin_nested():
                result = upsert_product(db, supplier_id, fields, cache)
            if result == "created":
                imported += 1
            else:
                updated += 1
            if fields.get("unread_price"):
                errors.append(
                    f"Row {i}: Could not read the price \"{fields['unread_price']}\" of \"{fields['name']}\"")
        except RowRefused as e:
            errors.append(f"Row {i}: {e}")
        except Exception as e:
            logger.warning("Import row %s for supplier %s was not saved: %s", i, supplier_id, e)
            errors.append(f"Row {i}: \"{fields['name']}\" could not be saved")
    _record_price_changes(db, cache.get("prices_before", {}))
    if imported or updated:
        regroup(db)
    return imported, updated, errors
