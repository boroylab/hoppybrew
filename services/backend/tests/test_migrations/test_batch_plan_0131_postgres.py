"""``0131_batch_fermentation_plan``: one empty column, there and back."""

from sqlalchemy import inspect

from .chain import chain_head, chain_revisions
from .test_product_words_0128_postgres import _alembic, needs_postgres, pg_engine  # noqa: F401

REVISION = "0131_batch_fermentation_plan"
PREVIOUS = "0130_catalogue_products"


def test_this_revision_sits_right_after_its_parent():
    revisions = chain_revisions()
    assert revisions[revisions.index(REVISION) - 1] == PREVIOUS
    assert revisions.index(REVISION) <= revisions.index(chain_head())


@needs_postgres
def test_the_column_comes_and_goes(pg_engine):  # noqa: F811
    def columns():
        return {column["name"] for column in inspect(pg_engine).get_columns("batches")}

    _alembic(pg_engine, "upgrade", REVISION)
    assert "fermentation_plan" in columns()
    _alembic(pg_engine, "downgrade", PREVIOUS)
    assert "fermentation_plan" not in columns()
    _alembic(pg_engine, "upgrade", REVISION)
    assert "fermentation_plan" in columns()
