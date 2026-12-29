"""``0117_half_days``: a fermentation step keeps its half days; whole ones stay as they are."""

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
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the 0117 tests",
)

REVISION = "0117_half_days"


def _migration():
    path = BACKEND / "migrations" / "versions" / ("%s.py" % REVISION)
    spec = importlib.util.spec_from_file_location("migration_0117", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PREVIOUS = _migration().down_revision


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_0117_%s" % uuid.uuid4().hex[:10]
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
def test_whole_days_stay_and_half_days_fit(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS)
    _run(pg_engine, "INSERT INTO fermentation_profiles (id, name) VALUES (900, 'Lager')")
    _run(
        pg_engine,
        """INSERT INTO fermentation_steps
               (id, fermentation_profile_id, step_order, duration_days, ramp_days)
           VALUES (900, 900, 0, 14, 0), (901, 900, 1, NULL, 2)""",
    )
    steps = """SELECT duration_days, ramp_days FROM fermentation_steps
               WHERE fermentation_profile_id = 900 ORDER BY id"""
    for _ in range(2):
        _alembic(pg_engine, "upgrade", REVISION)
        assert _run(pg_engine, steps).all() == [(14, 0), (None, 2)]
        _alembic(pg_engine, "stamp", PREVIOUS)
    _alembic(pg_engine, "stamp", REVISION)

    _run(pg_engine, "UPDATE fermentation_steps SET duration_days = 3.5, ramp_days = 0.25 WHERE id = 900")
    assert _run(pg_engine, steps).all() == [(3.5, 0.25), (None, 2)]

    _alembic(pg_engine, "downgrade", PREVIOUS)
    assert _run(pg_engine, steps).all() == [(4, 0), (None, 2)]
    _alembic(pg_engine, "upgrade", REVISION)
