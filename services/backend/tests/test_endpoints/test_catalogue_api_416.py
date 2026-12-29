"""One product for the listings of several shops, browsed and searched alike (#416)."""

from datetime import date, datetime

import Database.Models.Suppliers as models
from modules.catalogue.service import regroup
from modules.product_taxonomy_service import apply_taxonomy, reclassify
from modules.supplier_import import import_products


def _shop(db, name, currency="EUR"):
    supplier = models.ScrapingSupplier(name=name, website_url=f"https://{name}.example", country_code="SK")
    db.add(supplier)
    db.commit()
    return supplier.id


def _listing(db, shop, name, price=None, *, category="hop", currency="EUR", **fields):
    row = models.SupplierProduct(
        supplier_id=shop, product_url=f"https://shop.example/{shop}/{name}", name=name, category=category,
        price=price, currency=currency, **fields)
    apply_taxonomy(row)
    db.add(row)
    db.commit()
    return row


def _regroup(db):
    done = regroup(db)
    db.commit()
    return done


def _browse(client, **params):
    response = client.get("/supplier-products/catalogue", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def _page(client, listing_id):
    response = client.get(f"/supplier-products/{listing_id}/catalogue")
    assert response.status_code == 200, response.text
    return response.json()


def _titles(found):
    return [product["title"] for product in found["products"]]


def _catalogue(db):
    one, two, three = _shop(db, "one"), _shop(db, "two"), _shop(db, "three")
    rows = [
        _listing(db, one, "CITRA Pelety 100 g", 7.0), _listing(db, two, "Citra Hopfen 250 g", 15.0),
        _listing(db, three, "Citra pellets T90 100 g"),  # without a price
        _listing(db, one, "Mosaic pellets 100 g", 6.0),
        _listing(db, two, "Pilsner malt 1 kg", 1.9, category="malt"),
        _listing(db, two, "Beer kit Citra IPA 1,8 kg", 20.0, category="fermentable"),
    ]
    _regroup(db)
    return (one, two, three), rows


def test_browsing_and_searching_show_the_same_card(client, db_session):
    (one, two, three), rows = _catalogue(db_session)
    everything, searched = _browse(client), _browse(client, q="citra")
    assert everything["total"] == 4 and everything["tree"]["total"] == 4
    card = everything["products"][0]
    assert searched["products"][0] == card
    assert (card["title"], card["shops"], card["priced_shops"]) == ("Citra", 3, 2)
    # 15 for 250 g is less than 7 for 100 g.
    assert (card["lowest"]["price"], card["lowest"]["per"], card["lowest"]["per_eur"]) == (
        15.0, {"amount": 100, "unit": "g"}, 6.0)
    assert card["id"] == rows[1].id and card["lowest"]["shop"] == "two"
    # The hop first, then the kit that is named after it.
    assert _titles(searched)[0] == "Citra" and searched["total"] == 2


def test_the_filters_narrow_the_list_and_its_counts(client, db_session):
    (one, two, three), _ = _catalogue(db_session)
    assert _titles(_browse(client, subcategory="hops")) == ["Citra", "Mosaic"]
    assert _titles(_browse(client, group="ingredients", sort="name")) == [
        "Beer kit Citra IPA 1,8 kg", "Citra", "Mosaic", "Pilsner malt"]
    # The categories count what the search leaves, not what the category does.
    hops = _browse(client, q="citra", subcategory="hops")
    assert hops["total"] == 1 and hops["tree"]["total"] == 2
    # A shop's products, with the lowest price of all shops on the card.
    third = _browse(client, supplier_id=three)
    assert _titles(third) == ["Citra"] and third["products"][0]["lowest"]["price"] == 15.0
    assert _browse(client, supplier_id=three, priced=True)["total"] == 1
    assert _browse(client, skip=1, limit=1)["products"] == _browse(client)["products"][1:2]
    assert _browse(client, q="nothing like this")["products"] == []


def test_a_products_page_has_every_pack_of_every_shop(client, db_session):
    _, rows = _catalogue(db_session)
    pages = [_page(client, row.id) for row in rows[:3]]
    for page, row in zip(pages, rows):
        assert page["title"] == "Citra" and page["listing_id"] == row.id
        assert [(o["shop"], o["pack"], o["price"], o["lowest"]) for o in page["offers"]] == [
            ("two", {"g": 250.0}, 15.0, True), ("one", {"g": 100.0}, 7.0, False)]
        assert [(one["shop"], one["priced"]) for one in page["listings"]] == [
            ("one", True), ("two", True), ("three", False)]
    assert [one["title"] for one in pages[0]["replacements"]] == ["Mosaic"]
    assert client.get("/supplier-products/99999/catalogue").status_code == 404


def test_old_sold_out_and_brewery_packs_are_shown_but_are_not_the_lowest(client, db_session):
    one, two = _shop(db_session, "one"), _shop(db_session, "two")
    fresh = _listing(db_session, one, "Citra pellets 100 g", 7.0)
    old = _listing(db_session, two, f"Citra pellets {date.today().year - 4} 100 g", 2.0)
    past = _listing(db_session, two, f"Citra 100 g BBE 01.{date.today().year - 1}", 1.0)
    sold_out = _listing(db_session, two, "Citra hops 100 g", 3.0, in_stock=False)
    sack = _listing(db_session, two, "Citra pellets 5 kg", 200.0)
    _regroup(db_session)
    page = _page(client, fresh.id)
    assert page["lowest"]["listing_id"] == fresh.id
    said = {offer["listing_id"]: offer for offer in page["offers"]}
    assert said[old.id]["old"] and said[past.id]["past"] and not said[sold_out.id]["in_stock"]
    assert [offer["listing_id"] for offer in page["offers"]][:2] == [fresh.id, sack.id]


def test_a_hop_is_not_the_one_packers_and_a_yeast_is_its_makers(client, db_session):
    one, two = _shop(db_session, "one"), _shop(db_session, "two")
    hop = _listing(db_session, one, "Saaz pellets 100 g", 4.0, manufacturer="Test Packers")
    _listing(db_session, two, "Saaz 100 g", 4.5)
    yeast = _listing(db_session, one, "SafAle US-05 11,5 g", 4.0, category="yeast", manufacturer="Fermentis")
    _regroup(db_session)
    page = _page(client, hop.id)
    assert page["makers"] == [] and page["offers"][0]["maker"] == "Test Packers"
    assert _page(client, yeast.id)["makers"] == ["Fermentis"]


def test_prices_are_compared_in_one_currency(client, db_session):
    one, two = _shop(db_session, "one"), _shop(db_session, "two")
    _listing(db_session, one, "Citra 100 g", 7.0)
    czech = _listing(db_session, two, "Citra chmel 100 g", 100, currency="CZK")  # about 4 EUR
    unknown = _listing(db_session, two, "Citra pelety 100 g", 2, currency="RON")  # no rate: not the lowest
    _regroup(db_session)
    page = _page(client, czech.id)
    assert (page["lowest"]["price"], page["lowest"]["currency"]) == (100.0, "CZK")
    assert page["offers"][-1]["listing_id"] == unknown.id and page["offers"][-1]["eur"] is None


def test_not_the_same_stands_alone_and_comes_back(client, db_session):
    _, rows = _catalogue(db_session)
    assert client.put(f"/supplier-products/{rows[1].id}/apart", json={"apart": True}).status_code == 200
    page = _page(client, rows[1].id)
    assert page["apart"] and [one["listing_id"] for one in page["listings"]] == [rows[1].id]
    assert _page(client, rows[0].id)["shops"] == 2
    _regroup(db_session)
    assert _page(client, rows[1].id)["shops"] == 1
    assert client.put(f"/supplier-products/{rows[1].id}/apart", json={"apart": False}).status_code == 200
    assert _page(client, rows[1].id)["shops"] == 3


def test_what_the_shops_no_longer_sell_is_asked_for(client, db_session):
    _, rows = _catalogue(db_session)
    rows[3].disappeared_at = datetime(2026, 1, 1)
    db_session.commit()
    assert "Mosaic" not in _titles(_browse(client))
    gone = _browse(client, gone=True)
    assert _titles(gone) == ["Mosaic"] and gone["products"][0]["gone"]
    # Its page still opens, and says so.
    assert _page(client, rows[3].id)["listings"][0]["gone"]


def test_a_product_keeps_its_number_and_an_empty_one_goes(client, db_session):
    one, two, three = (_shop(db_session, name) for name in ("one", "two", "three"))
    names = ("Ball lock disconnect 7/16 liquid", "Naražeč Ball Lock 7/16 nápojový")
    first = _listing(db_session, one, names[0], 4.0, category="equipment")
    second = _listing(db_session, two, names[1], 4.2, category="equipment")
    for name in ("Keg 19 l", "Drip tray steel", "Bottle brush long", "Mash paddle wood", "Pump 230 V"):
        _listing(db_session, three, name, 10.0, category="equipment")
    _regroup(db_session)
    number = first.catalogue_product_id
    assert number and second.catalogue_product_id == number
    third = _listing(db_session, three, "Ball lock disconnect 7/16 liquid", 4.1, category="equipment")
    assert _regroup(db_session)["moved"] == 1
    assert {row.catalogue_product_id for row in (first, second, third)} == {number}
    assert _regroup(db_session) == {"products": 1, "added": 0, "removed": 0, "moved": 0}
    for row in (second, third):
        db_session.delete(row)
    db_session.commit()
    _regroup(db_session)
    assert first.catalogue_product_id is None
    assert db_session.query(models.CatalogueProduct).count() == 0


def test_a_listing_typed_in_finds_its_product_at_once(client, db_session):
    (one, _, _), rows = _catalogue(db_session)
    made = client.post("/supplier-products", json={
        "supplier_id": one, "product_url": "https://one.example/new", "name": "Citra cones 50 g", "category": "hop",
        "price": 4})
    assert made.status_code == 200, made.text
    page = _page(client, made.json()["id"])
    assert page["title"] == "Citra" and page["shops"] == 3 and len(page["listings"]) == 4
    # Another name, another product.
    assert client.put(f"/supplier-products/{made.json()['id']}", json={"name": "Mosaic 50 g"}).status_code == 200
    assert _page(client, made.json()["id"])["title"] == "Mosaic"


def test_an_import_puts_its_products_with_the_others(client, db_session):
    _, rows = _catalogue(db_session)
    other = _shop(db_session, "four")
    imported, _, errors = import_products(db_session, other, [
        {"name": "Citra pelety 100 g", "category": "hop", "price": 5.0, "url": "https://four.example/citra"}])
    db_session.commit()
    assert (imported, errors) == (1, [])
    assert _page(client, rows[0].id)["shops"] == 4


def test_a_product_in_the_wrong_section_of_a_shop_is_in_the_right_one_here(client, db_session):
    shop = _shop(db_session, "one")
    _listing(db_session, shop, "Mladinový koncentrát na svetlý ležiak 1,7 kg", 20.0, category="fermentable",
             product_data={"shop_category_path": "Suroviny > Cukry a koncentráty"})
    assert _titles(_browse(client, subcategory="beer-kits")) == ["Mladinový koncentrát na svetlý ležiak 1,7 kg"]


def test_the_shops_own_text_is_searched_when_no_name_has_the_words(client, db_session):
    shop = _shop(db_session, "one")
    _listing(db_session, shop, "Mosaic pellets 100 g", 6.0, description="Smells of blueberries")
    _regroup(db_session)
    found = _browse(client, q="blueberries")
    assert _titles(found) == ["Mosaic"] and found["answers"] == 0 and found["products"][0]["named"]


def test_the_listings_behind_the_list_are_what_an_export_writes(client, db_session):
    (one, _, _), rows = _catalogue(db_session)

    def listings(**params):
        response = client.get("/supplier-products/catalogue/listings", params=params)
        assert response.status_code == 200, response.text
        return response.json()

    assert listings() == [row.id for row in rows]
    assert listings(q="citra", subcategory="hops") == [row.id for row in rows[:3]]
    assert listings(subcategory="hops", supplier_id=one) == [rows[0].id, rows[3].id]


def test_the_stock_of_a_product_counts_whatever_shop_it_came_from(client, db_session):
    _, rows = _catalogue(db_session)
    for row in (rows[0], rows[1], rows[3]):
        assert client.post(f"/inventory/items/from-product/{row.id}").status_code == 200

    def stock(**params):
        items = client.get("/inventory/items", params={"product_id": rows[2].id, **params}).json()
        return [item["product_id"] for item in items]

    assert stock() == []
    assert sorted(stock(any_shop=True)) == [rows[0].id, rows[1].id]
    # A listing that belongs to no product has only its own.
    rows[3].catalogue_product_id = None
    db_session.commit()
    own = client.get("/inventory/items", params={"product_id": rows[3].id, "any_shop": True}).json()
    assert [item["product_id"] for item in own] == [rows[3].id]


def _two_disconnects(db):
    one, two = _shop(db, "one"), _shop(db, "two")
    rows = (_listing(db, one, "Naražeč Ball Lock 7/16 nápojový", 100, category="equipment", currency="CZK"),
            _listing(db, two, "Ball-lock italoldali csatlakozó 7/16", 9, category="equipment"))
    _regroup(db)
    return rows


def test_a_disconnect_is_one_product_in_every_language(client, db_session):
    czech, hungarian = _two_disconnects(db_session)
    assert "liquid-side" in czech.tags and "liquid-side" in hungarian.tags
    product, = _browse(client, q="liquid ball lock")["products"]
    assert product["shops"] == 2
    assert _page(client, czech.id)["lowest"]["listing_id"] == czech.id  # 100 CZK is about 4 EUR


def test_not_the_same_outlives_a_new_price_and_new_rules(client, db_session):
    czech, hungarian = _two_disconnects(db_session)
    client.put(f"/supplier-products/{hungarian.id}/apart", json={"apart": True})
    client.put(f"/supplier-products/{hungarian.id}", json={"price": 8})
    reclassify(db_session, everything=True)
    _regroup(db_session)
    assert _page(client, hungarian.id)["apart"] and _page(client, czech.id)["shops"] == 1
    assert client.put("/supplier-products/999999/apart", json={"apart": True}).status_code == 404


def test_a_row_of_older_rules_is_read_again(client, db_session):
    czech, _ = _two_disconnects(db_session)
    czech.search_reading, czech.taxonomy_version = None, 1
    db_session.commit()
    _regroup(db_session)
    assert _browse(client, q="liquid ball lock")["products"][0]["shops"] == 2


def test_the_brewers_own_name_finds_a_product(client, db_session):
    row = _listing(db_session, _shop(db_session, "one"), "Drevená debna", 20, category="equipment")
    _regroup(db_session)
    client.post(f"/supplier-products/{row.id}/add-alias", json={"alias": "vinobedna"})
    assert _browse(client, q="vinobedna")["total"] == 1


def test_a_pack_stored_in_kilograms_is_not_a_gram(client, db_session):
    # A product added from its address keeps "1 kg" as 1, in kg.
    one, two = _shop(db_session, "one"), _shop(db_session, "two")
    kilo = _listing(db_session, one, "Pilsner malt", 2, category="malt", package_size="1 kg", package_unit="kg",
                    package_size_value=1)
    sack = _listing(db_session, two, "Pilsner malt", 9, category="malt", package_size="5 kg", package_unit="kg",
                    package_size_value=5000)
    _regroup(db_session)
    page = _page(client, kilo.id)
    assert page["lowest"]["listing_id"] == sack.id
    assert sorted(offer["per_eur"] for offer in page["offers"]) == [1.8, 2.0]


def test_a_price_of_nothing_is_no_price(client, db_session):
    row = _listing(db_session, _shop(db_session, "one"), "Hustomer sklenený", 0, category="equipment")
    _regroup(db_session)
    assert _page(client, row.id)["lowest"] is None
    assert _browse(client, q="hydrometer", priced=True)["products"] == []


def test_the_same_figure_in_another_currency_is_another_price(client, db_session):
    row = _listing(db_session, _shop(db_session, "one"), "Citra 100 g", 100, currency="CZK")
    client.put(f"/supplier-products/{row.id}", json={"currency": "EUR"})
    client.put(f"/supplier-products/{row.id}", json={"currency": "EUR", "price": 100})
    kept = db_session.query(models.ProductPriceHistory).filter_by(product_id=row.id).all()
    assert [(float(one.price), one.currency) for one in kept] == [(100.0, "EUR")]
    assert "CZK to" in kept[0].note and kept[0].note.endswith("EUR")


def test_the_day_a_price_was_read_moves_only_with_the_price(client, db_session):
    row = _listing(db_session, _shop(db_session, "one"), "Citra 100 g", 7)
    row.last_seen_at = old = datetime(2026, 5, 7)
    db_session.commit()

    def read():
        return client.get(f"/supplier-products/{row.id}").json()["last_seen_at"][:10]

    client.put(f"/supplier-products/{row.id}", json={"manufacturer": "Somebody", "price": 7})
    client.post(f"/supplier-products/{row.id}/add-alias", json={"alias": "summer hop"})
    client.put(f"/supplier-products/{row.id}/apart", json={"apart": True})
    assert read() == old.date().isoformat()
    client.put(f"/supplier-products/{row.id}", json={"price": 8})
    assert read() > "2026-05-07"


def test_what_most_shops_call_it_comes_before_what_one_shop_calls_it(client, db_session):
    """"plzeňský slad" is pilsner malt, though one shop's dextrin malt is a "pilsner" too and more shops sell that."""
    shops = [_shop(db_session, name) for name in ("one", "two", "three")]
    for shop in shops:
        _listing(db_session, shop, "Weyermann Carapils 1 kg", 2.5, category="malt")
    _listing(db_session, shops[0], "slad BEST CARAMEL PILS 5 kg", 11.0, category="malt")
    for shop in shops[:2]:
        _listing(db_session, shop, "Plzeňský slad 1 kg", 1.5, category="malt")
    _regroup(db_session)
    assert _titles(_browse(client))[0].startswith("Dextrin malt")
    found = _titles(_browse(client, q="plzeňský slad"))
    assert found[0] == "Pilsner malt" and found[1].startswith("Dextrin malt")
