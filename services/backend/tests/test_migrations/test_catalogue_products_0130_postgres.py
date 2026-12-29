"""``0130_catalogue_products``: the listings are put together, and nothing a shop or a brewer said is lost."""

from __future__ import annotations

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.pool import StaticPool

from .chain import chain_head, chain_revisions
from .test_product_words_0128_postgres import _alembic, needs_postgres, pg_engine  # noqa: F401

REVISION = "0130_catalogue_products"
PREVIOUS = "0129_gone_shop_names"
ROWS = (
    (1, "CITRA Pelety 100 g", "hop", "hops"), (2, "Citra Hopfen 250 g", "hop", "hops"),
    (1, "Mladinový koncentrát na svetlý ležiak 1,7 kg", "fermentable", "sugars-extracts"),
    (1, "Not yet read", "other", None),
)


def test_this_revision_sits_right_after_its_parent():
    revisions = chain_revisions()
    assert revisions[revisions.index(REVISION) - 1] == PREVIOUS
    assert revisions.index(REVISION) <= revisions.index(chain_head())


def _seed(conn):
    for shop in (1, 2):
        conn.execute(text(
            "INSERT INTO scraping_suppliers (id, name, website_url, country_code, currency, is_active) "
            "VALUES (:id, :name, 'https://shop.example', 'SK', 'EUR', true)"), {"id": shop, "name": f"Shop {shop}"})
    for number, (shop, name, category, sub) in enumerate(ROWS, start=1):
        conn.execute(text(
            "INSERT INTO supplier_products (id, supplier_id, product_url, name, category, currency, price, in_stock, "
            "match_status, manually_reviewed, taxonomy_subcategory, taxonomy_version, stands_apart, last_seen_at) "
            "VALUES (:id, :shop, :name, :name, :category, 'EUR', 4.5, true, 'pending', false, :sub, 3, false, "
            "'2026-12-01 00:00:00+00')"),
            {"id": number, "shop": shop, "name": name, "category": category, "sub": sub})


def _check(conn):
    rows = conn.execute(text(
        "SELECT name, price, taxonomy_subcategory, taxonomy_version, catalogue_product_id, "
        "CAST(last_seen_at AS TEXT) AS seen FROM supplier_products ORDER BY id")).fetchall()
    assert [row.name for row in rows] == [name for _, name, _, _ in ROWS]
    assert {float(row.price) for row in rows} == {4.5} and all(row.seen.startswith("2026-12-01") for row in rows)
    assert rows[0].catalogue_product_id == rows[1].catalogue_product_id is not None
    assert rows[2].taxonomy_subcategory == "beer-kits"
    assert conn.execute(text("SELECT key, title FROM catalogue_products")).fetchall() == [("hop:citra", "Citra")]


@needs_postgres
def test_it_puts_the_shops_listings_together_and_can_be_taken_back(pg_engine):  # noqa: F811
    _alembic(pg_engine, "upgrade", PREVIOUS)
    with pg_engine.begin() as conn:
        _seed(conn)
    _alembic(pg_engine, "upgrade", REVISION)
    with pg_engine.connect() as conn:
        _check(conn)
    _alembic(pg_engine, "downgrade", PREVIOUS)
    look = inspect(pg_engine)
    assert not look.has_table("catalogue_products")
    assert not {"catalogue_product_id", "offer_facts"} & {c["name"] for c in look.get_columns("supplier_products")}
    with pg_engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM supplier_products")).scalar() == len(ROWS)
    _alembic(pg_engine, "upgrade", REVISION)
    with pg_engine.connect() as conn:
        _check(conn)


def test_the_data_step_on_sqlite():
    import importlib

    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    from database import Base

    engine = create_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        _seed(conn)
        module = importlib.import_module(f"migrations.versions.{REVISION}")
        module.op = Operations(MigrationContext.configure(conn))
        module.upgrade()
        module.upgrade()  # Again: the same.
    with engine.connect() as conn:
        _check(conn)
