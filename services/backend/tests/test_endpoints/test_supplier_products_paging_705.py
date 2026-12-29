"""Server-side paging, filters and sort of the product catalogue (#705).

After the whole-catalogue scrape (#690) there are about 8,000 supplier
products. The API filters (supplier, category family, availability, search),
sorts (name, price across currencies, supplier, category) and pages them.
"""

from datetime import datetime, timezone
from decimal import Decimal

import Database.Models.Suppliers as models


def _supplier(db, name, currency="EUR"):
    supplier = models.ScrapingSupplier(
        name=name, website_url=f"https://{name.lower()}.example", country_code="SK", currency=currency,
    )
    db.add(supplier)
    db.commit()
    return supplier


def _bulk(db, supplier_id, count, **fields):
    """``count`` products in one INSERT: fast enough for thousands."""
    db.bulk_insert_mappings(models.SupplierProduct, [
        {
            "supplier_id": supplier_id,
            "product_url": f"https://bulk.example/{supplier_id}/{i}",
            "name": f"Bulk product {supplier_id}-{i:05d}",
            "currency": "EUR",
            "in_stock": True,
            "match_status": "pending",
            "manually_reviewed": False,
            "product_data": {},
            **fields,
        }
        for i in range(count)
    ])
    db.commit()


def _product(db, supplier, name, **fields):
    row = models.SupplierProduct(
        supplier_id=supplier.id,
        product_url=f"https://shop.example/{supplier.id}/{name}",
        name=name,
        product_data={},
        **fields,
    )
    db.add(row)
    db.commit()
    return row


def _names(response):
    assert response.status_code == 200, response.text
    return [p["name"] for p in response.json()["products"]]


# ----------------------------------------------------------------------
# The plain list
# ----------------------------------------------------------------------


def test_every_product_can_be_paged_through_with_a_true_total(client, db_session):
    a = _supplier(db_session, "Example Homebrew Shop")
    b = _supplier(db_session, "Other Example Shop")
    _bulk(db_session, a.id, 1139)
    _bulk(db_session, b.id, 300)

    first = client.get("/supplier-products", params={"limit": 50, "skip": 0, "sort_by": "name"})
    last = client.get("/supplier-products", params={"limit": 50, "skip": 1400, "sort_by": "name"})
    one_shop = client.get("/supplier-products", params={"limit": 50, "supplier_id": a.id})

    assert first.json()["total"] == 1439
    assert len(first.json()["products"]) == 50
    assert len(last.json()["products"]) == 39
    assert one_shop.json()["total"] == 1139
    # Pages do not overlap.
    seen = set()
    for skip in range(0, 1439, 500):
        page = client.get("/supplier-products", params={"limit": 500, "skip": skip, "sort_by": "name"})
        ids = {p["id"] for p in page.json()["products"]}
        assert not ids & seen
        seen |= ids
    assert len(seen) == 1439


def test_the_order_without_a_sort_is_still_newest_first(client, db_session):
    shop = _supplier(db_session, "Shop")
    _product(db_session, shop, "Older", created_at=datetime(2026, 1, 1, tzinfo=timezone.utc))
    _product(db_session, shop, "Newer", created_at=datetime(2026, 6, 1, tzinfo=timezone.utc))

    assert _names(client.get("/supplier-products")) == ["Newer", "Older"]


def test_sort_by_name_either_way_ignores_case(client, db_session):
    shop = _supplier(db_session, "Shop")
    for name in ("citra", "Amarillo", "Mosaic"):
        _product(db_session, shop, name)

    assert _names(client.get("/supplier-products", params={"sort_by": "name"})) == ["Amarillo", "citra", "Mosaic"]
    assert _names(client.get(
        "/supplier-products", params={"sort_by": "name", "sort_order": "desc"}
    )) == ["Mosaic", "citra", "Amarillo"]


def test_sort_by_price_compares_currencies_and_puts_no_price_last(client, db_session):
    shop = _supplier(db_session, "Shop")
    # 3,000 HUF is about 7.8 EUR; 150 CZK about 5.9 EUR.
    _product(db_session, shop, "HUF 3000", price=Decimal("3000"), currency="HUF")
    _product(db_session, shop, "EUR 6.50", price=Decimal("6.50"), currency="EUR")
    _product(db_session, shop, "CZK 150", price=Decimal("150"), currency="CZK")
    _product(db_session, shop, "No price", price=None, currency="EUR")

    assert _names(client.get("/supplier-products", params={"sort_by": "price"})) == [
        "CZK 150", "EUR 6.50", "HUF 3000", "No price",
    ]
    assert _names(client.get("/supplier-products", params={"sort_by": "price", "sort_order": "desc"})) == [
        "HUF 3000", "EUR 6.50", "CZK 150", "No price",
    ]


