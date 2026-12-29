"""Keeping the products of the catalogue (#416): which listings of the shops
are one product.

``regroup`` does all of them, after a price update or an import. ``place``
does one listing that was written on its own: an ingredient finds its product
by its key at once, anything else waits for the next ``regroup`` and is a
product by itself until then.

An ingredient is known by its key (``identity.py``), everything else by
listings that are alike (``similar.py``). A product keeps its id for as long
as most of its listings stay together.

``regroup`` names the columns it reads and writes in SQL: a migration runs it
too, on a database that later columns are not in yet, and ``updated_at`` must
not move because a listing was put with others.

No FastAPI here; the session is passed in, and the caller commits.
"""

from __future__ import annotations

import html
import json
import re
from collections import Counter, defaultdict
from functools import lru_cache
from typing import Any, Dict, Iterable, List, Optional, Tuple

import sqlalchemy as sa
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import Database.Models.Suppliers as supplier_models
from modules.catalogue.offers import MEASURED
from modules.catalogue.similar import Named, clusters
from Services.currency_service import get_currency_service

# Two price updates that end at the same moment wait for each other.
_LOCK = 416
_AT_ONCE = 500
_TITLE = 500

_LISTINGS = sa.text(
    "SELECT id, supplier_id, name, price, currency, disappeared_at, stands_apart, search_reading, offer_facts, "
    "catalogue_product_id, taxonomy_category, taxonomy_subcategory FROM supplier_products ORDER BY id")
_PRODUCTS = sa.text(
    "SELECT id, key, title, maker, level, taxonomy_category, taxonomy_subcategory FROM catalogue_products")
_COLUMNS = ("key", "title", "maker", "level", "taxonomy_category", "taxonomy_subcategory")

# "MUNTONS Premium Pils zľava -20% s kódom abc": what a shop shouts behind the name.
_SALES_TALK = re.compile(r"\s*[-–(]?\s*\b(?:z[lľ]ava|sleva|akce|akcia|výhodná ponuka|novinka)\b.*$", re.I)
_SIZE = re.compile(r"\s*[-–,(]*\s*\b(?:\d+\s*x\s*)?\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\b\)?\s*$", re.I)


def _json(value: Any) -> Dict[str, Any]:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return {}
    return value if isinstance(value, dict) else {}


@lru_cache(maxsize=20000)
def neat(name: Optional[str], subcategory: Optional[str]) -> str:
    """A shop's name for a product, as a title. The weight goes where it is a
    pack of the thing; a 5 kg gas bottle and a 3 kg beer kit keep theirs."""
    text = " ".join(html.unescape(name or "").split())
    short = _SALES_TALK.sub("", text)
    return ((_SIZE.sub("", short) if subcategory in MEASURED else short).strip(" -–,") or text)[:_TITLE]


def title_of(names: Iterable[str], subcategory: Optional[str]) -> str:
    """The plainest of the names: not in capitals, then the shortest."""
    neatened = sorted({neat(name, subcategory) for name in names})
    return min(neatened, key=lambda name: (name.isupper(), len(name), name), default="")


def _most(values: Iterable[Any]) -> Any:
    counts = Counter(value for value in values if value)
    return min(counts, key=lambda value: (-counts[value], str(value))) if counts else None


def _lock(db: Session) -> None:
    if db.get_bind().dialect.name == "postgresql":
        db.execute(sa.text("SELECT pg_advisory_xact_lock(:key)"), {"key": _LOCK})


