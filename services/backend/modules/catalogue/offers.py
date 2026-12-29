"""What one listing offers: how much is in the pack, its form, its harvest, its
best-before date, its maker, and which product it is.

Read once, when the listing is written (``supplier_products.offer_facts``), so
that thousands of prices can be put next to each other without reading a name
again. Prices and stock are not in it, but for the other packs a shop sells on
the same page: those have no row of their own.

Pure functions over a row; no database.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

from modules.catalogue.category import INGREDIENTS
from modules.catalogue.identity import ingredient
from modules.catalogue.similar import amounts
from modules.make_it_mine import equivalents
from modules.make_it_mine.offers import best_before_in, harvest_year_of, is_liquid_yeast, named_size
from modules.product_words import Reading
from modules.wanted_item_cost import pack_size_in

#: Sold by weight, volume or number, so a price says nothing without the pack.
MEASURED = (INGREDIENTS - {"beer-kits"}) | {"cleaners-sanitisers", "caps-closures"}
_SEVERAL = re.compile(r"\d\s*[x\u00d7]\s*\d", re.I)
_PELLETS, _CONES, _CRYO = "pellets", "cones", "cryo"
_HOP_FORMS = {"Pellets": _PELLETS, "Whole cones": _CONES, "Cryo": _CRYO}


def _pack(row: Any, subcategory: Optional[str]) -> Tuple[Dict[str, float], bool]:
    """One pack, as ``{"g": 100}``, ``{"ml": 500}`` or ``{"pcs": 100}``, and
    whether it is sold loose. Empty when nothing says."""
    if subcategory not in MEASURED:
        return {}, False
    named = named_size(row.name)
    if subcategory != "caps-closures":
        grams, written = pack_size_in(row, "g"), named.kilos and named.kilos * 1000
        if not grams or written and _SEVERAL.search(row.name) and written > grams:
            grams = written or grams  # "3 x 100 g", which the shop's own field has as 100 g.
        if grams:
            return {"g": round(grams, 3)}, False
        ml = pack_size_in(row, "ml") or named.litres and named.litres * 1000
        if ml:
            return {"ml": round(ml, 3)}, False
    pieces = amounts(row.name).get("pcs", frozenset())
    if len(pieces) == 1:
        return {"pcs": next(iter(pieces))}, False
    if subcategory == "malts" and not (named.unclear or named.batch):
        # A malt with no size anywhere is priced by the kilogram.
        return {"g": 1000.0}, True
    return {}, False


def _more_packs(row: Any, own: Dict[str, float]) -> List[Dict[str, Any]]:
    """The other packs on the same page of the shop."""
    data = row.product_data if isinstance(row.product_data, dict) else {}
    price = float(row.price) if row.price else None
    packs = []
    for variant in data.get("variants") or []:
        if not isinstance(variant, dict) or not isinstance(variant.get("price"), (int, float)) or variant["price"] <= 0:
            continue
        label = str(variant.get("label") or "").strip()
        sizes = amounts(str(variant.get("size") or "") or label)
        size = next(({unit: next(iter(values))} for unit, values in sizes.items() if len(values) == 1), None)
        if size is None and sizes:
            continue
        packs.append((size, label, variant))
    # One of them is the listing itself: the one of its size, and of its price when
    # there are more. A price that was corrected since is still that one's.
    same_size = [pack for pack in packs if (pack[0] or own) == own]
    itself = next(
        (pack for pack in same_size if price is None or abs(pack[2]["price"] - price) < 0.005),
        same_size[0] if same_size else None)
    found: List[Dict[str, Any]] = []
    for pack in packs:
        size, label, variant = pack
        if pack is itself:
            continue
        one: Dict[str, Any] = {
            "pack": size or own, "price": float(variant["price"]), "in_stock": variant.get("in_stock") is not False}
        if label and size is None:
            one["label"] = label[:60]
        if one not in found:
            found.append(one)
    return found


@lru_cache(maxsize=1)
def _maltsters() -> Dict[str, str]:
    return {
        equivalents.norm(maker): maker
        for entry in equivalents.table()["fermentables"] for maker, *_ in entry["members"]
        if maker.lower() not in ("generic", "candi syrup")
    }


def _maker(row: Any, subcategory: Optional[str], identity) -> Optional[str]:
    if identity and identity.maker:
        return identity.maker
    if subcategory in ("malts", "sugars-extracts"):
        name = f" {equivalents.norm(row.manufacturer)} {equivalents.norm(row.name)} "
        for norm in sorted(_maltsters(), key=len, reverse=True):
            if f" {norm} " in name:
                return _maltsters()[norm]
    maker = (row.manufacturer or "").strip() or None
    # A shop that names one maltster for everything it sells.
    return None if subcategory == "hops" and maker and equivalents.norm(maker).split()[0] in _maltsters() else maker


def offer_facts(row: Any, subcategory: Optional[str], reading: Reading) -> Dict[str, Any]:
    """The facts of one listing, without what it does not say."""
    pack, loose = _pack(row, subcategory)
    liquid = is_liquid_yeast(row) if subcategory == "yeast" else None
    identity = ingredient(row.name, subcategory, row.manufacturer, reading, liquid) \
        if subcategory in INGREDIENTS else None
    facts: Dict[str, Any] = {"pack": pack, "maker": _maker(row, subcategory, identity)}
    if loose:
        facts["loose"] = True
    more = _more_packs(row, pack)
    if more:
        facts["more"] = more
    if subcategory == "hops":
        forms = reading.props.get("form", ())
        facts["form"] = _HOP_FORMS.get(forms[0]) if len(forms) == 1 else None
        facts["harvest"] = harvest_year_of(row)
    elif subcategory == "yeast":
        facts["form"] = None if liquid is None else "liquid" if liquid else "dry"
    if subcategory in INGREDIENTS:
        best_before = best_before_in(row.name)
        facts["best_before"] = best_before.isoformat() if best_before else None
    if identity:
        facts["product"] = {
            "key": identity.key, "title": identity.title, "level": identity.level, "maker": identity.maker}
    return {name: value for name, value in facts.items() if value not in (None, {}, [])}
