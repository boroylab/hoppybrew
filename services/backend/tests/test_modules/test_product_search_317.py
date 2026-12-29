"""Which listings answer what was typed, and which only mention it (#317)."""

import itertools
from types import SimpleNamespace

import pytest

from modules.product_search import find
from modules.product_words import codes_of, read_product, read_query

_ids = itertools.count(1)


def _listing(name, sub=None):
    return SimpleNamespace(id=next(_ids), name=name, reading=read_product(name, sub, codes=codes_of(name)))


def _found(query, *listings):
    """The names that answer the query, and those that only mention it."""
    rows = [_listing(*(one if isinstance(one, tuple) else (one,))) for one in listings]
    main, related = find(rows, read_query(query))
    return [one.name for one in main], [one.name for one in related]


def test_a_part_is_found_in_every_language_and_what_belongs_to_it_apart():
    czech, hungarian = "Naražeč Ball Lock 7/16 nápojový", "Ball-lock italoldali csatlakozó 7/16"
    seal = "Tesnenie na narážač ball lock nápoj"
    assert _found("liquid ball lock", czech, hungarian, "Naražeč Ball Lock 7/16 plynový", seal) == (
        [czech, hungarian], [seal])


def test_a_listing_that_does_not_say_its_side_is_still_found():
    known, silent = "Naražeč Ball Lock 7/16 nápojový", "Naražeč Ball Lock, závit 7/16"
    assert _found("ball lock nápoj", known, silent)[0] == [known, silent]


@pytest.mark.parametrize("query, wanted", [
    ("spalt", ["Spalt 100 g", "Spalter Select 100 g"]),
    ("spalter select", ["Spalter Select 100 g"]),
    ("golding", ["East Kent Golding 100 g", "Whitbread Golding 100 g", "Styrian Golding Celeia 100 g"]),
    ("styrian golding", ["Styrian Golding Celeia 100 g"]),
])
def test_a_short_hop_name_finds_the_long_ones_and_not_the_other_way(query, wanted):
    names = ["Spalt 100 g", "Spalter Select 100 g", "East Kent Golding 100 g", "Whitbread Golding 100 g",
             "Styrian Golding Celeia 100 g"]
    assert _found(query, *((name, "hops") for name in names))[0] == wanted


def test_unknown_words_must_be_in_the_name_with_one_mistake_allowed():
    assert _found("brewzila 35l", "Kryt BrewZilla 35l", "Kryt BrewZilla 65l")[0] == ["Kryt BrewZilla 35l"]


def test_what_names_both_kinds_comes_before_what_names_one():
    main, related = _found("airlock seal", "Seal for airlock", "Airlock three-piece", "Seal 20 mm")
    assert main == ["Seal for airlock"] and "Seal 20 mm" in related
