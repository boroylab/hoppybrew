"""Text as a search compares it, in Python and in both databases."""

import os

import pytest
from sqlalchemy import create_engine, literal, select

from modules.plain_text import plain, plain_column

NAME = "Žatecký poloraný červeňák, Mníchovský slad, ĎŤŇŮĽÁ"
PLAIN = "zatecky polorany cervenak, mnichovsky slad, dtnula"
URLS = ["sqlite://", os.getenv("TEST_POSTGRES_URL")]


def test_plain():
    assert plain(NAME) == PLAIN
    assert plain("Citra 2.5 %") == "citra 2.5 %"


@pytest.mark.parametrize("url", [url for url in URLS if url])
def test_plain_column_says_the_same(url):
    engine = create_engine(url)
    with engine.connect() as connection:
        column = plain_column(literal(NAME), engine.dialect.name)
        assert connection.scalar(select(column)) == PLAIN
