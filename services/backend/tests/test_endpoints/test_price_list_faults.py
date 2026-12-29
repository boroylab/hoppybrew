"""Price lists: the currency of a price, one bad row, sizes behind one url,
a product that is sold again, and the price history."""

import io
import os
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

import Database.Models as models  # noqa: F401  every table
from database import Base
from Database.Models.Suppliers.supplier import ProductPriceHistory, ScrapingSupplier, SupplierProduct
from Database.timestamps import utc_now
from modules import supplier_service

HEADER = "name,price,currency,url,sku\n"


def _shop(db, currency="EUR", name="Example Shop"):
    shop = ScrapingSupplier(name=name, website_url="https://shop.example", country_code="CZ", currency=currency)
    db.add(shop)
    db.commit()
    return shop


def _import(client, shop, text_, header=HEADER):
    answer = client.post(
        f"/suppliers/{shop.id}/import-csv",
        files={"file": ("list.csv", io.BytesIO((header + text_).encode()), "text/csv")},
    )
    assert answer.status_code == 200, answer.text
    return answer.json()


def _products(db, shop):
    db.expire_all()
    rows = db.query(SupplierProduct).filter_by(supplier_id=shop.id).order_by(SupplierProduct.id)
    return [(p.name, p.price if p.price is None else float(p.price), p.currency) for p in rows]


@pytest.mark.parametrize("shop, price, column, stored", [
    ("CZK", "849", "", (849.0, "CZK")),
    ("EUR", "849 Kč", "", (849.0, "CZK")),
    ("EUR", "849", "Kč", (849.0, "CZK")),
    ("CZK", "12.50 €", "", (12.5, "EUR")),
    ("EUR", "49.90 zł", "", (49.9, "PLN")),
    ("CZK", "3 490 Ft", "HUF", (3490.0, "HUF")),
    # There are no parts of a forint: the mark groups the thousands.
    ("CZK", "2.490 Ft", "", (2490.0, "HUF")),
    ("HUF", "49.900", "", (49900.0, "HUF")),
    ("HUF", "12.50", "", (12.5, "HUF")),
    ("DKK", "99 kr.", "", (99.0, "DKK")),
    ("CZK", "10", "eur", (10.0, "EUR")),
    # A word that is no currency says nothing.
    ("CZK", "10 kus", "", (10.0, "CZK")),
])
def test_a_price_is_in_the_currency_the_list_means(client, db_session, shop, price, column, stored):
    supplier = _shop(db_session, shop)
    body = _import(client, supplier, f"Malt,{price},{column},https://shop.example/a,A\n")
    assert body["errors"] == []
    assert _products(db_session, supplier) == [("Malt", *stored)]


@pytest.mark.parametrize("price, column", [("99 kr", ""), ("99", "korun"), ("99 Kč", "EUR")])
def test_a_currency_nobody_can_tell_is_said_and_the_old_price_stays(client, db_session, price, column):
    shop = _shop(db_session)
    _import(client, shop, "Malt,4.00,CZK,https://shop.example/a,A\n")
    body = _import(client, shop, f"Malt,{price},{column},https://shop.example/a,A\n")
    assert body["errors"] == [f'Row 2: Could not read the price "{f"{price} {column}".strip()}" of "Malt"']
    assert _products(db_session, shop) == [("Malt", 4.0, "CZK")]


def test_two_sizes_behind_one_url_do_not_overwrite_each_other(client, db_session):
    shop = _shop(db_session)
    rows = "Hop 100 g,5.00,EUR,https://shop.example/hop,\nHop 1 kg,39.00,EUR,https://shop.example/hop,\n"
    body = _import(client, shop, rows)
    assert (body["imported"], body["updated"], body["total_errors"]) == (1, 0, 1)
    assert "Hop 1 kg" in body["errors"][0] and "Hop 100 g" in body["errors"][0]
    assert _products(db_session, shop) == [("Hop 100 g", 5.0, "EUR")]


def test_the_name_says_which_of_the_sizes_behind_one_url(client, db_session):
    shop = _shop(db_session)
    _import(client, shop, (
        "Hop 100 g,5.00,EUR,https://shop.example/hop,S\n"
        "Hop 1 kg,39.00,EUR,https://shop.example/hop,L\n"))
    body = _import(
        client, shop, "Hop 1 kg,35.00,EUR,https://shop.example/hop,\nHop 250 g,9.00,EUR,https://shop.example/hop,\n")
    assert (body["updated"], body["total_errors"]) == (1, 1)
    assert _products(db_session, shop) == [("Hop 100 g", 5.0, "EUR"), ("Hop 1 kg", 35.0, "EUR")]


def test_a_list_that_gets_skus_later_makes_no_second_product(client, db_session):
    shop = _shop(db_session)
    _import(client, shop, "Malt,4.00,EUR,https://shop.example/a,\n")
    body = _import(client, shop, "Malt,5.00,EUR,https://shop.example/a,A7\n")
    assert (body["imported"], body["updated"]) == (0, 1)
    assert _products(db_session, shop) == [("Malt", 5.0, "EUR")]


