"""``0115_session_version``: every account starts at 0, so nobody is signed out."""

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
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the 0115 tests",
)

REVISION = "0115_session_version"


def _migration():
    path = BACKEND / "migrations" / "versions" / ("%s.py" % REVISION)
    spec = importlib.util.spec_from_file_location("migration_0115", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PREVIOUS = _migration().down_revision


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_0115_%s" % uuid.uuid4().hex[:10]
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
def test_accounts_keep_everything_and_start_at_zero(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS)
    _run(
        pg_engine,
        """INSERT INTO "user" (username, email, hashed_password, role, is_active, is_verified)
           VALUES ('anna', 'anna@example.com', 'x', 'brewer', true, false)""",
    )
    for _ in range(2):
        _alembic(pg_engine, "upgrade", REVISION)
        assert _run(pg_engine, 'SELECT username, session_version FROM "user"').all() == [("anna", 0)]
        _alembic(pg_engine, "stamp", PREVIOUS)
    _alembic(pg_engine, "stamp", REVISION)
    for _ in range(2):
        _alembic(pg_engine, "downgrade", PREVIOUS)
        assert _run(pg_engine, 'SELECT username FROM "user"').all() == [("anna",)]
