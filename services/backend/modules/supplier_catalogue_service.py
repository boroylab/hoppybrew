"""Writing a scraped catalogue into ``supplier_products`` (#690).

``CatalogueSync`` takes the products one catalogue scraper yields for one
supplier and keeps the table in step with the shop:

* **No duplicates.** A product is found again by the shop's id for it
  (``external_product_id``), else by its shop SKU (the old catalogue import
  stored SKUs there), else by its product URL -- compared without scheme,
  ``www.``, query or trailing slash, so rows from an earlier import
  are updated rather than doubled. A row found by URL or SKU is given the
  scraper's id, so the next run finds it directly. A product on two pages of
  the shop is written once.
* **A number shared by sizes** ("Citra 100 g" and "Citra 1 kg", both CITRA)
  names one product; the others are kept without it, by their address, with
  the number in ``product_data["shared_number"]``.
* **One at a time.** Each product has its own savepoint: one that cannot be
  saved takes no other along, and the counts are of what was saved.
* **Price history.** A new product with a price gets its first
  ``product_price_history`` row; a changed price gets another
  (``source="scraper"``). An unchanged price writes nothing.
* **Availability** follows the shop. A shop that does not say leaves it
  as it was.
* **Gone, not deleted.** After a complete run, the supplier's products the
  run did not see get ``disappeared_at`` and ``in_stock = False``; a product
  that comes back is listed again (``disappeared_at`` cleared). An incomplete
  run (a quick scrape, a failed listing page) marks nothing, and nor does a
  run that saw fewer than half the products listed before -- that is a
  broken shop or scraper, not a closing-down sale.
* Hand-made decisions stay: a product the brewer reviewed keeps the category
  they gave it.
* **Our categories and tags** (#711) are worked out again for every product
  written, from its name, shop category path and coarse category.

No FastAPI here; the session is passed in and committed in batches.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple
from urllib.parse import unquote, urlparse

from sqlalchemy import inspect
from sqlalchemy.orm import Session

import Database.Models.Suppliers as supplier_models
from Database.timestamps import utc_now
from logger_config import get_logger
from modules.product_taxonomy_service import apply_taxonomy
from modules.wanted_item_cost import base_unit, convert_units, counts_packs, normalize_unit

logger = get_logger(__name__)

COMMIT_EVERY = 100
# A complete run that sees less than this share of the products listed
# before does not mark the rest gone.
MIN_SEEN_SHARE_TO_MARK_GONE = 0.5

# Column widths (supplier_products).
_WIDTH = {
    "name": 500,
    "manufacturer": 255,
    "category": 100,
    "package_size": 50,
    "package_unit": 20,
    "image_url": 1000,
    "product_url": 1000,
    "external_product_id": 255,
    "ebc_color": 20,
}


def normalize_url(url: Optional[str]) -> str:
    """``shop.example.com/pale-malt`` for ``https://www.shop.example.com/pale-malt/?x=1``."""
    if not url:
        return ""
    parsed = urlparse(url.strip())
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = unquote(parsed.path or "").rstrip("/").lower()
    return f"{host}{path}"


def _cut(value: Optional[str], field: str) -> Optional[str]:
    if value is None:
        return None
    text = str(value)
    return text[: _WIDTH[field]] if len(text) > _WIDTH[field] else text


def _name(value: Any) -> str:
    return " ".join(str(value or "").split()).casefold()


def _other_size(row, item: Dict[str, Any]) -> bool:
    size = item.get("package_size_value")
    if size is None or row.package_size_value is None:
        return False
    return Decimal(str(size)) != Decimal(str(row.package_size_value)) or bool(
        item.get("package_unit") and row.package_unit and item["package_unit"] != row.package_unit
    )


