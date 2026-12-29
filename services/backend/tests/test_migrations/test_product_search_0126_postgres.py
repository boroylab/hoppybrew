"""``0126_product_search``: every name is read, and nothing stands apart yet (#317)."""

from __future__ import annotations

import importlib.util
import os
import uuid
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")
BACKEND = Path(__file__).resolve().parents[2]

needs_postgres = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the 0126 tests",
)

REVISION = "0126_product_search"


def _migration():
    path = BACKEND / "migrations" / "versions" / ("%s.py" % REVISION)
    spec = importlib.util.spec_from_file_location("migration_0126", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PREVIOUS = _migration().down_revision


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_0126_%s" % uuid.uuid4().hex[:10]
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text('CREATE DATABASE "%s"' % name))
    engine = create_engine(admin_url.set(database=name))
    try:
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :n AND pid <> pg_backend_pid()"
                ),
                {"n": name},
            )
            conn.execute(text('DROP DATABASE IF EXISTS "%s"' % name))
        admin.dispose()


def _alembic(engine, command_name, revision):
    from alembic import command
    from alembic.config import Config

    with engine.begin() as connection:
        config = Config()
        config.set_main_option("script_location", str(BACKEND / "migrations"))
        config.attributes["connection"] = connection
        getattr(command, command_name)(config, revision)


def test_this_revision_sits_right_after_its_parent():
    revisions = chain_revisions()
    assert revisions[revisions.index(REVISION) - 1] == PREVIOUS
    assert revisions.index(REVISION) <= revisions.index(chain_head())


@needs_postgres
def test_it_reads_the_names_there_are(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS)
    with pg_engine.begin() as conn:
        shop = conn.execute(text(
            "INSERT INTO scraping_suppliers (name, website_url, country_code, currency, is_active) "
            "VALUES ('Shop', 'https://shop.example', 'SK', 'EUR', true) RETURNING id"
        )).scalar()
        for name, sub in (("Ball lock narážač pivo 7/16", "couplers"), ("Neznáme", None)):
            conn.execute(text(
                "INSERT INTO supplier_products (supplier_id, product_url, name, currency, in_stock, "
                "match_status, manually_reviewed, taxonomy_subcategory, taxonomy_version) "
                "VALUES (:shop, :name, :name, 'EUR', true, 'pending', false, :sub, 1)"
            ), {"shop": shop, "name": name, "sub": sub})

    for _ in range(2):  # A second run changes nothing.
        with pg_engine.begin() as connection:
            module = _migration()
            module.op = Operations(MigrationContext.configure(connection))
            module.upgrade()
            rows = connection.execute(text(
                "SELECT search_reading, stands_apart FROM supplier_products ORDER BY id")).fetchall()
            assert rows[0][0]["kind"] == "disconnect" and rows[0][0]["props"]["side"] == ["Beer side"]
            assert rows[1][0] is None
            assert [row[1] for row in rows] == [False, False]
            assert connection.execute(text("SELECT tag FROM supplier_product_tags")).scalars().all() == ["liquid-side"]

    with pg_engine.begin() as connection:
        module.op = Operations(MigrationContext.configure(connection))
        module.downgrade()
    columns = {column["name"] for column in inspect(pg_engine).get_columns("supplier_products")}
    assert not columns & {"search_reading", "stands_apart"}
