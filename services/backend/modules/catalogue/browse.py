"""Reading the catalogue (#416): one list of products for browsing and for
searching, and one product with what every shop asks for it.

Both show the same thing the same way. A category, a shop, a tag or words only
narrow the list; what stands on a card never depends on how it was found. The
lowest price on a card is the lowest of all shops, also under a shop's filter.

Prices are compared by what the kind of thing is measured by: a malt per
kilogram, a hop per 100 g, a tap by the piece. What is past its best-before
date, an old harvest or sold out is shown, but is not the lowest price while
there is anything else.

No FastAPI here; the session is passed in.
"""

from __future__ import annotations

import html
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from sqlalchemy.orm import Session

import Database.Models.Suppliers as supplier_models
from modules import product_search, supplier_product_service
from modules.catalogue.identity import names_of, replaced_by
from modules.catalogue.offers import MEASURED
from modules.catalogue.rows import fetch
from modules.catalogue.service import neat
from modules.make_it_mine.offers import OLD_HARVEST_YEARS
from modules.product_search_service import readings_of
from modules.product_taxonomy import SUBCATEGORY_LABELS, SUBCATEGORY_PARENT, tree_with_counts
from modules.product_words import Reading, read_query, words_of
from Services.currency_service import get_currency_service

SORTS = ("shops", "price", "name")
_SP = supplier_models.SupplierProduct
# What the list looks at for every listing; pictures only for those it shows.
_COLUMNS = {
    **{name: getattr(_SP, name) for name in (
        "id", "name", "supplier_id", "price", "currency", "in_stock", "catalogue_product_id",
        "taxonomy_subcategory", "offer_facts")},
    "gone": _SP.disappeared_at.isnot(None),
}
_ON_ITS_PAGE = {**_COLUMNS, "product_url": _SP.product_url}
_AT_ONCE = 500
# What a price is said for: (kind of measure, category) -> how much of it.
_PER_KILO = frozenset({"malts", "sugars-extracts", "cleaners-sanitisers"})
# A brick of yeast or a sack of hops is for a brewery: grams above which a pack
# is not the lowest price for somebody who brews at home.
_FOR_A_BREWERY = {"hops": 500.0, "yeast": 100.0}


@dataclass
class Offer:
    """One pack a shop sells of a product."""

    row: Any
    price: Optional[float]
    eur: Optional[float]
    pack: Dict[str, float]
    in_stock: bool
    fresh: bool
    #: Whether the shop is one whose prices are read.
    active: bool = True
    #: Whether it is the listing's own size, and not another one on its page.
    main: bool = False
    label: Optional[str] = None
    loose: bool = False


@dataclass
class Product:
    """The listings of one product, as they are shown."""

    id: Optional[int]
    title: str
    subcategory: Optional[str]
    maker: Optional[str] = None
    level: str = "one"
    key: Optional[str] = None
    rows: List[Any] = field(default_factory=list)
    offers: List[Offer] = field(default_factory=list)

    def _sellers(self) -> List[Offer]:
        """The offers that can be bought, as far as known: not what a shop took
        off, nor what a deactivated shop had, unless there is nothing else."""
        best = min(map(_stands, self.offers), default=0)
        return [offer for offer in self.offers if _stands(offer) == best]

    @property
    def shops(self) -> int:
        return len({offer.row.supplier_id for offer in self._sellers()})

    @property
    def priced_shops(self) -> int:
        return len({offer.row.supplier_id for offer in self._sellers() if offer.price is not None})

    def in_stock(self, supplier_id: Optional[int] = None) -> bool:
        """Whether a shop has it, or the one that is asked for."""
        return any(offer.in_stock and offer.active for offer in self.offers
                   if supplier_id is None or offer.row.supplier_id == supplier_id)

    def measure(self) -> Optional[str]:
        """What its packs are compared by: "g", "ml", "pcs", or None for by the pack."""
        if self.subcategory not in MEASURED:
            return None
        counts = Counter(next(iter(o.pack)) for o in self.offers if o.pack and o.eur is not None)
        return min(counts, key=lambda unit: (-counts[unit], unit)) if counts else None

    def per(self) -> Tuple[Optional[str], float]:
        unit = self.measure()
        if unit == "pcs":
            return unit, 100.0 if self.subcategory == "caps-closures" else 1.0
        return unit, 1000.0 if self.subcategory in _PER_KILO else 100.0

    def worth(self, offer: Offer) -> Optional[float]:
        """Its price in EUR for what it is compared by; None when that is not known."""
        unit, amount = self.per()
        if offer.eur is None:
            return None
        if unit is None:
            return offer.eur
        return offer.eur / offer.pack[unit] * amount if offer.pack.get(unit) else None

    def best_first(self) -> List[Offer]:
        """The offers to buy first: fresh and in stock, then fresh, then the rest,
        each by what it is worth, and what cannot be compared. What a deactivated
        shop had comes behind them, and what a shop took off comes last."""
        def rank(offer: Offer) -> tuple:
            worth = self.worth(offer)
            cryo = (offer.row.offer_facts or {}).get("form") == "cryo"
            large = offer.pack.get("g", 0.0) > _FOR_A_BREWERY.get(self.subcategory or "", float("inf"))
            return (_stands(offer), worth is None, not offer.fresh, not offer.in_stock, cryo, large, worth or 0.0,
                    offer.row.id)

        return sorted((o for o in self.offers if o.price is not None), key=rank)

    def lowest(self) -> Optional[Offer]:
        found = self.best_first()
        return next((o for o in found if o.eur is not None), found[0] if found else None)


