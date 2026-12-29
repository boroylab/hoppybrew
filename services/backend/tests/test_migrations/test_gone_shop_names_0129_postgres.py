"""``0129_gone_shop_names``: two empty columns; no order changes (#344)."""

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
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the 0129 tests",
)

REVISION = "0129_gone_shop_names"


def _migration():
    path = BACKEND / "migrations" / "versions" / ("%s.py" % REVISION)
    spec = importlib.util.spec_from_file_location("migration_0129", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PREVIOUS = _migration().down_revision


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_0129_%s" % uuid.uuid4().hex[:10]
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


NEW = {"gone_supplier_name", "gone_supplier_country"}
ROWS = "SELECT custom_name, quantity, order_cost, order_reference FROM wanted_items"


def test_sqlite_up_twice_and_down():
    migration = _migration()
    with create_engine("sqlite://").connect() as connection:
        def columns():
            return {c["name"] for c in inspect(connection).get_columns("wanted_items")}

        connection.execute(text(
            "CREATE TABLE wanted_items (id INTEGER PRIMARY KEY, custom_name VARCHAR(255), "
            "quantity FLOAT, order_cost NUMERIC(10, 2), order_reference VARCHAR(100))"
        ))
        connection.execute(text("INSERT INTO wanted_items VALUES (900, 'Malt', 2, 30.5, '1001')"))
        with Operations.context(MigrationContext.configure(connection)):
            for _ in range(2):
                migration.upgrade()
                assert NEW <= columns()
            connection.execute(text("UPDATE wanted_items SET gone_supplier_name = 'Shop A'"))
            for _ in range(2):
                migration.downgrade()
                assert not NEW & columns()
        assert connection.execute(text(ROWS)).all() == [("Malt", 2, 30.5, "1001")]


@needs_postgres
def test_postgres_up_twice_and_down(pg_engine):
    def columns():
        return {c["name"] for c in inspect(pg_engine).get_columns("wanted_items")}

    _alembic(pg_engine, "upgrade", PREVIOUS)
    with pg_engine.begin() as connection:
        connection.execute(text(
            "INSERT INTO wanted_items (custom_name, quantity, order_cost, order_reference, status) "
            "VALUES ('Malt', 2, 30.5, '1001', 'received')"
        ))
    assert not NEW & columns()
    _alembic(pg_engine, "upgrade", REVISION)
    assert NEW <= columns()
    _alembic(pg_engine, "stamp", PREVIOUS)
    _alembic(pg_engine, "upgrade", REVISION)
    for _ in range(2):
        _alembic(pg_engine, "downgrade", PREVIOUS)
        assert not NEW & columns()
    with pg_engine.connect() as connection:
        name, quantity, cost, reference = connection.execute(text(ROWS)).one()
    assert (name, quantity, float(cost), reference) == ("Malt", 2, 30.5, "1001")
