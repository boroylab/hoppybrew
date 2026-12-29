"""What a failed statement says in the log."""

import os
from types import SimpleNamespace

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

import database


@pytest.mark.parametrize("kind", ["sqlite", "postgresql"])
def test_an_error_names_the_statement_and_not_its_values(monkeypatch, tmp_path, kind):
    url = f"sqlite:///{tmp_path}/x.db" if kind == "sqlite" else os.getenv("TEST_POSTGRES_URL")
    if not url:
        pytest.skip("no PostgreSQL here")
    for name in ("TESTING", "TEST_DATABASE_URL", "PYTEST_CURRENT_TEST"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(database, "settings", SimpleNamespace(
        DATABASE_URL=url, DATABASE_PORT=5432, DATABASE_CONNECT_RETRIES=1
    ))
    manager = object.__new__(database._DatabaseManager)
    manager._engine = manager._SessionLocal = None
    manager._initialized = False
    engine = manager.initialize()
    try:
        with pytest.raises(DBAPIError) as error, engine.connect() as connection:
            connection.execute(text("SELECT * FROM no_such_table WHERE x = :x"), {"x": "said"})
    finally:
        engine.dispose()
    assert "no_such_table" in str(error.value)
    assert "said" not in str(error.value)