def _same_listing(row, item: Dict[str, Any]) -> bool:
    """Whether ``item`` is what this run has already written to ``row``: the
    same product on a second page of the shop, not another one."""
    if _name(row.name) != _name(_cut(item.get("name"), "name")) or _other_size(row, item):
        return False
    if normalize_url(row.product_url) == normalize_url(item.get("url")):
        return True
    price = _price(item.get("price"))
    return price is None or row.price is None or _price(row.price) == price


def _price(value: Any) -> Optional[Decimal]:
    if value is None:
        return None
    return Decimal(str(value)).quantize(Decimal("0.01"))


class CatalogueSync:
    """Upsert one supplier's scraped products; then mark the missing ones."""

    def __init__(self, db: Session, supplier_id: int, *, now=None):
        self.db = db
        self.supplier_id = supplier_id
        self.now = now or utc_now()
        self.seen_ids: Set[int] = set()
        # The external ids of the rows this run has already written.
        self._claimed: Set[str] = set()
        self.created = 0
        self.updated = 0
        self.unchanged = 0
        self.price_changes = 0
        self._pending = 0
        # Products whose number belongs to one of another name and address:
        # renamed, or a second one with that number. Known after the run.
        self._postponed: List[Dict[str, Any]] = []
        rows = (
            db.query(supplier_models.SupplierProduct)
            .filter(supplier_models.SupplierProduct.supplier_id == supplier_id)
            .all()
        )
        self._by_ext: Dict[str, supplier_models.SupplierProduct] = {}
        self._by_url: Dict[str, List[supplier_models.SupplierProduct]] = {}
        for row in rows:
            self._index(row)
        self.listed_before = sum(1 for r in rows if r.disappeared_at is None)

    # ------------------------------------------------------------------

    def _index(self, row) -> None:
        if row.external_product_id:
            self._by_ext[row.external_product_id] = row
        key = normalize_url(row.product_url)
        if key:
            bucket = self._by_url.setdefault(key, [])
            if row not in bucket:
                bucket.append(row)

    def _seen(self, row) -> None:
        self.seen_ids.add(row.id)
        if row.external_product_id:
            self._claimed.add(row.external_product_id)
        self._index(row)

    def _with_number(self, item: Dict[str, Any], ext: str, row):
        """The product of ``item``, whose number ``row`` has. None for a new
        one: a shop can give all sizes of a product one number."""
        same_page = normalize_url(row.product_url) == normalize_url(item.get("url"))
        if same_page and _name(row.name) == _name(item.get("name")) and not _other_size(row, item):
            return row
        for other in self._by_url.get(normalize_url(item.get("url")), []):
            shares = isinstance(other.product_data, dict) and other.product_data.get("shared_number") == ext
            if shares and (not same_page or _name(other.name) == _name(item.get("name"))):
                return other
        if row.id in self.seen_ids and not _same_listing(row, item):
            return None
        return row

    def find(self, item: Dict[str, Any]):
        ext = item.get("external_id")
        if ext and str(ext) in self._by_ext:
            return self._with_number(item, str(ext), self._by_ext[str(ext)])
        sku = item.get("sku")
        if sku and str(sku) in self._by_ext:
            row = self._by_ext[str(sku)]
            if row.id not in self.seen_ids:
                return row
        candidates = [
            r for r in self._by_url.get(normalize_url(item.get("url")), [])
            if r.id not in self.seen_ids
        ]
        if not candidates:
            return None
        if len(candidates) == 1:
            row = candidates[0]
            # A row that already belongs to another product of this run's
            # id scheme (one URL, several variants) is not this one.
            if row.external_product_id and ext and row.external_product_id in self._claimed:
                return None
            return row
        name = (item.get("name") or "").casefold()
        for row in candidates:
            if (row.name or "").casefold() == name:
                return row
        without_id = [r for r in candidates if not r.external_product_id]
        return without_id[0] if len(without_id) == 1 else None

    # ------------------------------------------------------------------

    def upsert(self, item: Dict[str, Any], *, final: bool = False) -> str:
        """Create or update one product. Returns created/updated/unchanged,
        "repeated" for one this run has already written, or "postponed": those
        are in :meth:`postponed` when the shop has been read."""
        name = _cut((item.get("name") or "").strip(), "name")
        url = _cut((item.get("url") or "").strip(), "product_url")
        if not name or not url:
            raise ValueError("A scraped product needs a name and a URL")

        item = _tidy_package(item)
        row = self.find(item)
        if row is None:
            row = self._listed_already(item, name)
        if row is not None and row.id in self.seen_ids:
            if _same_listing(row, item):
                return "repeated"
            raise ValueError(f'"{name}" has the address of "{row.name}" and no number of its own')
        if row is not None and not final and self._is_doubtful(row, item):
            self._postponed.append(item)
            return "postponed"

        counts = (self.created, self.updated, self.unchanged, self.price_changes)
        number, row_id = (row.external_product_id, row.id) if row is not None else (None, None)
        try:
            with self.db.begin_nested():
                if row is None:
                    result, row = self._create(item, name, url)
                else:
                    result = self._update(row, item, name, url)
        except Exception:
            self.created, self.updated, self.unchanged, self.price_changes = counts
            if row_id is not None:  # the shop does list it: it is not gone
                self.seen_ids.add(row_id)
            raise
        if number and row.external_product_id != number and self._by_ext.get(number) is row:
            del self._by_ext[number]
        self._seen(row)
        self._pending += 1
        if self._pending >= COMMIT_EVERY:
            self.flush()
        return result

    def _listed_already(self, item: Dict[str, Any], name: str):
        """The product this run has written for the same address, when ``item``
        has no number to tell them apart by."""
        listed = [r for r in self._by_url.get(normalize_url(item.get("url")), []) if r.id in self.seen_ids]
        for row in listed:
            if _name(row.name) == _name(name) and not _other_size(row, item) and not (
                item.get("external_id") and row.external_product_id
                and row.external_product_id != str(item["external_id"])
            ):
                return row
        if item.get("external_id") and str(item["external_id"]) not in self._by_ext:
            return None
        # A second one without a number cannot be told from it in the next run.
        url = _cut((item.get("url") or "").strip(), "product_url")
        return next((r for r in listed if not r.external_product_id and r.product_url == url), None)

    def _is_doubtful(self, row, item: Dict[str, Any]) -> bool:
        ext = item.get("external_id")
        return bool(
            ext and row.external_product_id == str(ext)
            and normalize_url(row.product_url) != normalize_url(item.get("url"))
            and (_name(row.name) != _name(item.get("name")) or _other_size(row, item))
        )

    def postponed(self) -> List[Dict[str, Any]]:
        """The products put off, to ``upsert(item, final=True)`` now."""
        items, self._postponed = self._postponed, []
        return items

    def flush(self) -> None:
        self.db.commit()
        self._pending = 0

    def _product_data(self, item: Dict[str, Any], current: Optional[dict]) -> dict:
        data = dict(current) if isinstance(current, dict) else {}
        if item.get("category_path"):
            data["shop_category_path"] = item["category_path"]
        if item.get("sku"):
            data["sku"] = item["sku"]
        if item.get("availability"):
            data["availability_text"] = item["availability"]
        for key, value in (item.get("extra") or {}).items():
            if value is not None:
                data[key] = value
        return data

    def _create(self, item, name, url) -> Tuple[str, Any]:
        number = str(item["external_id"]) if item.get("external_id") else None
        shared = number if number in self._by_ext else None
        price = _price(item.get("price"))
        in_stock = item.get("in_stock")
        row = supplier_models.SupplierProduct(
            supplier_id=self.supplier_id,
            external_product_id=None if shared else _cut(number, "external_product_id"),
            product_url=url,
            name=name,
            manufacturer=_cut(item.get("manufacturer"), "manufacturer"),
            category=_cut(item.get("category"), "category"),
            price=price,
            currency=(item.get("currency") or "EUR")[:3],
            package_size=_cut(item.get("package_size"), "package_size"),
            package_unit=_cut(item.get("package_unit"), "package_unit"),
            package_size_value=item.get("package_size_value"),
            price_per_unit=_per_unit(price, item.get("package_size_value")),
            in_stock=True if in_stock is None else bool(in_stock),
            description=item.get("description"),
            image_url=_cut(item.get("image_url"), "image_url"),
            ebc_color=_cut(item.get("ebc_color"), "ebc_color"),
            product_data={**self._product_data(item, None), **({"shared_number": shared} if shared else {})},
            match_status="pending",
            first_seen_at=self.now,
            last_seen_at=self.now,
        )
        apply_taxonomy(row)
        self.db.add(row)
        self.db.flush()
        if price is not None:
            self.db.add(supplier_models.ProductPriceHistory(
                product_id=row.id,
                price=price,
                currency=row.currency,
                recorded_at=self.now,
                source="scraper",
                note="First seen by the scraper",
            ))
        self.created += 1
        return "created", row

    def _update(self, row, item, name, url) -> str:
        changed = False

        def set_if(attr: str, value, *, when=True) -> None:
            nonlocal changed
            if when and value is not None and getattr(row, attr) != value:
                setattr(row, attr, value)
                changed = True

        ext = item.get("external_id")
        if ext and row.external_product_id != str(ext):
            other = self._by_ext.get(str(ext))
            if other is None or other is row:
                row.external_product_id = _cut(str(ext), "external_product_id")
                changed = True

        set_if("name", name)
        if row.product_url != url:
            # Only when no other row of this supplier already has the URL
            # without an external id (uq_sp_sid_url_noext).
            set_if("product_url", url)
        set_if("manufacturer", _cut(item.get("manufacturer"), "manufacturer"))
        set_if("category", _cut(item.get("category"), "category"), when=not row.manually_reviewed)

        price = _price(item.get("price"))
        was = row.currency or "EUR"
        now = (item.get("currency") or was)[:3]
        if price is not None and (row.price is None or Decimal(str(row.price)) != price or was != now):
            old = row.price
            change = f"from {old} to {price}" if was == now else f"from {old} {was} to {price} {now}"
            self.db.add(supplier_models.ProductPriceHistory(
                product_id=row.id,
                price=price,
                currency=now,
                recorded_at=self.now,
                source="scraper",
                note=(f"Price changed {change}" if old is not None else "First price seen by the scraper"),
            ))
            row.price = price
            self.price_changes += 1
            changed = True
        set_if("currency", (item.get("currency") or "")[:3] or None)

        set_if("package_size", _cut(item.get("package_size"), "package_size"))
        set_if("package_unit", _cut(item.get("package_unit"), "package_unit"))
        size_value = item.get("package_size_value")
        if size_value is not None and (
            row.package_size_value is None
            or Decimal(str(row.package_size_value)) != Decimal(str(size_value))
        ):
            row.package_size_value = size_value
            changed = True
        per_unit = _per_unit(_price(row.price), row.package_size_value)
        if per_unit is not None and (row.price_per_unit is None or Decimal(str(row.price_per_unit)) != per_unit):
            row.price_per_unit = per_unit
            changed = True

        in_stock = item.get("in_stock")
        if in_stock is not None:
            set_if("in_stock", bool(in_stock))
        elif row.disappeared_at is not None:
            # Listed again by a shop that does not say whether it has stock.
            set_if("in_stock", True)
        set_if("image_url", _cut(item.get("image_url"), "image_url"))
        set_if("description", item.get("description"))
        set_if("ebc_color", _cut(item.get("ebc_color"), "ebc_color"))

        data = self._product_data(item, row.product_data)
        if data != (row.product_data or {}):
            row.product_data = data
            changed = True

        if row.disappeared_at is not None:
            row.disappeared_at = None
            changed = True
        if apply_taxonomy(row):
            changed = True
        row.last_seen_at = self.now
        if changed:
            row.updated_at = self.now
        if changed:
            self.updated += 1
            return "updated"
        self.unchanged += 1
        return "unchanged"

    # ------------------------------------------------------------------

    def mark_disappeared(self, *, unsure_urls: Iterable[str] = ()) -> int:
        """Mark the products this run did not see as gone. Returns how many.

        Call only after a complete run. ``unsure_urls`` are product pages
        that failed for a reason other than "not found": those are left be.
        """
        self.flush()
        seen = len(self.seen_ids)
        if self.listed_before and seen < self.listed_before * MIN_SEEN_SHARE_TO_MARK_GONE:
            logger.warning(
                "Supplier %s: saw %s of %s listed products; not marking any gone",
                self.supplier_id, seen, self.listed_before,
            )
            return 0
        unsure = {normalize_url(u) for u in unsure_urls}
        rows = (
            self.db.query(supplier_models.SupplierProduct)
            .filter(
                supplier_models.SupplierProduct.supplier_id == self.supplier_id,
                supplier_models.SupplierProduct.disappeared_at.is_(None),
            )
            .all()
        )
        count = 0
        for row in rows:
            if row.id in self.seen_ids or normalize_url(row.product_url) in unsure:
                continue
            row.disappeared_at = self.now
            row.in_stock = False
            count += 1
        self.db.commit()
        return count


