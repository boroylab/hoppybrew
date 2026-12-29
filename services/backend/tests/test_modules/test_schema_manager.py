"""Tests for startup schema management that need no database (#115, #219).

The PostgreSQL startup paths live in
``tests/test_migrations/test_startup_postgres.py``.
"""

import pytest
from sqlalchemy import create_engine, inspect, text

from modules import schema_manager
from modules.schema_manager import SQLiteFromAnotherVersionError, ensure_schema


def test_ensure_schema_sqlite_creates_tables():
    """The SQLite path is untouched by the #219 cutover: still create_all."""
    engine = create_engine("sqlite:///:memory:")
    action = ensure_schema(engine)
    assert action == "create_all"
    tables = set(inspect(engine).get_table_names())
    # A representative table proves the metadata was created.
    assert "batches" in tables
    # ...and no Alembic bookkeeping was invented for it.
    assert "alembic_version" not in tables


@pytest.mark.parametrize("difference", [
    "ALTER TABLE wanted_items DROP COLUMN gone_supplier_name",  # added since 2.18.0
    "ALTER TABLE wanted_items ADD COLUMN old_rule TEXT NOT NULL",
])
def test_an_sqlite_file_of_another_version_is_refused_and_left_alone(tmp_path, difference):
    """#445: it started, and the pages that need the new column gave an error."""
    file = tmp_path / "try-out.db"
    engine = create_engine(f"sqlite:///{file}")
    ensure_schema(engine)
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO recipes (name) VALUES ('Pale')"))
    ensure_schema(engine)  # the same version again: nothing to say

    with engine.begin() as connection:
        connection.execute(text("DROP TABLE tastings"))
        connection.execute(text(difference))
    engine.dispose()
    before = file.read_bytes()
    with pytest.raises(SQLiteFromAnotherVersionError, match="start the version that you had before"):
        ensure_schema(engine)
    engine.dispose()
    assert file.read_bytes() == before


def test_an_extra_table_or_column_that_may_stay_empty_does_no_harm(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path}/try-out.db")
    ensure_schema(engine)
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE of_a_plugin (id INTEGER PRIMARY KEY)"))
        connection.execute(text("ALTER TABLE recipes ADD COLUMN unused TEXT"))
    assert ensure_schema(engine) == "create_all"


def test_the_band_aids_are_gone():
    """#219's whole point: no runtime DDL, and no "stamp whatever is there".

    Asserted rather than left to be inferred from a diff, because the column
    bridge has been removed and re-added before. Each name here was a way for
    startup to decide for itself what revision a database was at:

    * ``sync_missing_columns`` wrote ``ALTER TABLE ... ADD COLUMN`` at startup;
    * ``decide_action`` stamped head on any database with application tables and
      no version row, verifying nothing - which is how a database can end up
      recording ``0029`` with a ``0039``-level schema;
    * ``adopt_legacy_create_all_db`` was the T2 cutover: a verified,
      single-release stamp that has done its work. It is deleted rather
      than left dormant because it has no remaining target, and a dormant
      stamping branch is only ever one loosened precondition away from being the
      bug again. The deliberate replacement is
      ``_refuse_unversioned_populated_db``, which names the condition and
      refuses;
    * ``seed_catalog_on_adopt`` / ``post_baseline_revisions`` /
      ``EXPECTED_POST_BASELINE_REVISIONS`` only ever served adoption - decision
      D1 and condition C2. With adoption gone, the C2 pin would otherwise fail
      CI on the first ordinary ``0043`` for no reason at all.
    """
    for removed in (
        "sync_missing_columns",
        "decide_action",
        "adopt_legacy_create_all_db",
        "seed_catalog_on_adopt",
        "post_baseline_revisions",
        "EXPECTED_POST_BASELINE_REVISIONS",
        "LEGACY_CREATE_ALL_VERSION",
    ):
        assert not hasattr(schema_manager, removed), (
            f"{removed} was removed in #219 and must not come back"
        )


def test_the_d1_flag_is_gone_from_settings():
    """``HOPPYBREW_SEED_CATALOG_ON_ADOPT`` had exactly one reader (adoption).

    Left in ``Settings`` it would be a documented switch that silently does
    nothing, which is worse than no switch.
    """
    from config import settings

    assert not hasattr(settings, "SEED_CATALOG_ON_ADOPT")


def test_an_unversioned_empty_database_is_not_refused():
    """The refusal is about *populated* databases; a fresh one just migrates.

    On SQLite this is the create_all path, so the check is asserted directly:
    an empty database has no tables to contradict, and refusing it would make
    every fresh install unstartable.
    """
    engine = create_engine("sqlite:///:memory:")
    # No tables at all -> returns without raising.
    schema_manager._refuse_unversioned_populated_db(engine)
