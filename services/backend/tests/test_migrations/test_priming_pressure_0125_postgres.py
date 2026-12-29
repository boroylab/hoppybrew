"""``0125_priming_pressure``: empty, "not known", for the batches there are."""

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
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the 0125 tests",
)

REVISION = "0125_priming_pressure"


def _migration():
    path = BACKEND / "migrations" / "versions" / ("%s.py" % REVISION)
    spec = importlib.util.spec_from_file_location("migration_0125", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PREVIOUS = _migration().down_revision


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_0125_%s" % uuid.uuid4().hex[:10]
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


OLD = "SELECT name, priming_temp_c FROM batches"
NEW = "SELECT name, priming_temp_c, priming_pressure_psi FROM batches"


def test_sqlite_up_twice_and_down():
    migration = _migration()
    with create_engine("sqlite://").connect() as connection:
        connection.execute(text(
            "CREATE TABLE batches (id INTEGER PRIMARY KEY, name VARCHAR(255), priming_temp_c FLOAT)"
        ))
        connection.execute(text("INSERT INTO batches VALUES (900, 'Bottled', 20)"))
        with Operations.context(MigrationContext.configure(connection)):
            for _ in range(2):
                migration.upgrade()
                assert connection.execute(text(NEW)).all() == [("Bottled", 20, None)]
            for _ in range(2):
                migration.downgrade()
                assert connection.execute(text(OLD)).all() == [("Bottled", 20)]
        assert "priming_pressure_psi" not in {
            c["name"] for c in inspect(connection).get_columns("batches")
        }


@needs_postgres
def test_postgres_up_twice_and_down(pg_engine):
    def columns():
        return {c["name"] for c in inspect(pg_engine).get_columns("batches")}

    _alembic(pg_engine, "upgrade", PREVIOUS)
    assert "priming_pressure_psi" not in columns()
    _alembic(pg_engine, "upgrade", REVISION)
    assert "priming_pressure_psi" in columns()
    _alembic(pg_engine, "stamp", PREVIOUS)
    _alembic(pg_engine, "upgrade", REVISION)
    for _ in range(2):
        _alembic(pg_engine, "downgrade", PREVIOUS)
        assert "priming_pressure_psi" not in columns()