def _stands(offer: Offer) -> int:
    """0: a shop sells it. 1: the shop is deactivated, so its price only gets
    older. 2: the shop took it off."""
    return 2 if offer.row.gone else 0 if offer.active else 1


def _fresh(facts: Dict[str, Any], today: date) -> bool:
    best_before, harvest = facts.get("best_before"), facts.get("harvest")
    return not (best_before and best_before < today.isoformat()
                or harvest and today.year - harvest >= OLD_HARVEST_YEARS)


class _Rates:
    """The last known rates, asked for once."""

    def __init__(self) -> None:
        self._known: Dict[Optional[str], Optional[float]] = {}

    def eur(self, price: Optional[float], currency: Optional[str]) -> Optional[float]:
        if price is None:
            return None
        if currency not in self._known:
            rate = get_currency_service().to_eur(1, currency)
            self._known[currency] = None if rate is None else float(rate)
        rate = self._known[currency]
        return None if rate is None else price * rate


def _offers(row: Any, rates: _Rates, today: date, active: bool) -> List[Offer]:
    facts = row.offer_facts or {}
    fresh, pack = _fresh(facts, today), facts.get("pack") or {}
    # A price of 0 is a price the shop does not show.
    price = float(row.price) if row.price else None
    listed = not row.gone
    found = [Offer(row, price, rates.eur(price, row.currency), pack, bool(row.in_stock) and listed, fresh, active, True,
                   loose=bool(facts.get("loose")))]
    for more in facts.get("more") or ():
        found.append(Offer(row, more["price"], rates.eur(more["price"], row.currency), more.get("pack") or {},
                           bool(more.get("in_stock")) and listed, fresh, active,
                           label=more.get("label")))
    return found


def _products(db: Session, rows: Sequence[Any]) -> List[Product]:
    """The products of these listings, with only these listings in them."""
    model = supplier_models.CatalogueProduct
    ids = {row.catalogue_product_id for row in rows if row.catalogue_product_id}
    query = db.query(model.id, model.title, model.maker, model.level, model.key, model.taxonomy_subcategory)
    if len(ids) <= _AT_ONCE:
        query = query.filter(model.id.in_(ids))
    known = {one.id: one for one in query}
    found: Dict[Any, Product] = {}
    rates, today = _Rates(), date.today()
    shop = supplier_models.ScrapingSupplier
    inactive = {shop_id for (shop_id,) in db.query(shop.id).filter(shop.is_active.is_(False))}
    for row in rows:
        one = known.get(row.catalogue_product_id)
        key = ("product", one.id) if one else ("listing", row.id)
        if key not in found:
            found[key] = Product(
                one.id, one.title, one.taxonomy_subcategory, one.maker, one.level, one.key,
            ) if one else Product(
                None, neat(row.name, row.taxonomy_subcategory), row.taxonomy_subcategory,
                (row.offer_facts or {}).get("maker"))
        found[key].rows.append(row)
        found[key].offers += _offers(row, rates, today, row.supplier_id not in inactive)
    return list(found.values())


# ----------------------------------------------------------------------
# The list
# ----------------------------------------------------------------------


@dataclass
class _Read:
    """A listing as ``product_search.find`` takes it."""

    id: int
    reading: Reading


