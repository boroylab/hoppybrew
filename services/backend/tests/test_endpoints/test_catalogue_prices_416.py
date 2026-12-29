"""Whose price is the lowest, what the list shows under its filters, what a
search finds, and what goes on the shopping list (#416). Invented names."""

from datetime import datetime

import pytest

from Database.Models.Suppliers import ScrapingSupplier
from tests.test_endpoints.test_catalogue_api_416 import _browse, _listing, _page, _regroup, _shop, _titles

PACKS = [{"label": "100 g", "size": "100g", "price": 6.9, "in_stock": True},
         {"label": "250 g", "size": "250g", "price": 12.5, "in_stock": True}]


def _in_section(path):
    return {"product_data": {"shop_category_path": path}}


def _paged_hop(db, **fields):
    row = _listing(db, _shop(db, "one"), "Citra 100 g", 6.9, product_data={"variants": PACKS}, package_size="100g",
                   package_unit="g", package_size_value=100, **fields)
    _regroup(db)
    return row


# --- The lowest price ---


def test_a_price_that_is_corrected_is_the_only_one(client, db_session):
    row = _paged_hop(db_session)
    assert client.put(f"/supplier-products/{row.id}", json={"price": 9.9}).status_code == 200
    assert sorted(offer["price"] for offer in _page(client, row.id)["offers"]) == [9.9, 12.5]


def test_a_deactivated_shop_is_shown_but_is_not_the_lowest(client, db_session):
    one, closed = _shop(db_session, "one"), _shop(db_session, "closed")
    row = _listing(db_session, one, "Citra pellets 100 g", 7)
    _listing(db_session, closed, "Citra hops 100 g", 2)
    alone = _listing(db_session, closed, "Mosaic 100 g", 3)
    db_session.get(ScrapingSupplier, closed).is_active = False
    _regroup(db_session)
    card = next(one for one in _browse(client)["products"] if one["title"] == "Citra")
    assert (card["lowest"]["price"], card["shops"], card["priced_shops"], card["shop"]) == (7, 1, 1, "one")
    page = _page(client, row.id)
    assert [(offer["shop"], offer["inactive"], offer["lowest"]) for offer in page["offers"]] == [
        ("one", False, True), ("closed", True, False)]
    assert {one["shop"]: one["inactive"] for one in page["listings"]} == {"one": False, "closed": True}
    # What nobody else sells keeps its last price, and is not known to be in stock.
    assert _page(client, alone.id)["lowest"]["price"] == 3
    assert _titles(_browse(client, in_stock=True)) == ["Citra"]


def test_what_a_shop_took_off_is_not_the_lowest(client, db_session):
    one, two = _shop(db_session, "one"), _shop(db_session, "two")
    gone = _listing(db_session, one, "Citra pellets 100 g", 2)
    _listing(db_session, two, "Citra hops 100 g", 6, in_stock=False)
    gone.disappeared_at = datetime(2026, 1, 1)
    _regroup(db_session)
    page = _page(client, gone.id)
    assert (page["lowest"]["price"], page["shops"]) == (6, 1)
    assert [(offer["price"], offer["gone"]) for offer in page["offers"]] == [(6, False), (2, True)]


def test_half_a_kilo_and_a_thousand_caps_have_their_price(client, db_session):
    one, two = _shop(db_session, "one"), _shop(db_session, "two")
    half = _listing(db_session, one, "Slad plzeňský 1/2 kg", 1.5, category="malt")
    kilo = _listing(db_session, two, "Pilsner malt 1 kg", 1.9, category="malt")
    caps = _listing(db_session, one, "Crown caps 26 mm 1.000 Stück", 12, category="equipment")
    _regroup(db_session)
    page = _page(client, half.id)
    assert page["lowest"]["listing_id"] == kilo.id
    assert {offer["listing_id"]: offer["per_eur"] for offer in page["offers"]} == {half.id: 3.0, kilo.id: 1.9}
    assert _page(client, caps.id)["lowest"]["per_eur"] == 1.2


# --- The list ---