def test_a_price_without_an_exchange_rate_is_last(client, db_session):
    shop = _supplier(db_session, "Shop")
    _product(db_session, shop, "Amber RON 2", price=Decimal("2"), currency="RON")
    _product(db_session, shop, "Brush EUR 6.50", price=Decimal("6.50"), currency="EUR")
    _product(db_session, shop, "Crown CZK 150", price=Decimal("150"), currency="CZK")

    for order, first in (("asc", ["Crown CZK 150", "Brush EUR 6.50"]), ("desc", ["Brush EUR 6.50", "Crown CZK 150"])):
        params = {"sort_by": "price", "sort_order": order}
        assert _names(client.get("/supplier-products", params=params)) == [*first, "Amber RON 2"]


def test_sort_by_supplier_uses_the_supplier_name(client, db_session):
    zeta = _supplier(db_session, "Zeta Malt")
    alpha = _supplier(db_session, "Alpha Hops")
    _product(db_session, zeta, "From Zeta")
    _product(db_session, alpha, "From Alpha")

    response = client.get("/supplier-products", params={"sort_by": "supplier"})

    assert _names(response) == ["From Alpha", "From Zeta"]
    assert response.json()["total"] == 2


def test_an_unknown_sort_is_refused(client):
    assert client.get("/supplier-products", params={"sort_by": "id; drop"}).status_code == 422
    assert client.get("/supplier-products", params={"sort_order": "up"}).status_code == 422


def test_category_filter_takes_the_whole_family(client, db_session):
    shop = _supplier(db_session, "Shop")
    _product(db_session, shop, "Scraped malt", category="fermentable")
    _product(db_session, shop, "Hand-made malt", category="malt")
    _product(db_session, shop, "Plural malt", category="Malts")
    _product(db_session, shop, "A hop", category="Hops")
    _product(db_session, shop, "Kit", category="equipment")

    malts = client.get("/supplier-products", params={"category": "malt", "sort_by": "name"})
    hops = client.get("/supplier-products", params={"category": "hop"})
    kit = client.get("/supplier-products", params={"category": "equipment"})

    assert _names(malts) == ["Hand-made malt", "Plural malt", "Scraped malt"]
    assert malts.json()["total"] == 3
    assert _names(hops) == ["A hop"]
    assert _names(kit) == ["Kit"]


def test_availability_filter(client, db_session):
    shop = _supplier(db_session, "Shop")
    gone_at = datetime(2026, 12, 1, tzinfo=timezone.utc)
    _product(db_session, shop, "In stock", in_stock=True)
    _product(db_session, shop, "Sold out", in_stock=False)
    _product(db_session, shop, "Gone", in_stock=False, disappeared_at=gone_at)

    def names(value):
        return sorted(_names(client.get("/supplier-products", params={"availability": value})))

    assert names("in_stock") == ["In stock"]
    assert names("out_of_stock") == ["Sold out"]
    assert names("gone") == ["Gone"]
    assert names("listed") == ["In stock", "Sold out"]
    assert client.get("/supplier-products", params={"availability": "maybe"}).status_code == 422
    # The older flag still works.
    assert sorted(_names(client.get("/supplier-products", params={"in_stock": "false"}))) == ["Gone", "Sold out"]


def test_search_and_supplier_and_price_range_combine(client, db_session):
    a = _supplier(db_session, "A")
    b = _supplier(db_session, "B")
    _product(db_session, a, "Pale Ale Malt", price=Decimal("2"))
    _product(db_session, a, "Pale Ale Malt 25 kg", price=Decimal("40"))
    _product(db_session, b, "Pale Ale Malt", price=Decimal("3"))
    _product(db_session, a, "Pilsner Malt", price=Decimal("2"))

    response = client.get("/supplier-products", params={
        "search": "pale malt", "supplier_id": a.id, "price_max": 10,
    })

    assert _names(response) == ["Pale Ale Malt"]
    assert response.json()["total"] == 1
    params = {"search": "pale", "price_min": 2.5, "sort_by": "price"}
    assert _names(client.get("/supplier-products", params=params)) == [
        "Pale Ale Malt", "Pale Ale Malt 25 kg",
    ]