def test_a_product_in_the_list_again_is_sold_again(client, db_session):
    shop = _shop(db_session)
    _import(client, shop, "Malt,4.00,EUR,https://shop.example/a,A\n")
    product = db_session.query(SupplierProduct).one()
    product.disappeared_at, product.in_stock = utc_now(), False
    db_session.commit()
    _import(client, shop, "Malt,4.00,EUR,https://shop.example/a,A\n")
    db_session.expire_all()
    assert (product.disappeared_at, product.in_stock) == (None, True)


def test_a_price_from_a_list_is_in_the_price_history(client, db_session):
    shop = _shop(db_session)
    for price in ("4.00", "4.00", "5.00"):
        _import(client, shop, f"Malt,{price},EUR,https://shop.example/a,A\n")
    history = db_session.query(ProductPriceHistory).order_by(ProductPriceHistory.id).all()
    assert [(float(h.price), h.source) for h in history] == [(4.0, "import"), (5.0, "import")]


def test_the_price_per_gram_follows_an_imported_price(client, db_session):
    shop = _shop(db_session)
    sack = SupplierProduct(
        supplier_id=shop.id, name="Malt 25 kg", product_url="https://shop.example/a", external_product_id="A",
        price=25, currency="EUR", package_size="25kg", package_unit="kg", package_size_value=25000,
        price_per_unit=0.001,
    )
    db_session.add(sack)
    db_session.commit()
    _import(client, shop, "Malt 25 kg,50.00,EUR,https://shop.example/a,A\n")
    db_session.expire_all()
    assert (float(sack.price), float(sack.price_per_unit)) == (50.0, 0.002)


LONG = "x" * 1200


def _one_bad_row(db):
    """A file with rows PostgreSQL refuses, between good ones."""
    shop = _shop(db)
    rows = supplier_service.parse_csv_rows((
        "name,price,url,sku,manufacturer,image_url\n"
        "First,1.00,https://shop.example/1,1,,\n"
        f"{LONG},2.00,https://shop.example/2,2,{LONG},https://shop.example/{LONG}\n"
        f"Far away,3.00,https://shop.example/{LONG},3,,\n"
        "Too dear,999999999999.00,https://shop.example/4,4,,\n"
        "Last,5.00,https://shop.example/5,5,,\n"
    ).encode(), 100, shop.currency)
    # A field the checks do not know, refused by PostgreSQL itself.
    rows.append({**rows[0], "name": "Odd", "url": "https://shop.example/6", "sku": "6", "stock_quantity": 10 ** 12})
    rows.append({**rows[0], "name": "After it", "url": "https://shop.example/7", "sku": "7"})
    imported, _, errors = supplier_service.import_rows(db, shop, rows, start=2)
    return imported, errors, [p[0] for p in _products(db, shop)]


def test_one_bad_row_does_not_take_the_file_with_it(db_session):
    imported, errors, names = _one_bad_row(db_session)
    assert {"First", LONG[:500], "Too dear", "Last", "After it"} <= set(names)
    assert "Far away" not in names
    assert any(error.startswith('Row 4: The url of "Far away" is longer than') for error in errors)
    assert any("999999999999" in error for error in errors)


@pytest.mark.skipif(not os.getenv("TEST_POSTGRES_URL"), reason="needs a PostgreSQL server")
def test_one_bad_row_does_not_take_the_file_with_it_on_postgres():
    url = make_url(os.environ["TEST_POSTGRES_URL"])
    name = f"hb_prices_{uuid.uuid4().hex[:10]}"
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    engine = create_engine(url.set(database=name))
    try:
        Base.metadata.create_all(engine)
        with Session(engine, autoflush=False) as db:
            imported, errors, names = _one_bad_row(db)
        assert imported == len(names) == 5
        assert 'Row 7: "Odd" could not be saved' in errors
        assert names[-1] == "After it"
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        admin.dispose()


@pytest.mark.parametrize("word, in_stock", [
    ("nie", False), ("NEPRAVDA", False), ("vypredané", False), ("Nein", False), ("nem", False), ("no", False),
    ("áno", True), ("PRAVDA", True), ("yes", True), ("12", True), ("", True),
])
def test_sold_out_in_the_language_of_the_list(client, db_session, word, in_stock):
    shop = _shop(db_session)
    answer = client.post(f"/suppliers/{shop.id}/import-csv", files={"file": (
        "list.csv", f"name,price,url,in_stock\nHops,3,https://shop.example/h,{word}\n".encode(), "text/csv")})
    assert answer.status_code == 200, answer.text
    assert db_session.query(SupplierProduct).one().in_stock is in_stock


def test_two_currencies_are_neither_a_pair_with_vat_nor_a_change_without_a_word(client, db_session):
    """100 CZK and 110 EUR of one product in one list are not a price with and without VAT."""
    supplier = _shop(db_session)
    url = "https://shop.example/a"
    _import(client, supplier, f"Malt,100,CZK,{url},A\nMalt,110,EUR,{url},A\n")
    db_session.expire_all()
    product = db_session.query(SupplierProduct).filter_by(supplier_id=supplier.id).one()
    assert (float(product.price), product.currency) == (110.0, "EUR")
    assert "pricing" not in (product.product_data or {})

    _import(client, supplier, f"Malt,120,CZK,{url},A\n")
    note = db_session.query(ProductPriceHistory).order_by(ProductPriceHistory.id.desc()).first().note
    assert note == "Price changed from 110.00 EUR to 120.00 CZK"