def test_no_longer_sold_is_what_no_shop_sells(client, db_session):
    one, two = _shop(db_session, "one"), _shop(db_session, "two")
    gone = _listing(db_session, one, "Citra pellets 100 g", 7)
    _listing(db_session, two, "Citra hops 100 g", 6)
    also = _listing(db_session, one, "Mosaic 100 g", 7)
    gone.disappeared_at = also.disappeared_at = datetime(2026, 1, 1)
    _regroup(db_session)
    assert _titles(_browse(client)) == ["Citra"]
    assert _titles(_browse(client, gone=True)) == ["Mosaic"]


def test_in_stock_with_a_shop_is_in_stock_there(client, db_session):
    one, two = _shop(db_session, "one"), _shop(db_session, "two")
    _listing(db_session, one, "Citra 100 g", 7, in_stock=False)
    _listing(db_session, two, "Citra hops 100 g", 6)
    _regroup(db_session)
    assert _browse(client, in_stock=True)["total"] == _browse(client, supplier_id=two, in_stock=True)["total"] == 1
    assert _browse(client, supplier_id=one, in_stock=True)["total"] == 0


def test_two_sizes_of_a_thing_have_two_titles(client, db_session):
    shop = _shop(db_session, "one")
    names = ["CO2 bottle filled 2 kg", "CO2 bottle filled 5 kg", "Digital scale 40 kg", "Digital scale 5 kg"]
    for name in names:
        _listing(db_session, shop, name, 10, category="equipment")
    _regroup(db_session)
    assert _titles(_browse(client, sort="name")) == names


# --- The search ---


@pytest.mark.parametrize("typed, name, category", [
    ("citra 100g", "Citra 100 g", "hop"),
    ("citra pellets", "Chmeľ Citra pelety 100 g", "hop"),
    ("mosaic pelety", "Mosaic pellets 100 g", "hop"),
    ("EKG", "East Kent Golding 100 g", "hop"),
    ("EKG 100 g", "East Kent Golding 100 g", "hop"),
    ("eldorado", "El Dorado pellets 100 g", "hop"),
    ("hbc586", "HBC 586 pellets 100 g", "hop"),
    ("slad 5kg", "Slad plzeňský 5 kg", "fermentable"),
    ("34/70 500g", "SafLager W-34/70 500 g", "yeast"),
    ("lager yeast", "SafLager W-34/70 11,5 g", "yeast"),
    ("bry97", "LalBrew BRY-97 11 g", "yeast"),
    ("chiller", "Špirálový chladič mladiny", "equipment"),
    ("stainless", "Nerezový hrniec 30 l", "equipment"),
])
def test_what_is_there_is_found(client, db_session, typed, name, category):
    _listing(db_session, _shop(db_session, "one"), name, 5, category=category)
    _regroup(db_session)
    assert _browse(client, q=typed)["answers"] == 1


WATER, CLEANING = _in_section("Suroviny > Úprava vody"), _in_section("Čistenie a sanitácia")


@pytest.mark.parametrize("typed, name, fields", [
    ("stainless", "Citra 100 g", {}),
    ("nerez", "Citra 100 g", {}),
    ("plast", "Beer tap chrome", {"category": "equipment"}),
    ("gypsum", "Chlorid vápenatý 100 g", {"category": "misc", **WATER}),
    ("gypsum", "Kyselina peroctová 15% 1 l", {"category": "misc", **CLEANING}),
    ("calcium chloride", "Lactic acid 80% 100 ml", {"category": "misc", **WATER}),
    ("chlorid vápenatý", "Síran vápenatý 100 g", {"category": "misc", **WATER}),
    ("lactic acid", "Citric acid 100 g", {"category": "misc", **WATER}),
    ("chemipro", "Star San 473 ml", {"category": "equipment"}),
    ("koriander", "Pomarančová kôra 50 g", {"category": "misc", **_in_section("Suroviny > Korenie")}),
    ("citra 100g", "Citra 1000 g", {}),
])
def test_what_was_not_typed_is_no_answer(client, db_session, typed, name, fields):
    _listing(db_session, _shop(db_session, "one"), name, 5, **{"category": "hop", **fields})
    _regroup(db_session)
    assert _browse(client, q=typed)["answers"] == 0


