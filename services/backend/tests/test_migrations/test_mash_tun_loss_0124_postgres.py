"""``0124_mash_tun_loss``: a stored dead space stays, and is copied nowhere (#310)."""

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
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the 0124 tests",
)

REVISION = "0124_mash_tun_loss"


def _migration():
    path = BACKEND / "migrations" / "versions" / ("%s.py" % REVISION)
    spec = importlib.util.spec_from_file_location("migration_0124", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PREVIOUS = _migration().down_revision


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_0124_%s" % uuid.uuid4().hex[:10]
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


def _run(engine, sql):
    with engine.begin() as conn:
        return conn.execute(text(sql))


def test_this_revision_sits_right_after_its_parent():
    revisions = chain_revisions()
    assert revisions[revisions.index(REVISION) - 1] == PREVIOUS
    assert revisions.index(REVISION) <= revisions.index(chain_head())


POT = "SELECT name, lauter_deadspace, mash_tun_loss FROM equipment WHERE id = 900"
OLD = "SELECT name, lauter_deadspace FROM equipment WHERE id = 900"


def test_sqlite_up_twice_and_down():
    migration = _migration()
    with create_engine("sqlite://").connect() as connection:
        connection.execute(text(
            "CREATE TABLE equipment (id INTEGER PRIMARY KEY, name VARCHAR(255), lauter_deadspace FLOAT)"
        ))
        connection.execute(text("INSERT INTO equipment VALUES (900, 'Kettle', 10)"))
        with Operations.context(MigrationContext.configure(connection)):
            for _ in range(2):
                migration.upgrade()
                assert connection.execute(text(POT)).all() == [("Kettle", 10, None)]
            for _ in range(2):
                migration.downgrade()
                assert connection.execute(text(OLD)).all() == [("Kettle", 10)]
        assert "mash_tun_loss" not in {c["name"] for c in inspect(connection).get_columns("equipment")}


@needs_postgres
def test_postgres_keeps_both_figures_apart(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS)
    _run(pg_engine, "INSERT INTO equipment (id, name, lauter_deadspace) VALUES (900, 'Kettle', 10)")
    _alembic(pg_engine, "upgrade", REVISION)
    assert _run(pg_engine, POT).all() == [("Kettle", 10, None)]

    _run(pg_engine, "UPDATE equipment SET mash_tun_loss = 2.5 WHERE id = 900")
    _alembic(pg_engine, "stamp", PREVIOUS)
    _alembic(pg_engine, "upgrade", REVISION)
    assert _run(pg_engine, POT).all() == [("Kettle", 10, 2.5)]

    for _ in range(2):
        _alembic(pg_engine, "downgrade", PREVIOUS)
        assert _run(pg_engine, OLD).all() == [("Kettle", 10)]
    _alembic(pg_engine, "upgrade", REVISION)
    assert _run(pg_engine, POT).all() == [("Kettle", 10, None)]