def _pack_written(pack: Dict[str, float]) -> str:
    grams, millilitres, pieces = pack.get("g"), pack.get("ml"), pack.get("pcs")
    if grams:
        return f" {grams:g} g {grams / 1000:g} kg "
    return f" {millilitres:g} ml " if millilitres else f" {pieces:g} pcs {pieces:g} ks " if pieces else " "


def _answering(db: Session, rows: Sequence[Any], products: Sequence[Product], typed: str) -> Tuple[set, set]:
    """The listings that are what was typed, and those that only name it."""
    readings = readings_of(db, fetch(db, db.query(_SP), {
        "id": _SP.id, "taxonomy_version": _SP.taxonomy_version, "search_reading": _SP.search_reading}))
    # The product's own names count for each of its listings: "Pure Ale 7" is sold as "PAY7",
    # and "East Kent Golding" is asked for as "EKG".
    own = {row.id: names for product in products if product.id
           for names in (words_of(f"{product.title} {product.maker or ''} {names_of(product.key)}"),)
           for row in product.rows}
    if any(letter.isdigit() for letter in typed):
        # So does the pack, when the shop has it beside the name.
        for product in products:
            for offer in product.offers:
                own[offer.row.id] = own.get(offer.row.id, " ").rstrip() + _pack_written(offer.pack)
    read = []
    for row in rows:
        reading = readings.get(row.id)
        if reading is not None:
            read.append(_Read(row.id, replace(reading, text=reading.text + own[row.id]) if row.id in own else reading))
    main, related = product_search.find(read, read_query(typed))
    return {one.id for one in main}, {one.id for one in related}


def _card(product: Product, shops: Dict[int, str], pictures: Dict[int, Any]) -> Dict[str, Any]:
    lowest = product.lowest()
    picture = pictures.get(id(product))
    makers: Dict[str, Counter] = defaultdict(Counter)
    own_names = {name.casefold() for name in shops.values()}
    # A hop is its variety: one shop naming who packed it does not make it theirs.
    for row in product.rows if product.subcategory != "hops" else ():
        maker = (row.offer_facts or {}).get("maker")
        # Some shops write themselves where the maker goes.
        if maker and maker.casefold() not in own_names:
            makers[maker.casefold()][maker] += 1
    opens = lowest.row if lowest else product.rows[0]
    return {
        "id": opens.id,
        "product_id": product.id,
        "title": product.title,
        "subcategory": product.subcategory,
        "makers": [
            spelled.most_common(1)[0][0] for spelled in sorted(makers.values(), key=lambda one: -one.total())],
        "picture": {
            "id": picture.id, "image_url": picture.image_url, "image_local_path": picture.image_local_path,
        } if picture else None,
        "shops": product.shops,
        "priced_shops": product.priced_shops,
        "shop": shops.get(opens.supplier_id) if product.shops == 1 or product.priced_shops == 1 else None,
        "lowest": _price(product, lowest, shops) if lowest else None,
        "in_stock": product.in_stock(),
        "gone": all(row.gone for row in product.rows),
    }


def _pictures(db: Session, products: Sequence[Product]) -> Dict[int, Any]:
    """id() of a product -> the listing whose picture stands for it: the
    cheapest one's, one we have ourselves before one of a shop's site."""
    ids = [row.id for product in products for row in product.rows]
    known = {}
    for start in range(0, len(ids), _AT_ONCE):
        known.update({row.id: row for row in db.query(
            _SP.id, _SP.image_url, _SP.image_local_path
        ).filter(_SP.id.in_(ids[start:start + _AT_ONCE]))})
    found = {}
    for product in products:
        lowest = product.lowest()
        rows = [known[row.id] for row in ([lowest.row] if lowest else []) + product.rows]
        ours = next((row for row in rows if row.image_local_path), None)
        found[id(product)] = ours or next((row for row in rows if row.image_url), None)
    return found


def _price(product: Product, offer: Offer, shops: Dict[int, str]) -> Dict[str, Any]:
    unit, amount = product.per()
    worth = product.worth(offer) if unit else None
    return {
        "listing_id": offer.row.id,
        "supplier_id": offer.row.supplier_id,
        "shop": shops.get(offer.row.supplier_id, ""),
        "price": offer.price,
        "currency": (offer.row.currency or "EUR").strip().upper(),
        "eur": None if offer.eur is None else round(offer.eur, 4),
        "pack": offer.pack,
        # The price in EUR of ``per`` (100 g, 1 kg, 100 pieces); None: by the pack.
        "per": {"amount": amount, "unit": unit} if worth is not None else None,
        "per_eur": None if worth is None else round(worth, 4),
        "in_stock": offer.in_stock,
    }


