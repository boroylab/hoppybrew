"""``test_entries_are_kept.py`` once more, on the database people have.

SQLite takes a text of any length and a number of any size, and it never asks
whether a column was made by the model or by a migration. PostgreSQL refuses what
does not fit, which a brewer saw as "Internal Server Error".

It skips without a server and runs in the ``migrations`` job of
``.github/workflows/pr-validation.yml``. Each worker gets a throwaway database.
"""

import os
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from modules.schema_manager import ensure_schema
from tests.entries_world import World
from tests.test_endpoints.test_entries_are_kept import (  # noqa: F401  (pytest finds them here)
    setup_and_teardown,
    test_what_is_entered_is_what_is_shown_afterwards,
    world,
)

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(not POSTGRES_URL, reason="set TEST_POSTGRES_URL to a PostgreSQL server")


@pytest.fixture(scope="module")
def brewery():
    url, name = make_url(POSTGRES_URL), f"hb_entries_{uuid.uuid4().hex[:10]}"
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    engine = create_engine(url.set(database=name))
    try:
        ensure_schema(engine)
        entries = World(engine)
        yield entries
        entries.close()
    finally:
        engine.dispose()
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()
