"""What the shops in the catalogue sell of each group, in packs and euros.

Read from ``supplier_products`` as the scrapers left it; nothing is fetched
here. A product becomes an offer when the table of equivalents knows it and its
pack size can be told. Prices are converted to euros once, so that a shop in
forints can be compared with one next door.
"""

from __future__ import annotations

import html
import re
from calendar import monthrange
from dataclasses import dataclass
from datetime import date
from typing import Dict, Iterable, List, Optional, Tuple

from sqlalchemy.orm import Session

from Database.Models.Suppliers import ScrapingSupplier, SupplierProduct
from modules.brewing_calculations import DRY_SACHET_G
from modules.make_it_mine import equivalents
from modules.make_it_mine.equivalents import FERMENTABLE, HOP, MISC, YEAST
from modules.wanted_item_cost import fractions_as_decimals, is_batch_size, pack_size_in
from Services.currency_service import get_currency_service

#: Which part of the catalogue can hold which kind of ingredient.
KIND_OF_SUBCATEGORY = {
    "malts": FERMENTABLE,
    "sugars-extracts": FERMENTABLE,
    "hops": HOP,
    "yeast": YEAST,
    "additives": MISC,
    "water-treatment": MISC,
}

#: What an amount of each kind is counted in. A liquid yeast counts packs, and an
#: addition the recipe measures in ml stays in ml.
UNIT_OF_KIND = {FERMENTABLE: "kg", HOP: "g", YEAST: "g", MISC: "g"}

#: Hops lose aroma and bitterness on the shelf: this many harvests is old.
OLD_HARVEST_YEARS = 3

# A syrup is sold by the litre and weighed into the recipe.
_KG_PER_LITRE_OF_SYRUP = 1.35
_SAYS_LIQUID = re.compile(r"\bliquid|\btekut|folyekony|flussig|vloeib|smack ?pack|pure ?pitch")
# "Dry English Ale" and "Dry White" are strains, and liquid.
_SAYS_DRY = re.compile(
    r"dry\b(?! (?:english|belgian|white|red|mead|cider|wine|champagne|hop))|\bdried|trocken|\bsusen|\bsuche\b"
    r"|\bszaraz|\bszaritott|gedroogd|\bdroge"
)
# By the makers in ``equivalents.json``: liquid only, mostly liquid, dry only.
_LIQUID_MAKER = re.compile(r"wyeast|escarpment|\bimperial (?:yeast|organic)|\byeast bay|\bgiga ?yeast|\bbootleg bio")
_MOSTLY_LIQUID_MAKER = re.compile(r"white labs|\bwlp ?\d|\bomega|\boyl")
_DRY_MAKER = re.compile(
    r"fermentis|\bsaf(?:ale|lager|brew|cider|sour)|lallemand|\blalbrew|\bwildbrew|\bmangrove|\bwhc\b|\bpinnacle"
    r"|\bangel\b|\bbrewferm|kveik yeastery|\bbrewmaster|\bmunton|\bcoopers|\b(?:us|s|t|w|k|wb|be|bry|m) ?\d{2,3}\b"
)
_YEAR_IN_NAME = re.compile(r"(?<!\d)20[12]\d(?!\d)")
_MOST_LITRES_OF_YEAST = 0.5
_LIQUID_YEAST_KG, _DRY_YEAST_KG = 0.2, 0.02
_BEST_BEFORE = re.compile(r"BBE\s*[:.]?\s*(\d{2})\s*[./-]?\s*(20\d{2}|\d{2})(?!\d)", re.I)
_MONTH_YEAR = re.compile(r"(?<!\d)(0[1-9]|1[0-2])[./](20\d{2})(?!\d)")
_SIZE_IN_NAME = re.compile(
    r"(?:(?<!\d)(\d{1,2})\s*[x\u00d7]\s*)?"
    r"(\d+(?:[.,]\d+)?)\s*(kg|dkg|dag|gr|g|lbs?|oz|ml|cl|l)\b", re.I,
)
_TO_BASE = {
    "kg": ("kg", 1.0), "g": ("kg", 0.001), "gr": ("kg", 0.001), "dkg": ("kg", 0.01), "dag": ("kg", 0.01),
    "lb": ("kg", 0.45359237), "lbs": ("kg", 0.45359237), "oz": ("kg", 0.028349523125),
    "l": ("l", 1.0), "ml": ("l", 0.001), "cl": ("l", 0.01),
}
# "5 g/10 l": a dose.
_A_DOSE = re.compile(r"\s*(?:/|per\b)\s*\d*\s*h?l\b", re.I)