def _shop_names(db: Session) -> Dict[int, str]:
    model = supplier_models.ScrapingSupplier
    return dict(db.query(model.id, model.name).all())


def _sort_key(sort: str, typed: str, said: Dict[int, Tuple[int, float]]):
    wanted = words_of(typed).strip()

    def by(product: Product) -> tuple:
        lowest = product.lowest()
        name = product.title.lower()
        nothing = lowest is None
        if sort == "name":
            return (name, product.rows[0].id)
        if sort == "price":
            worth = product.worth(lowest) if lowest else None
            return (nothing, worth is None, worth or 0.0, name)
        # What is called what was typed, then what most shops call that, then what most shops
        # have: one shop's "Cara pilsner malt" does not put that malt before pilsner malt.
        called = bool(wanted) and words_of(product.title).strip() == wanted
        say_so, share = said.get(id(product), (0, 0.0))
        return (not called, nothing, -say_so, -share, -product.priced_shops, -product.shops, name)

    return by


@dataclass
class _Found:
    """What the filters leave."""

    #: In the category that was chosen, and in any.
    products: List[Product]
    in_any: List[Product]
    #: ``id()`` of the products that only name what was typed.
    named: set
    tagged: Dict[int, List[str]]
    #: ``id()`` of a product -> how many shops call it what was typed, and
    #: which part of its listings does.
    said: Dict[int, Tuple[int, float]]


def _find(
    db: Session, typed: str = "", *, group: Optional[str] = None, subcategory: Optional[str] = None,
    supplier_id: Optional[int] = None, tags: Iterable[str] = (), priced: bool = False, in_stock: bool = False,
    gone: bool = False,
) -> _Found:
    tags = list(tags or ())
    rows = fetch(db, supplier_product_service._filtered_products(
        db, availability="gone" if gone else "listed"), _COLUMNS)
    products = _products(db, rows)
    if gone:
        # One shop took it off, another one still sells it.
        sold = {product_id for (product_id,) in db.query(_SP.catalogue_product_id).filter(
            _SP.disappeared_at.is_(None), _SP.catalogue_product_id.isnot(None)).distinct()}
        products = [p for p in products if p.id is None or p.id not in sold]

    named: set = set()
    said: Dict[int, Tuple[int, float]] = {}
    if typed:
        main, named = _answering(db, rows, products, typed)
        if not main and not named:
            # Words no name has: the shop's own text, as the plain search reads it.
            named = {row_id for (row_id,) in supplier_product_service._filtered_products(
                db, db.query(_SP.id), search=typed)}
        products = [p for p in products if any(row.id in main or row.id in named for row in p.rows)]
        # A product is what was typed when one of its shops says so.
        for product in products:
            so = [row for row in product.rows if row.id in main]
            said[id(product)] = (len({row.supplier_id for row in so}), len(so) / len(product.rows))
        named = {one for one, (shops, _) in said.items() if not shops}
    if supplier_id:
        products = [p for p in products if any(row.supplier_id == supplier_id for row in p.rows)]
    if priced:
        products = [p for p in products if any(o.price is not None for o in p.offers)]
    if in_stock:
        products = [p for p in products if p.in_stock(supplier_id)]
    tagged = _tags(db)
    for tag in tags:
        products = [p for p in products if any(tag in tagged.get(row.id, ()) for row in p.rows)]
    return _Found(_in_place(products, group, subcategory), products, named, tagged, said)


def browse(
    db: Session, typed: str = "", *, sort: str = "shops", skip: int = 0, limit: int = 60, **filters: Any,
) -> Dict[str, Any]:
    """The products under the filters, one page of them, with the number in
    every category beside them."""
    typed = (typed or "").strip()
    found = _find(db, typed, **filters)
    in_place, products, named = found.products, found.in_any, found.named
    tag_counts = Counter(tag for p in in_place for tag in {t for row in p.rows for t in found.tagged.get(row.id, ())})
    tree = tree_with_counts(Counter(p.subcategory for p in products if p.subcategory), tag_counts)
    tree["total"] = len(products)

    by = _sort_key(sort if sort in SORTS else SORTS[0], typed, found.said)
    in_place.sort(key=lambda p: (id(p) in named, *by(p)))
    shops, shown = _shop_names(db), in_place[skip:skip + limit]
    pictures = _pictures(db, shown)
    return {
        "total": len(in_place),
        # How many of them are what was typed; those behind them only name it.
        "answers": sum(id(p) not in named for p in in_place),
        "products": [{**_card(p, shops, pictures), "named": id(p) in named} for p in shown],
        "tree": tree,
    }