_VOLUME_UNITS = {"l", "ml", "cl", "dl"}


def _tidy_package(item: Dict[str, Any]) -> Dict[str, Any]:
    """A volume in the name of a keg, jug or fermenter is its size, not a
    pack of something: equipment keeps no package volume (no "per ml"
    price for a 5 l mini keg)."""
    if item.get("category") in ("equipment", "other") and item.get("package_unit") in _VOLUME_UNITS:
        item = {**item, "package_size": None, "package_unit": None, "package_size_value": None}
    return item


def _per_unit(price: Optional[Decimal], size_value) -> Optional[Decimal]:
    if price is None or not size_value:
        return None
    try:
        value = (price / Decimal(str(size_value))).quantize(Decimal("0.00000001"))
    except Exception:
        return None
    # NUMERIC(14, 8): six integer digits.
    return value if value < Decimal("1000000") else None


def reprice(row) -> None:
    """Work the price of one gram (ml, piece) out again after the price or the
    size of ``row`` was set: it kept the old price's. One given without a size
    goes with the price it was given for. Call it before the flush."""
    if row.package_size_value or inspect(row).attrs.price.history.has_changes():
        row.price_per_unit = _per_unit(_price(row.price), row.package_size_value)


def resize(row, sent: Dict[str, Any]) -> bool:
    """Work ``package_size_value`` out again after the size of ``row`` was typed
    in ("25kg", or "25" and a unit): it kept the old size's. The unit in the
    text counts before the one chosen beside it. True when it did."""
    if sent.get("package_size_value") is not None or not {"package_size", "package_unit"} & sent.keys():
        return False
    attrs = inspect(row).attrs
    typed = attrs.package_size.history.has_changes() or attrs.package_unit.history.has_changes()
    if row.package_size_value and not typed:
        return False
    size = re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s*([^\W\d]+\.?)?\s*", str(row.package_size or ""))
    value = None
    if size:
        amount = float(size[1].replace(",", "."))
        if size[2] and base_unit(size[2]):
            row.package_unit = normalize_unit(size[2])
        base = base_unit(row.package_unit)
        value = convert_units(amount, row.package_unit, base) if base else None
        if counts_packs(row.package_unit) and normalize_unit(row.package_unit):
            value = amount
    # NUMERIC(10, 3).
    row.package_size_value = Decimal(str(round(value, 3))) if value and value < 10_000_000 else None
    return True