@dataclass(frozen=True)
class Offer:
    """One product a shop sells for one group."""

    product_id: int
    shop_id: int
    group: str
    name: str
    url: str
    #: One pack, in the unit of its kind; 1 for a pack of liquid yeast.
    pack: Optional[float]
    #: One pack in euros, or None for a shop that hides its prices.
    price: Optional[float]
    #: What one pack adds to a parcel.
    weight_kg: float
    in_stock: bool = True
    #: Not quite the rest of its group, or only recognised in part.
    close: bool = False
    #: Sold loose: the price is for a kilogram and any amount can be ordered.
    loose: bool = False
    liquid: bool = False
    #: A yeast nobody says is dry or liquid. Counted as dry.
    form_unknown: bool = False
    old: bool = False
    best_before: Optional[date] = None
    harvest_year: Optional[int] = None
    alpha: Optional[float] = None
    ebc: Optional[float] = None


def best_before_in(name: str) -> Optional[date]:
    """The best-before month in a product's name, as its last day."""
    found = _BEST_BEFORE.search(name or "") or _MONTH_YEAR.search(name or "")
    if not found:
        return None
    month, year = int(found.group(1)), int(found.group(2))
    year += 2000 if year < 100 else 0
    if not 1 <= month <= 12:
        return None
    return date(year, month, monthrange(year, month)[1])


@dataclass(frozen=True)
class _Named:
    """The size a name states. "For 20 l" is no size, and two different
    weights ("1 kg / 25 kg") do not say which one is sold."""

    kilos: Optional[float] = None
    litres: Optional[float] = None
    #: Sizes are written, but not which one this is.
    unclear: bool = False
    #: The litres of beer it is for are written.
    batch: bool = False


def named_size(name: Optional[str]) -> _Named:
    text = fractions_as_decimals(html.unescape(name or ""))
    sizes: Dict[str, set] = {"kg": set(), "l": set()}
    doses, batch = set(), False
    for found in _SIZE_IN_NAME.finditer(text):
        packs, number, written = found.groups()
        family, factor = _TO_BASE[written.lower()]
        size = round(float(number.replace(",", ".")) * factor * int(packs or 1), 6)
        if not size:
            continue
        if family == "l" and is_batch_size(text, found.start(), found.end()):
            batch = True
        elif family == "kg" and _A_DOSE.match(text, found.end()):
            doses.add(size)
        else:
            sizes[family].add(size)
    kilos, litres = sizes["kg"] or doses, sizes["l"]
    if kilos:
        return _Named(kilos=min(kilos), batch=batch) if len(kilos) == 1 else _Named(unclear=True, batch=batch)
    if litres:
        return _Named(litres=min(litres), batch=batch) if len(litres) == 1 else _Named(unclear=True, batch=batch)
    return _Named(batch=batch)


def _addition_pack(product, unit: str, grams_per_ml: float) -> Optional[float]:
    """One pack of an addition in g or ml."""
    named = named_size(product.name)
    grams, ml = pack_size_in(product, "g"), pack_size_in(product, "ml")
    if grams is None and ml is None:
        grams = named.kilos and named.kilos * 1000
        ml = named.litres and named.litres * 1000
    if unit == "ml":
        return ml or grams and grams / grams_per_ml
    return grams or ml and ml * grams_per_ml


def _pack_of(product, kind: str, unit: str, grams_per_ml: float) -> Tuple[Optional[float], bool]:
    """One pack in ``unit``, and whether it is sold loose."""
    if kind == MISC:
        size = _addition_pack(product, unit, grams_per_ml)
        return (round(size, 4) if size else None), False
    per_kilo = 1.0 if unit == "kg" else 1000.0
    named = named_size(product.name)
    size = pack_size_in(product, unit)
    if size is None and named.kilos:
        size = named.kilos * per_kilo
    if size is None and kind != YEAST:
        volume = pack_size_in(product, "l") or named.litres
        if volume:
            size = volume * (_KG_PER_LITRE_OF_SYRUP if unit == "kg" else per_kilo)
    if size is None and kind == FERMENTABLE and product.taxonomy_subcategory == "malts" \
            and not (named.unclear or named.batch):
        # A malt with no size anywhere is priced by the kilogram.
        return 1.0, True
    if size is None and kind == YEAST and not named.unclear:
        size = DRY_SACHET_G
    return (round(size, 4), False) if size else (None, False)


def harvest_year_of(product) -> Optional[int]:
    if product.harvest_year:
        return product.harvest_year
    in_name = _YEAR_IN_NAME.search(product.name or "")
    return int(in_name.group()) if in_name else None