def listing_ids(db: Session, typed: str = "", *, supplier_id: Optional[int] = None, **filters: Any) -> List[int]:
    """The shops' listings behind the products under the filters, for the
    export. Under a shop's filter only that shop's."""
    found = _find(db, (typed or "").strip(), supplier_id=supplier_id, **filters)
    return sorted(row.id for product in found.products for row in product.rows
                  if supplier_id is None or row.supplier_id == supplier_id)


def _in_place(products: Sequence[Product], group: Optional[str], subcategory: Optional[str]) -> List[Product]:
    if subcategory:
        return [p for p in products if p.subcategory == subcategory]
    if group:
        return [p for p in products if SUBCATEGORY_PARENT.get(p.subcategory or "") == group]
    return list(products)


def _tags(db: Session) -> Dict[int, List[str]]:
    model, found = supplier_models.SupplierProductTag, defaultdict(list)
    for row in fetch(db, db.query(model), {"product_id": model.product_id, "tag": model.tag}):
        found[row.product_id].append(row.tag)
    return found


# ----------------------------------------------------------------------
# One product
# ----------------------------------------------------------------------


def product_page(db: Session, listing_id: int) -> Dict[str, Any]:
    """The product a listing belongs to: every pack every shop sells of it."""
    opened = supplier_product_service.get_product(db, listing_id)
    same = _SP.catalogue_product_id == opened.catalogue_product_id if opened.catalogue_product_id \
        else _SP.id == opened.id
    # What the shops took off is out, but for the one that was opened.
    listed = [row for row in fetch(db, db.query(_SP).filter(same), _ON_ITS_PAGE)
              if not row.gone or row.id == opened.id]
    product = _products(db, listed)[0]
    shops, today = _shop_names(db), date.today()
    best = product.best_first()
    lowest = product.lowest()
    inactive = {offer.row.supplier_id for offer in product.offers if not offer.active}
    return {
        **_card(product, shops, _pictures(db, [product])),
        "listing_id": opened.id,
        "category": SUBCATEGORY_LABELS.get(product.subcategory or ""),
        "level": product.level,
        "apart": bool(opened.stands_apart),
        "offers": [{
            **_price(product, offer, shops), **_said(offer, today),
            "name": html.unescape(offer.row.name), "url": offer.row.product_url, "lowest": offer is lowest,
        } for offer in best],
        "listings": [{
            "listing_id": row.id, "supplier_id": row.supplier_id, "shop": shops.get(row.supplier_id, ""),
            "name": html.unescape(row.name), "url": row.product_url, "priced": bool(row.price),
            "in_stock": bool(row.in_stock), "gone": bool(row.gone), "inactive": row.supplier_id in inactive,
        } for row in listed],
        "replacements": _replacements(db, product, shops),
    }


def _said(offer: Offer, today: date) -> Dict[str, Any]:
    """What a listing states that a price is to be read with."""
    facts = offer.row.offer_facts or {}
    best_before, harvest = facts.get("best_before"), facts.get("harvest")
    return {
        "maker": facts.get("maker"), "form": facts.get("form"), "label": offer.label, "loose": offer.loose,
        "best_before": best_before, "past": bool(best_before and best_before < today.isoformat()),
        "harvest": harvest, "old": bool(harvest and today.year - harvest >= OLD_HARVEST_YEARS),
        "gone": bool(offer.row.gone), "inactive": not offer.active, "main": offer.main,
    }


_REPLACEMENTS = 8


def _replacements(db: Session, product: Product, shops: Dict[int, str]) -> List[Dict[str, Any]]:
    """What can take its place and is for sale, the nearest first."""
    wanted = replaced_by(product.key)
    if not wanted:
        return []
    model = supplier_models.CatalogueProduct
    rows = fetch(db, db.query(_SP).join(model, model.id == _SP.catalogue_product_id).filter(
        model.key.in_([key for key, _ in wanted]), _SP.disappeared_at.is_(None)), _COLUMNS)
    found = {one.key: one for one in _products(db, rows)}
    shown = [(found[key], fit) for key, fit in wanted if key in found][:_REPLACEMENTS]
    pictures = _pictures(db, [one for one, _ in shown])
    return [{**_card(one, shops, pictures), "fit": fit} for one, fit in shown]
