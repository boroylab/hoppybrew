"""What ``0116_purchase_original_cost`` does to the prices of purchases (#269).

A purchase in another currency was added up as EUR. Its price moves to the
new columns untouched, its EUR cost is left empty until the rate of that day is
known, and every other row stays as it is. The downgrade puts back what was
paid.

The SQLite half always runs; the PostgreSQL half skips without a server and
runs in the ``migrations`` job of ``.github/workflows/pr-validation.yml``.
"""

from __future__ import annotations

import importlib.util
import os
import uuid
from decimal import Decimal
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")
BACKEND = Path(__file__).resolve().parents[2]

needs_postgres = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the 0116 tests",
)

REVISION = "0116_purchase_original_cost"


def _migration():
    path = BACKEND / "migrations" / "versions" / ("%s.py" % REVISION)
    spec = importlib.util.spec_from_file_location("migration_0118", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PREVIOUS = _migration().down_revision

# id: (currency, unit_cost, total_cost)
BOUGHT = {
    1: ("CZK", "50", "500"),
    2: ("EUR", "1.5", "15"),
    3: (None, "2", "20"),
    4: ("czk ", None, "300.25"),
    5: ("CZK", "0", "0"),
    6: ("HUF", None, None),
    7: ("CHF", "0.00155600", "38.90"),
}
# id: (unit_cost, total_cost, original_unit_cost, original_total_cost)
AFTER = {
    1: (None, None, "50", "500"),
    2: ("1.5", "15", None, None),
    3: ("2", "20", None, None),
    4: (None, None, None, "300.25"),
    5: ("0", "0", "0", "0"),
    6: (None, None, None, None),
    7: (None, None, "0.00155600", "38.90"),
}


def _numbers(rows):
    return {
        key: tuple(None if v is None else Decimal(str(v)).normalize() for v in values)
        for key, *values in rows
    }


def _read(connection, *columns):
    return _numbers(connection.execute(
        text("SELECT id, %s FROM stock_transactions" % ", ".join(columns))
    ))


EXPECTED = _numbers((key, *values) for key, values in AFTER.items())
AS_BOUGHT = _numbers((key, *values[1:]) for key, values in BOUGHT.items())
ALL_FOUR = ("unit_cost", "total_cost", "original_unit_cost", "original_total_cost")


def test_this_revision_sits_right_after_its_parent():
    revisions = chain_revisions()
    assert revisions[revisions.index(REVISION) - 1] == PREVIOUS
    assert revisions.index(REVISION) <= revisions.index(chain_head())


def test_sqlite_up_twice_and_down():
    engine = create_engine("sqlite://")
    migration = _migration()
    with engine.connect() as connection:
        connection.execute(text(
            "CREATE TABLE stock_transactions (id INTEGER PRIMARY KEY, "
            "currency VARCHAR(3), unit_cost NUMERIC(14, 8), total_cost NUMERIC(10, 2))"
        ))
        for key, (currency, unit, total) in BOUGHT.items():
            connection.execute(
                text("INSERT INTO stock_transactions VALUES (:i, :c, :u, :t)"),
                {"i": key, "c": currency, "u": unit, "t": total},
            )
        with Operations.context(MigrationContext.configure(connection)):
            for _ in range(2):
                migration.upgrade()
                assert _read(connection, *ALL_FOUR) == EXPECTED
            for _ in range(2):
                migration.downgrade()
                assert _read(connection, "unit_cost", "total_cost") == AS_BOUGHT
        columns = {c["name"] for c in sa.inspect(connection).get_columns("stock_transactions")}
        assert not columns & {"original_unit_cost", "original_total_cost"}


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_0118_%s" % uuid.uuid4().hex[:10]
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text('CREATE DATABASE "%s"' % name))
    engine = create_engine(admin_url.set(database=name))
    try:
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(text('DROP DATABASE IF EXISTS "%s" WITH (FORCE)' % name))
        admin.dispose()


def _alembic(engine, command_name, revision):
    from alembic import command
    from alembic.config import Config

    with engine.begin() as connection:
        config = Config()
        config.set_main_option("script_location", str(BACKEND / "migrations"))
        config.attributes["connection"] = connection
        getattr(command, command_name)(config, revision)


@needs_postgres
def test_postgres_up_twice_and_down(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS)
    with pg_engine.begin() as conn:
        item = conn.execute(text(
            "INSERT INTO stock_items (name, category, default_unit) "
            "VALUES ('Test malt', 'fermentable', 'kg') RETURNING id"
        )).scalar_one()
        for key, (currency, unit, total) in BOUGHT.items():
            conn.execute(
                text(
                    "INSERT INTO stock_transactions (id, stock_item_id, transaction_type, "
                    "quantity, unit, currency, unit_cost, total_cost) "
                    "VALUES (:i, :item, 'purchase', 10, 'kg', :c, "
                    "CAST(:u AS NUMERIC), CAST(:t AS NUMERIC))"
                ),
                {"i": key, "item": item, "c": (currency or "")[:3] or None, "u": unit, "t": total},
            )
    for _ in range(2):
        _alembic(pg_engine, "upgrade", REVISION)
        with pg_engine.connect() as conn:
            assert _read(conn, *ALL_FOUR) == EXPECTED
        _alembic(pg_engine, "stamp", PREVIOUS)
    _alembic(pg_engine, "stamp", REVISION)
    for _ in range(2):
        _alembic(pg_engine, "downgrade", PREVIOUS)
        with pg_engine.connect() as conn:
            assert _read(conn, "unit_cost", "total_cost") == AS_BOUGHT
