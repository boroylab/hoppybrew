"""The catalogue by our own categories and tags (#711).

``GET /supplier-products`` filters by ``group`` (our top category),
``subcategory`` and ``tag`` (repeatable, all must match), and every product
says its category, subcategory and tags. A product created or edited
through the API is classified too.
"""

import Database.Models.Suppliers as models
from modules.product_taxonomy_service import apply_taxonomy


def _supplier(db, name="Example Homebrew Shop"):
    supplier = models.ScrapingSupplier(name=name, website_url="https://shop.example", country_code="SK")
    db.add(supplier)
    db.commit()
    return supplier


def _product(db, supplier, name, category="equipment", path=None, **fields):
    row = models.SupplierProduct(
        supplier_id=supplier.id,
        product_url=f"https://shop.example/{abs(hash(name))}",
        name=name,
        category=category,
        product_data={"shop_category_path": path} if path else {},
        **fields,
    )
    apply_taxonomy(row)
    db.add(row)
    db.commit()
    return row


def _catalogue(db):
    shop = _supplier(db)
    fermenter_acc = "Kvasenie a ležanie > Príslušenstvo ku kvasným nádobám"
    return {
        "gasket15": _product(db, shop, "Silikónové tesnenie pre Tri Clamp 1,5″ (50,5 mm)", path=fermenter_acc),
        "clamp15": _product(db, shop, "Objímka Tri-Clamp 1,5″ (50,5 mm) z nerezu", path=fermenter_acc),
        "clamp2": _product(db, shop, "Objímka Tri-Clamp 2″ (64 mm) z nerezu", path=fermenter_acc),
        "coupler": _product(db, shop, "Narážač Ball Lock so závitom 7/16, plynová strana, nerez",
                            path="Čapovanie > Narážače pre kyvety"),
        "citra50": _product(db, shop, "Chmeľ Citra, granule 50 g", category="hop", path="Suroviny > Chmeľ",
                            package_size="50", package_unit="g", price=3),
        "citra100": _product(db, shop, "Chmeľ Citra, granule 100 g", category="hop", path="Suroviny > Chmeľ",
                             package_size="100", package_unit="g", price=5),
    }


def _names(response):
    assert response.status_code == 200, response.text
    return sorted(p["name"] for p in response.json()["products"])


def test_list_filters_by_group_subcategory_and_tags(client, db_session):
    rows = _catalogue(db_session)
    assert _names(client.get("/supplier-products", params={"group": "fittings"})) == sorted(
        [rows["clamp15"].name, rows["clamp2"].name])
    assert _names(client.get("/supplier-products", params={"subcategory": "seals"})) == [rows["gasket15"].name]
    assert _names(client.get("/supplier-products", params={"tag": "tc-1.5"})) == sorted(
        [rows["gasket15"].name, rows["clamp15"].name])
    # Several tags: all of them.
    both = client.get("/supplier-products", params=[("tag", "tc-1.5"), ("tag", "silicone")])
    assert _names(both) == [rows["gasket15"].name]
    assert client.get("/supplier-products", params={"tag": "tc-1.5", "group": "fittings"}).json()["total"] == 1


def test_each_product_says_its_category_and_tags(client, db_session):
    rows = _catalogue(db_session)
    body = client.get(f"/supplier-products/{rows['coupler'].id}").json()
    assert body["taxonomy_category"] == "kegging"
    assert body["taxonomy_subcategory"] == "couplers"
    assert body["tags"] == ["ball-lock", "gas-side", "mfl", "stainless"]
    listed = client.get("/supplier-products", params={"subcategory": "couplers"}).json()["products"]
    assert listed[0]["tags"] == ["ball-lock", "gas-side", "mfl", "stainless"]


def test_section_sort_follows_the_tree(client, db_session):
    _catalogue(db_session)
    body = client.get("/supplier-products", params={"sort_by": "section"}).json()
    subs = [p["taxonomy_subcategory"] for p in body["products"]]
    assert subs == ["hops", "hops", "couplers", "tri-clamp", "tri-clamp", "seals"]


def test_a_product_made_or_edited_through_the_api_is_classified(client, db_session):
    shop = _supplier(db_session)
    created = client.post("/supplier-products", json={
        "supplier_id": shop.id, "name": "Objímka Tri-Clamp 2″ (64 mm) z nerezu",
        "product_url": "https://shop.example/clamp", "category": "equipment",
    })
    assert created.status_code == 200, created.text
    assert created.json()["taxonomy_subcategory"] == "tri-clamp"
    assert "tc-2" in created.json()["tags"]
    edited = client.put(f"/supplier-products/{created.json()['id']}", json={"name": "Chemipro OXI 750 g"})
    assert edited.status_code == 200, edited.text
    assert edited.json()["taxonomy_subcategory"] == "cleaners-sanitisers"
    assert edited.json()["tags"] == []


def test_unknown_filters_find_nothing_rather_than_fail(client, db_session):
    _catalogue(db_session)
    response = client.get("/supplier-products", params={"group": "nonsense", "tag": "nope"})
    assert response.status_code == 200
    assert response.json()["total"] == 0