def _known_product(facts: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    product = facts.get("product")
    return product if isinstance(product, dict) and product.get("key") else None


def _wanted(rows: List[Any]) -> List[Tuple[Dict[str, Any], List[Any]]]:
    """Every product there should be, with its listings."""
    by_key: Dict[str, List[Any]] = defaultdict(list)
    rest = []
    rates: Dict[Any, Optional[float]] = {}
    for row in rows:
        if row.stands_apart:
            continue
        known = _known_product(_json(row.offer_facts))
        if known:
            by_key[known["key"]].append(row)
        elif row.disappeared_at is None:
            rest.append(row)
    found = []
    for key, members in by_key.items():
        says = [_known_product(_json(row.offer_facts)) for row in members]
        found.append(({
            "key": key, "title": min((one["title"] for one in says), key=lambda t: (len(t), t))[:_TITLE],
            "maker": _most(one.get("maker") for one in says), "level": says[0].get("level") or "same",
        }, members))
    named = []
    for row in rest:
        if row.currency not in rates:
            rates[row.currency] = get_currency_service().to_eur(1, row.currency)
        rate, reading = rates[row.currency], _json(row.search_reading)
        named.append(Named(
            row.id, row.supplier_id, row.name, reading.get("kind"),
            float(row.price) * float(rate) if row.price and rate is not None else None,
            tuple(reading.get("codes") or ())))
    for members_at in clusters(named):
        members = [rest[i] for i in members_at]
        subcategory = _most(row.taxonomy_subcategory for row in members)
        found.append(({
            "key": None, "title": title_of((row.name for row in members), subcategory),
            "maker": _most(_json(row.offer_facts).get("maker") for row in members), "level": "same",
        }, members))
    for product, members in found:
        product["taxonomy_subcategory"] = _most(row.taxonomy_subcategory for row in members)
        product["taxonomy_category"] = next(
            (row.taxonomy_category for row in members
             if row.taxonomy_subcategory == product["taxonomy_subcategory"]), None)
    return found


def _many(db: Session, statement: str, values: List[Dict[str, Any]]) -> None:
    for start in range(0, len(values), _AT_ONCE):
        db.execute(sa.text(statement), values[start:start + _AT_ONCE])


def regroup(db: Session) -> Dict[str, int]:
    """Put every listing with its product. The caller commits."""
    db.flush()
    _lock(db)
    rows = db.execute(_LISTINGS).fetchall()
    there = {row.id: row for row in db.execute(_PRODUCTS).fetchall()}
    by_key = {row.key: row.id for row in there.values() if row.key}
    wanted = _wanted(rows)
    # The biggest first: a product that falls apart goes on as its larger part.
    wanted.sort(key=lambda one: (one[0]["key"] is None, -len(one[1]), one[1][0].id))
    taken, new, changed = set(), [], []
    ids: List[Optional[int]] = []
    for product, members in wanted:
        if product["key"]:
            its_id = by_key.get(product["key"])
        else:
            before = Counter(
                row.catalogue_product_id for row in members
                if row.catalogue_product_id in there and not there[row.catalogue_product_id].key
                and row.catalogue_product_id not in taken)
            its_id = min(before, key=lambda one: (-before[one], one)) if before else None
        ids.append(its_id)
        if its_id is None:
            new.append(product)
            continue
        taken.add(its_id)
        if any(getattr(there[its_id], name) != product[name] for name in _COLUMNS):
            changed.append({**product, "id": its_id})
    # Their new ids follow the highest there is, so they are known before they are written.
    next_id = _next_ids(db, len(new))
    added = []
    for place_in_list, its_id in enumerate(ids):
        if its_id is None:
            ids[place_in_list] = next(next_id)
            added.append({**wanted[place_in_list][0], "id": ids[place_in_list]})
    _many(db, "INSERT INTO catalogue_products (id, key, title, maker, level, taxonomy_category, taxonomy_subcategory) "
              "VALUES (:id, :key, :title, :maker, :level, :taxonomy_category, :taxonomy_subcategory)", added)
    _many(db, "UPDATE catalogue_products SET title = :title, maker = :maker, level = :level, key = :key, "
              "taxonomy_category = :taxonomy_category, taxonomy_subcategory = :taxonomy_subcategory WHERE id = :id",
          changed)
    belongs = {row.id: its_id for (_, members), its_id in zip(wanted, ids) for row in members}
    for row in rows:
        # A listing the shop took off keeps the company it was in.
        if row.id not in belongs and row.disappeared_at is not None and not row.stands_apart \
                and row.catalogue_product_id in taken and not there[row.catalogue_product_id].key:
            belongs[row.id] = row.catalogue_product_id
    moved = [
        {"id": row.id, "product": belongs.get(row.id)} for row in rows
        if row.catalogue_product_id != belongs.get(row.id)]
    _many(db, "UPDATE supplier_products SET catalogue_product_id = :product WHERE id = :id", moved)
    empty = [{"id": its_id} for its_id in there if its_id not in taken]
    _many(db, "DELETE FROM catalogue_products WHERE id = :id", empty)
    db.expire_all()
    return {"products": len(wanted), "added": len(added), "removed": len(empty), "moved": len(moved)}


def _next_ids(db: Session, count: int):
    if not count:
        return iter(())
    if db.get_bind().dialect.name == "postgresql":
        found = db.execute(sa.text(
            "SELECT nextval(pg_get_serial_sequence('catalogue_products', 'id')) FROM generate_series(1, :n)"),
            {"n": count}).scalars().all()
        return iter(sorted(found))
    highest = db.execute(sa.text("SELECT max(id) FROM catalogue_products")).scalar() or 0
    return iter(range(highest + 1, highest + count + 1))


def _product_with(db: Session, known: Dict[str, Any], row) -> supplier_models.CatalogueProduct:
    model = supplier_models.CatalogueProduct
    product = db.query(model).filter(model.key == known["key"]).first()
    if product:
        return product
    product = model(
        key=known["key"], title=known["title"][:_TITLE], maker=known.get("maker"), level=known.get("level") or "same",
        taxonomy_category=row.taxonomy_category, taxonomy_subcategory=row.taxonomy_subcategory)
    try:
        with db.begin_nested():
            db.add(product)
    except IntegrityError:  # Another request was first.
        product = db.query(model).filter(model.key == known["key"]).one()
    return product


def place(db: Session, row) -> None:
    """Put one listing with its product, after ``apply_taxonomy`` and before
    the commit."""
    known = _known_product(row.offer_facts or {})
    if row.stands_apart:
        row.catalogue_product = None
    elif known:
        with db.no_autoflush:
            row.catalogue_product = _product_with(db, known, row)
    elif row.catalogue_product is not None and (
            row.catalogue_product.key or sa_inspect(row).attrs.name.history.has_changes()):
        # Another name may be another thing: the next regroup says.
        row.catalogue_product = None
