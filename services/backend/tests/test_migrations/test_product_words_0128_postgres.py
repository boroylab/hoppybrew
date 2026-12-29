"""``0128_product_words``: names read by older words are read again, and nothing else changes."""

from __future__ import annotations

import importlib.util
import os
import uuid
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import JSON, bindparam, column, create_engine, select, table, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import StaticPool

from .chain import chain_head, chain_revisions

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")
BACKEND = Path(__file__).resolve().parents[2]

needs_postgres = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set TEST_POSTGRES_URL to a PostgreSQL server to run the 0128 tests",
)

REVISION = "0128_product_words"


def _migration():
    path = BACKEND / "migrations" / "versions" / ("%s.py" % REVISION)
    spec = importlib.util.spec_from_file_location("migration_0128", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PREVIOUS = _migration().down_revision


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_0128_%s" % uuid.uuid4().hex[:10]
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


OLD = {"kind": "hop", "also": [], "props": {"variety": ["spalt"]}, "set": False, "codes": [], "text": " spalter "}
WRONG_SIDE = {**OLD, "kind": "disconnect", "props": {"side": ["Beer side"]}, "text": " "}
ROWS = (
    # name, subcategory, version, reading
    ("Spalter Select 100 g", "hops", 2, OLD),
    ("Ball lock disconnect gas MFL for beer keg", "couplers", 2, WRONG_SIDE),
    ("Neznáme", None, None, None),
)


def _seed(conn):
    conn.execute(text(
        "INSERT INTO scraping_suppliers (id, name, website_url, country_code, currency, is_active) "
        "VALUES (1, 'Shop', 'https://shop.example', 'SK', 'EUR', true)"))
    for number, (name, sub, version, reading) in enumerate(ROWS, start=1):
        conn.execute(text(
            "INSERT INTO supplier_products (id, supplier_id, product_url, name, currency, price, in_stock, "
            "match_status, manually_reviewed, taxonomy_subcategory, taxonomy_version, search_reading, stands_apart) "
            "VALUES (:id, 1, :name, :name, 'EUR', 4.5, true, 'pending', false, :sub, :version, :reading, :apart)"
        ).bindparams(bindparam("reading", type_=JSON(none_as_null=True))), {
            "id": number, "name": name, "sub": sub, "version": version, "reading": reading, "apart": number == 1})
    conn.execute(text("INSERT INTO supplier_product_tags (product_id, tag) VALUES (2, 'liquid-side'), (2, 'mine')"))


def _run(engine, step):
    with engine.begin() as connection:
        module = _migration()
        module.op = Operations(MigrationContext.configure(connection))
        getattr(module, step)()


def _check(engine):
    from modules.product_taxonomy import CLASSIFIER_VERSION

    with engine.connect() as conn:
        rows = conn.execute(select(
            column("search_reading", JSON), column("taxonomy_version"), column("stands_apart"), column("price"),
        ).select_from(table("supplier_products")).order_by(column("id"))).fetchall()
        tags = conn.execute(text("SELECT product_id, tag FROM supplier_product_tags ORDER BY tag")).fetchall()
    assert rows[0][0]["props"]["variety"] == ["spalter select"]
    assert rows[1][0]["props"]["side"] == ["Gas side"]
    assert rows[2][0] is None
    assert [row[1] for row in rows] == [CLASSIFIER_VERSION, CLASSIFIER_VERSION, None]
    # What the brewer said and what it costs are as they were.
    assert [(bool(row[2]), float(row[3])) for row in rows] == [(True, 4.5), (False, 4.5), (False, 4.5)]
    assert [tuple(row) for row in tags] == [(2, "gas-side"), (2, "mine")]


@needs_postgres
def test_it_reads_the_old_names_again_on_postgres(pg_engine):
    _alembic(pg_engine, "upgrade", PREVIOUS)
    with pg_engine.begin() as conn:
        _seed(conn)
    for step in ("upgrade", "upgrade", "downgrade", "upgrade"):  # Again, or down and up: the same.
        _run(pg_engine, step)
        _check(pg_engine)


def test_it_reads_the_old_names_again_on_sqlite():
    from database import Base

    engine = create_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        _seed(conn)
    for step in ("upgrade", "upgrade", "downgrade", "upgrade"):
        _run(engine, step)
        _check(engine)


def test_a_reading_of_the_current_words_is_left_alone():
    from database import Base
    from modules.product_taxonomy import CLASSIFIER_VERSION

    engine = create_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        _seed(conn)
        conn.execute(text("UPDATE supplier_products SET taxonomy_version = :v"), {"v": CLASSIFIER_VERSION})
    _run(engine, "upgrade")
    with engine.connect() as conn:
        assert conn.execute(text(
            "SELECT count(*) FROM supplier_products WHERE search_reading LIKE '%spalter select%'")).scalar() == 0