@pytest.mark.parametrize("typed", ["gypsum", "sadrovec", "síran vápenatý"])
def test_a_salt_is_found_in_every_language(client, db_session, typed):
    _listing(db_session, _shop(db_session, "one"), "Síran vápenatý 100 g", 5, category="misc", **WATER)
    _regroup(db_session)
    assert _browse(client, q=typed)["answers"] == 1


def test_an_acid_is_any_acid(client, db_session):
    shop = _shop(db_session, "one")
    for name in ("Lactic acid 80% 100 ml", "Citric acid 100 g", "Síran vápenatý 100 g"):
        _listing(db_session, shop, name, 5, category="misc", **WATER)
    _regroup(db_session)
    assert _browse(client, q="kyselina")["answers"] == 2


# --- The shopping list ---


def _wanted(client, row, **params):
    return client.post(f"/inventory/wanted/from-product/{row.id}", params=params)


def test_the_pack_that_is_shown_goes_on_the_list(client, db_session):
    row = _paged_hop(db_session)
    page = _page(client, row.id)
    lowest = page["lowest"]
    assert (lowest["price"], lowest["pack"]) == (12.5, {"g": 250})
    assert [offer["main"] for offer in page["offers"]] == [False, True]
    line = _wanted(client, row, pack_amount=250, pack_unit="g", quantity=2).json()
    assert (line["custom_name"], line["quantity"], line["unit"], float(line["estimated_cost"])) == (
        "Citra 250 g", 500, "g", 25.0)
    # The main size is counted in packs, as ever.
    for params in ({}, {"pack_amount": 100}):
        line = _wanted(client, row, **params).json()
        assert (line["custom_name"], line["quantity"], line["unit"], float(line["estimated_cost"])) == (
            None, 1, "pkg", 6.9)
    assert _wanted(client, row, pack_amount=300).status_code == 422


def test_of_one_size_twice_the_one_in_stock_goes_on_the_list(client, db_session):
    row = _paged_hop(db_session)
    sold_out = {"label": "250 g old", "size": "250g", "price": 9, "in_stock": False}
    row.product_data = {"variants": [*PACKS, sold_out]}
    _regroup(db_session)
    first = next(offer for offer in _page(client, row.id)["offers"] if offer["pack"] == {"g": 250})
    assert first["price"] == float(_wanted(client, row, pack_amount=250).json()["estimated_cost"]) == 12.5


def test_what_arrives_of_another_size_is_its_weight(client, db_session):
    row = _paged_hop(db_session)
    line = _wanted(client, row, pack_amount=250).json()
    done = client.post(f"/inventory/wanted/{line['id']}/receive", json={
        "received_quantity": 250, "unit": "g", "unit_cost": 0.05})
    assert done.status_code == 200, done.text
    item = client.get("/inventory/items", params={"product_id": row.id}).json()[0]
    assert float(item["current_stock"]) == 250


# --- What is at home ---


def _item(client, name, category="hop"):
    made = client.post("/inventory/items", json={"name": name, "category": category, "default_unit": "g"})
    assert made.status_code == 200, made.text


def test_a_stock_item_typed_by_hand_is_seen_on_the_products_page(client, db_session):
    row = _listing(db_session, _shop(db_session, "one"), "Citra 100 g", 7)
    tap = _listing(db_session, _shop(db_session, "two"), "Drevená debna", 7, category="equipment")
    _regroup(db_session)
    for name in ("Citra", "Chmeľ Citra pelety", "Mosaic", "Citra + Mosaic"):
        _item(client, name)
    _item(client, "Citra", "yeast")
    _item(client, "drevena debna", "equipment")

    def named(listing, **params):
        found = client.get("/inventory/items", params={"product_id": listing.id, **params}).json()
        return sorted(item["name"] for item in found)

    assert named(row, any_shop=True) == ["Chmeľ Citra pelety", "Citra"]
    assert named(tap, any_shop=True) == ["drevena debna"]
    assert named(row) == []
