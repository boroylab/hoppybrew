"""``0127_mash_step_position``: every step stays where it was (#357)."""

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
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the 0127 tests",
)

REVISION = "0127_mash_step_position"


def _migration():
    path = BACKEND / "migrations" / "versions" / ("%s.py" % REVISION)
    spec = importlib.util.spec_from_file_location("migration_0127", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PREVIOUS = _migration().down_revision


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_0127_%s" % uuid.uuid4().hex[:10]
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


ROWS = "SELECT id, step_temp, position FROM mash_step ORDER BY id"
OLD = "SELECT id, step_temp FROM mash_step ORDER BY id"


def test_sqlite_up_twice_and_down():
    migration = _migration()
    with create_engine("sqlite://").connect() as connection:
        connection.execute(text("CREATE TABLE mash_step (id INTEGER PRIMARY KEY, step_temp FLOAT)"))
        connection.execute(text("INSERT INTO mash_step VALUES (1, 67), (2, 78)"))
        with Operations.context(MigrationContext.configure(connection)):
            for _ in range(2):
                migration.upgrade()
                assert connection.execute(text(ROWS)).all() == [(1, 67, None), (2, 78, None)]
            for _ in range(2):
                migration.downgrade()
                assert connection.execute(text(OLD)).all() == [(1, 67), (2, 78)]
        assert "position" not in {c["name"] for c in inspect(connection).get_columns("mash_step")}


@needs_postgres
def test_postgres_keeps_the_steps_and_a_place_that_was_chosen(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS)
    _run(pg_engine, "DELETE FROM mash_step")
    _run(pg_engine, "INSERT INTO mash_step (id, step_temp) VALUES (901, 67), (902, 52)")
    _alembic(pg_engine, "upgrade", REVISION)
    assert _run(pg_engine, ROWS).all() == [(901, 67, None), (902, 52, None)]

    _run(pg_engine, "UPDATE mash_step SET position = 1803 - id")
    _alembic(pg_engine, "stamp", PREVIOUS)
    _alembic(pg_engine, "upgrade", REVISION)
    assert _run(pg_engine, ROWS).all() == [(901, 67, 902), (902, 52, 901)]

    for _ in range(2):
        _alembic(pg_engine, "downgrade", PREVIOUS)
        assert _run(pg_engine, OLD).all() == [(901, 67), (902, 52)]
