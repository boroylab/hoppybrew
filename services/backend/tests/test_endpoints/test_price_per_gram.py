"""The price of a gram follows the price and the size of the pack."""

import pytest

from Database.Models.Suppliers.supplier import ScrapingSupplier, SupplierProduct


def _sack(db):
    shop = ScrapingSupplier(name="Example Shop", website_url="https://shop.example", country_code="SK", currency="EUR")
    db.add(shop)
    db.flush()
    sack = SupplierProduct(
        supplier_id=shop.id, name="Malt 25 kg", product_url="https://shop.example/a", external_product_id="A",
        price=25, currency="EUR", package_size="25kg", package_unit="kg", package_size_value=25000,
        price_per_unit=0.001,
    )
    db.add(sack)
    db.commit()
    return shop, sack


@pytest.mark.parametrize("change", ["edit", "history", "add"])
def test_the_price_per_gram_follows_the_price(client, db_session, change):
    shop, sack = _sack(db_session)
    if change == "edit":
        assert client.put(f"/supplier-products/{sack.id}", json={"price": 50}).status_code == 200
    elif change == "history":
        assert client.post(f"/supplier-products/{sack.id}/price-history?price=50").status_code == 200
    else:
        assert client.post("/supplier-products", json={
            "supplier_id": shop.id, "name": "Malt 25 kg", "product_url": "https://shop.example/a", "price": 50,
        }).status_code == 200
    db_session.expire_all()
    assert (float(sack.price), float(sack.price_per_unit)) == (50.0, 0.002)


@pytest.mark.parametrize("typed, size, unit, a_gram", [
    ({"package_size": "5kg", "package_unit": "kg"}, 5000, "kg", 0.008),
    ({"package_size": "5", "package_unit": "kg"}, 5000, "kg", 0.008),
    # The form starts with kg: what is typed in the box counts.
    ({"package_size": "100g", "package_unit": "kg"}, 100, "g", 0.4),
    ({"package_size": "2,5 kg", "package_unit": "g"}, 2500, "kg", 0.016),
    ({"package_size": "10", "package_unit": "piece"}, 10, "piece", 4),
    ({"package_size": "a sack", "package_unit": "kg"}, None, "kg", None),
])
@pytest.mark.parametrize("new", [False, True])
def test_the_size_typed_in_is_the_size_it_is_priced_by(client, db_session, typed, size, unit, a_gram, new):
    shop, sack = _sack(db_session)
    if new:
        answer = client.post("/supplier-products", json={
            "supplier_id": shop.id, "name": "Hops", "product_url": "https://shop.example/new", "price": 40, **typed})
    else:
        answer = client.put(f"/supplier-products/{sack.id}", json={"price": 40, **typed})
    assert answer.status_code in (200, 201), answer.text
    got = answer.json()
    assert (got["package_size_value"] and float(got["package_size_value"])) == size
    assert got["package_unit"] == unit
    assert (got["price_per_unit"] and float(got["price_per_unit"])) == a_gram


def test_a_price_per_gram_without_a_size_goes_with_its_price(client, db_session):
    _, sack = _sack(db_session)
    sack.package_size_value = None
    db_session.commit()
    for body, left in (({"price": 25}, 0.001), ({"name": "Malt"}, 0.001), ({"price": 30}, None)):
        assert client.put(f"/supplier-products/{sack.id}", json=body).status_code == 200
        db_session.expire_all()
        assert (sack.price_per_unit and float(sack.price_per_unit)) == left