def is_liquid_yeast(product) -> Optional[bool]:
    """Whether a yeast is liquid: by its words, its weight, then its maker.
    None when nothing says."""
    text = equivalents.norm(f"{product.manufacturer or ''} {html.unescape(product.name or '')}")
    if _SAYS_LIQUID.search(text) or _LIQUID_MAKER.search(text):
        return True
    named = named_size(product.name)
    if named.kilos or pack_size_in(product, "g") or _SAYS_DRY.search(text):
        return False
    litres = pack_size_in(product, "l") or named.litres
    if _MOSTLY_LIQUID_MAKER.search(text) or litres and litres <= _MOST_LITRES_OF_YEAST:
        return True
    return False if _DRY_MAKER.search(text) else None


def _offer(product, kind: str, match: equivalents.Match, today: date, unit: str) -> Offer:
    grams_per_ml = (equivalents.group(kind, match.key) or {}).get("grams_per_ml", 1.0)
    pack, loose = _pack_of(product, kind, unit, grams_per_ml)
    form = is_liquid_yeast(product) if kind == YEAST else False
    liquid = bool(form)
    if liquid:
        pack, weight = 1.0, _LIQUID_YEAST_KG
    elif kind == YEAST:
        weight = _DRY_YEAST_KG if not pack or pack < 100 else pack / 1000
    else:
        weight = (pack or 0) if kind == FERMENTABLE else (pack or 0) * (grams_per_ml if unit == "ml" else 1) / 1000
    price = None
    if product.price is not None and float(product.price) > 0:
        # In a currency without a rate the price is not known, never one for one.
        euros = get_currency_service().to_eur(product.price, product.currency)
        price = None if euros is None else round(float(euros), 2)
    best_before = best_before_in(product.name)
    harvest = harvest_year_of(product) if kind == HOP else None
    old = bool(best_before and best_before < today) or bool(harvest and today.year - harvest >= OLD_HARVEST_YEARS)
    return Offer(
        product_id=product.id,
        shop_id=product.supplier_id,
        group=match.key,
        name=html.unescape(product.name).strip(),
        url=product.product_url,
        pack=pack,
        price=price,
        weight_kg=round(weight, 3),
        in_stock=bool(product.in_stock),
        close=match.fit != "same" or not match.sure,
        loose=loose,
        liquid=liquid,
        form_unknown=form is None,
        old=old,
        best_before=best_before,
        harvest_year=harvest,
        alpha=float(product.alpha_acid) if kind == HOP and product.alpha_acid is not None else None,
        ebc=equivalents.ebc_in(f"{product.ebc_color} EBC" if product.ebc_color else product.name)
        if kind == FERMENTABLE
        else None,
    )


def find_offers(
    db: Session, wanted: Iterable[Tuple[str, str]], today: date, units: Optional[Dict[Tuple[str, str], str]] = None,
) -> Dict[Tuple[str, str], List[Offer]]:
    """The offers for each ``(kind, group key)`` in ``wanted``; ``units`` are
    those of the groups that are not counted in the unit of their kind.

    From active shops only, and only products still in the shop. A product
    that is sold out stays, marked, so the page can say so.
    """
    groups = set(wanted)
    kinds = {kind for kind, _ in groups}
    found: Dict[Tuple[str, str], List[Offer]] = {one: [] for one in groups}
    if not groups:
        return found
    products = (
        db.query(SupplierProduct)
        .join(ScrapingSupplier, ScrapingSupplier.id == SupplierProduct.supplier_id)
        .filter(
            ScrapingSupplier.is_active.is_(True),
            SupplierProduct.disappeared_at.is_(None),
            SupplierProduct.taxonomy_category == "ingredients",
            SupplierProduct.taxonomy_subcategory.in_(
                [sub for sub, kind in KIND_OF_SUBCATEGORY.items() if kind in kinds]
            ),
        )
        .order_by(SupplierProduct.id)
    )
    for product in products:
        if equivalents.is_kit(product.name):
            continue
        kind = KIND_OF_SUBCATEGORY[product.taxonomy_subcategory]
        for match in equivalents.classify_product(kind, product.name, maker=product.manufacturer):
            if (kind, match.key) in groups:
                found[(kind, match.key)].append(
                    _offer(product, kind, match, today, (units or {}).get((kind, match.key), UNIT_OF_KIND[kind]))
                )
    for offers in found.values():
        offers.sort(key=lambda o: (o.price is None, o.price or 0, o.product_id))
    return found
