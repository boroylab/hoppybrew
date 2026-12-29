"""``0119_water_plan``: old batches have nothing typed; what is typed is kept."""

from __future__ import annotations

import importlib.util
import os
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")
BACKEND = Path(__file__).resolve().parents[2]

needs_postgres = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the 0119 tests",
)

REVISION = "0119_water_plan"


def _migration():
    path = BACKEND / "migrations" / "versions" / ("%s.py" % REVISION)
    spec = importlib.util.spec_from_file_location("migration_0119", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PREVIOUS = _migration().down_revision


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_0119_%s" % uuid.uuid4().hex[:10]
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


@needs_postgres
def test_old_batches_have_no_plan_and_a_typed_one_stays(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS)
    _run(pg_engine, "INSERT INTO recipes (id, name) VALUES (900, 'Pale')")
    _run(
        pg_engine,
        """INSERT INTO batches (id, recipe_id, batch_name, batch_number, batch_size, brewer, brew_date, status)
           VALUES (900, 900, 'Pale', 1, 20, 'A', '2026-12-06T10:00:00Z', 'planning')""",
    )
    batch = "SELECT batch_name, batch_size, water_plan FROM batches WHERE id = 900"
    _alembic(pg_engine, "upgrade", REVISION)
    assert _run(pg_engine, batch).all() == [("Pale", 20, None)]

    _run(pg_engine, """UPDATE batches SET water_plan = '{"mash_water_l"\\: 18.5}' WHERE id = 900""")
    _alembic(pg_engine, "stamp", PREVIOUS)
    _alembic(pg_engine, "upgrade", REVISION)
    assert _run(pg_engine, batch).all() == [("Pale", 20, {"mash_water_l": 18.5})]

    for _ in range(2):
        _alembic(pg_engine, "downgrade", PREVIOUS)
        assert _run(pg_engine, "SELECT batch_name, batch_size FROM batches WHERE id = 900").all() == [("Pale", 20)]
    _alembic(pg_engine, "upgrade", REVISION)
